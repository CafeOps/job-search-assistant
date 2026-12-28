"""Two letters after a town can be a state, a province or a country."""
import unittest

from helpers import Web, client, job, settings

import linkedin_jobs as lj
from engine import places

US, CANADA, AUSTRALIA = {"united states"}, {"canada"}, {"australia"}


class TwoLetters(unittest.TestCase):
    def check(self, table):
        for where, want in table:
            with self.subTest(where):
                self.assertEqual(places.countries_in(where), want)

    def test_the_town_says_which_country(self):
        self.check((("Berlin, DE", {"germany"}), ("Berlin, BE, DE", {"germany"}), ("Amsterdam, NL", {"netherlands"}),
                    ("Toronto, CA", CANADA), ("Toronto, ON, CA", CANADA), ("Toronto, Ontario, CA", CANADA), ("Greater Toronto Area, CA", CANADA),
                    ("Mumbai, IN", {"india"}), ("Bengaluru, KA, IN", {"india"}), ("Tel Aviv, IL", {"israel"}), ("Jakarta, ID", {"indonesia"}),
                    ("Buenos Aires, AR", {"argentina"}), ("Bogot\u00e1, CO", {"colombia"}), ("Lima, PE", {"peru"}), ("Casablanca, MA", {"morocco"}),
                    ("Mumbai, Maharashtra, IN", {"india"}), ("Montr\u00e9al, Qu\u00e9bec, CA", CANADA)))

    def test_australian_states(self):
        self.check((("Sydney, NSW", AUSTRALIA), ("Melbourne, VIC", AUSTRALIA), ("Brisbane, QLD", AUSTRALIA), ("Perth, WA", AUSTRALIA),
                    ("Adelaide, SA", AUSTRALIA), ("Hobart, TAS", AUSTRALIA), ("Canberra, ACT", AUSTRALIA), ("Darwin, NT", AUSTRALIA)))

    def test_states_and_provinces_stay(self):
        self.check((("Wilmington, DE", US), ("Newark, DE, US", US), ("Indianapolis, IN", US), ("Chicago, IL", US), ("Chicago, IL, US", US),
                    ("Boise, ID", US), ("Little Rock, AR", US), ("Denver, CO", US), ("Boston, MA", US), ("Seattle, WA", US),
                    ("Fresno, CA", US), ("San Francisco, CA, US", US), ("Remote: TX, NY, CA", US), ("Perth, WA, United States", US),
                    ("St. John's, NL", CANADA), ("Charlottetown, PE", CANADA), ("Yellowknife, NT", CANADA),
                    ("Toronto, San Francisco, CA", US), ("Vancouver, Mountain View, CA", US), ("Cambridge, Berlin, Wilmington, DE", US)))

    def test_each_place_on_its_own(self):
        self.check((("San Jose, CA | Toronto, ON", US | CANADA), ("Berlin, DE | Austin, TX", US | {"germany"})))

    def test_the_job_sites_country_settles_it(self):
        self.assertEqual(places.countries_in("Erlangen, DE", "DE"), {"germany"})
        self.assertEqual(places.countries_in("Berlin, DE", "United States of America"), US)


class Eligible(unittest.TestCase):
    def ok(self, country, town, location, **extra):
        return places.eligible(job(location=location, **extra), settings(location_words=[town], remote_country=country))[0]

    def test_a_job_in_the_users_town_stays(self):
        for country, town, location in (("Germany", "berlin", "Berlin, DE"), ("Germany", "erlangen", "Erlangen, DE"),
                                        ("Netherlands", "amsterdam", "Amsterdam, NL"), ("Netherlands", "zwolle", "Zwolle, NL"),
                                        ("India", "mumbai", "Mumbai, IN"), ("Canada", "toronto", "Toronto, ON, CA"), ("Canada", "toronto", "Toronto, CA"),
                                        ("Australia", "perth", "Perth, WA"), ("Australia", "karratha", "Karratha, WA"), ("Colombia", "envigado", "Envigado, CO")):
            with self.subTest(location):
                self.assertTrue(self.ok(country, town, location))

    def test_a_job_far_away_stays_out(self):
        for country, town, location, hint in (("United States", "chicago", "Berlin, DE", ""), ("United States", "chicago", "Perth, WA", ""),
                                              ("United States", "chicago", "Toronto, CA", ""), ("India", "mumbai", "Indianapolis, IN", ""),
                                              ("Germany", "berlin", "Wilmington, DE", "US")):
            with self.subTest(location):
                self.assertFalse(self.ok(country, town, location, remote_search=True, country_hint=hint))
        self.assertFalse(self.ok("Canada", "richmond", "Richmond, CA"))                    # California
        self.assertFalse(self.ok("Australia", "perth", "Perth, WA", country_hint="US"))
        self.assertFalse(self.ok("Germany", "berlin", "Berlin, DE, United States"))


class Lookup(unittest.TestCase):
    def test_short_forms_are_written_out(self):
        for typed, want in (("Berlin, DE", "Berlin, Germany"), ("berlin de", "berlin, Germany"), ("Amsterdam, NL", "Amsterdam, Netherlands"),
                            ("Toronto, ON, CA", "Toronto, Ontario, Canada"), ("Toronto, CA", "Toronto, Canada"), ("Mumbai, IN", "Mumbai, India"),
                            ("Sydney, NSW", "Sydney, New South Wales"), ("Perth, WA", "Perth, Western Australia"),
                            ("Adelaide, SA", "Adelaide, South Australia"), ("Darwin, NT", "Darwin, Northern Territory"),
                            ("Dover, DE", "Dover, Delaware"), ("Ontario, CA", "Ontario, California"), ("Fresno, CA, US", "Fresno, California, United States"),
                            ("St. John's, NL", "St. John's, Newfoundland and Labrador"), ("Yellowknife, NT", "Yellowknife, NT"),
                            ("Montr\u00e9al, Qu\u00e9bec, CA", "Montr\u00e9al, Qu\u00e9bec, Canada"), ("Toronto, San Francisco, CA", "Toronto, San Francisco, California"),
                            ("Melbourne VIC", "Melbourne, Victoria"), ("Port Vic", "Port Vic")):
            with self.subTest(typed):
                self.assertEqual(lj.full_place(typed), want)

    def test_linkedin_is_never_asked_about_the_wrong_one(self):
        for typed, name in (("Berlin, DE", "Berlin, Germany"), ("Toronto, ON, CA", "Toronto, Ontario, Canada")):
            with self.subTest(typed):
                web = Web().add("typeaheadType=GEO", []).add("query=" + name.replace(", ", "%2C+") + "&", [{"id": "5", "displayName": name}])
                self.assertEqual(lj.LinkedIn(client(web)).place(typed)["name"], name)
                self.assertNotRegex(" ".join(web.asked), "Delaware|California")

    def test_an_answer_about_the_wrong_one_does_not_count(self):
        web = (Web().add("typeaheadType=GEO", [{"id": "1", "displayName": "Berlin, Delaware, United States"}])
               .add("query=Berlin%2C+Germany&", [{"id": "5", "displayName": "Berlin, Germany"}]))
        linkedin = lj.LinkedIn(client(web))
        self.assertEqual((linkedin.place("Berlin, DE")["id"], linkedin.place("Berlin, Germany")["id"]), ("5", "5"))

    def test_an_old_answer_about_the_short_form_is_asked_again(self):
        web = Web().add("typeaheadType=GEO", [{"id": "5", "displayName": "Berlin, Germany"}])
        self.assertEqual(lj.LinkedIn(client(web), {"GEO:berlin, de": None}).place("Berlin, DE")["id"], "5")

    def test_two_countries_that_share_a_code_with_a_state(self):
        for short, full in (("Sliema, MT", "Sliema, Malta"), ("Missoula, MT", "Missoula, Montana"),
                            ("Bratislava, SK", "Bratislava, Slovakia"), ("Regina, SK", "Regina, Saskatchewan")):
            self.assertEqual(lj.full_place(short), full)


if __name__ == "__main__":
    unittest.main()
