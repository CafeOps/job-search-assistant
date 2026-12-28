"""Every supported country has its own money, and a name inside another name is not a country."""
import unittest
from unittest import mock

from helpers import Case, Web, client, job, settings

import start
from engine import places, rules
from engine.pay import find_pay
from engine.settings import Settings

# The EU, the rest of the EEA, and the others that are covered.
MONEY = {
    **dict.fromkeys(("Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Estonia", "Finland", "France", "Germany", "Greece", "Ireland", "Italy",
                     "Latvia", "Lithuania", "Luxembourg", "Malta", "Netherlands", "Portugal", "Slovakia", "Slovenia", "Spain"), "EUR"),
    "Czech Republic": "CZK", "Denmark": "DKK", "Hungary": "HUF", "Poland": "PLN", "Romania": "RON", "Sweden": "SEK",
    "Iceland": "ISK", "Liechtenstein": "CHF", "Norway": "NOK", "Switzerland": "CHF",
    "United Kingdom": "GBP", "United States": "USD", "Canada": "CAD", "Australia": "AUD", "New Zealand": "NZD"}
CODES = {"Austria": "AT", "Belgium": "BE", "Bulgaria": "BG", "Croatia": "HR", "Cyprus": "CY", "Czech Republic": "CZ", "Denmark": "DK",
         "Estonia": "EE", "Finland": "FI", "France": "FR", "Germany": "DE", "Greece": "GR", "Hungary": "HU", "Ireland": "IE", "Italy": "IT",
         "Latvia": "LV", "Lithuania": "LT", "Luxembourg": "LU", "Malta": "MT", "Netherlands": "NL", "Poland": "PL", "Portugal": "PT",
         "Romania": "RO", "Slovakia": "SK", "Slovenia": "SI", "Spain": "ES", "Sweden": "SE", "Iceland": "IS", "Liechtenstein": "LI",
         "Norway": "NO", "Switzerland": "CH", "United Kingdom": "GB", "United States": "US", "Canada": "CA", "Australia": "AU",
         "New Zealand": "NZ"}
ANSWERS = {"titles": "nurse", "miles": "25", "remote": "no", "hours": "both", "temporary": "yes", "employers": "", "skip_employers": "",
           "skip_titles": "", "skills": "", "warn": ""}


def made(country, pay="3000 a month", **more):
    return start.make_settings({**ANSWERS, "place": f"Sometown, {country}", "country": country, "pay": pay, **more})


class Money(unittest.TestCase):
    def test_every_country_is_known_and_has_its_money(self):
        for country, money in MONEY.items():
            with self.subTest(country):
                self.assertEqual(places.countries_in(f"Sometown, {country}"), {country.lower()})
                self.assertEqual(places.country_from_hint(CODES[country]), {country.lower()})
                self.assertEqual(made(country)["currency"], money)
                pay = find_pay({"desc": f"Salary: {money} 1,500,000 per year"}, money)
                self.assertEqual((pay["currency"], pay["comparable"]), (money, True))

    def test_other_ways_to_write_a_country(self):
        for typed, money in (("UK", "GBP"), ("uk", "GBP"), ("England", "GBP"), ("Northern Ireland", "GBP"), ("USA", "USD"), ("usa", "USD"),
                             ("Holland", "EUR"), ("Czechia", "CZK")):
            with self.subTest(typed):
                self.assertEqual(made(typed)["currency"], money)

    def test_a_slovak_floor_is_in_euros(self):
        s = Settings(made("Slovakia"))
        low = job(title="Nurse", desc="Salary: \u20ac24,000 per year", location="Sometown, Slovakia")
        self.assertEqual(rules.rejudge(low, s), "under pay floor")

    def test_an_unknown_country_never_gets_dollars_by_itself(self):
        for country in ("Argentina", "Georgia", "Victoria", "Atlantis"):
            with self.subTest(country):
                cfg = made(country)
                self.assertEqual((cfg["currency"], cfg["pay_floor"], cfg["contracts"]["hourly_floor"]), ("XXX", 0, 0))
                s = Settings(cfg)
                self.assertIsNone(rules.rejudge(job(title="Nurse", desc="Salary: $1,000 per month", location=f"Sometown, {country}"), s))
        cfg = made("Argentina", money="ars")
        self.assertEqual((cfg["currency"], cfg["pay_floor"]), ("ARS", 36000))
        self.assertTrue(start.pay_unclear("250000", "Atlantis"))


class Names(unittest.TestCase):
    def check(self, table):
        for where, want in table:
            with self.subTest(where):
                self.assertEqual(places.countries_in(where), want)

    def test_a_name_inside_another_name(self):
        us, au, uk, ca = {"united states"}, {"australia"}, {"united kingdom"}, {"canada"}
        self.check((("New South Wales, Australia", au), ("Newcastle, New South Wales", au), ("Cardiff, South Wales", uk), ("Wrexham, Wales", uk),
                    ("Boston, New England", set()), ("Leeds, England", uk), ("Belfast, Northern Ireland", uk), ("Dublin, Ireland", {"ireland"}),
                    ("New Brunswick, NJ", us), ("New Brunswick, New Jersey", us), ("Moncton, New Brunswick", ca),
                    ("Remote - Latin America", set()), ("South America", set()), ("Central America", set()), ("Anywhere in America", us),
                    ("Holland, MI", us), ("Holland, Michigan", us), ("Amsterdam, Holland", {"netherlands"}),
                    ("Malta, NY", us), ("Valletta, Malta", {"malta"})))

    def test_towns_that_are_in_more_than_one_country(self):
        us, au, uk, ca = {"united states"}, {"australia"}, {"united kingdom"}, {"canada"}
        self.check((("Atlanta, GA", us), ("Tbilisi, Georgia", set()), ("Melbourne, Victoria, Australia", au), ("Victoria, BC", ca),
                    ("Newcastle upon Tyne, England", uk), ("Newcastle, NSW", au), ("Perth, Scotland", uk), ("Perth, Western Australia", au),
                    ("Perth, ON", ca), ("Cambridge, England", uk), ("Cambridge, MA", us), ("Cambridge, ON", ca),
                    ("London, England", uk), ("London, Ontario", ca), ("London, ON", ca), ("Birmingham, England", uk),
                    ("Birmingham, Alabama", us), ("Birmingham, AL", us)))

    def test_a_job_in_australia_is_not_in_the_uk(self):
        s = settings(location_words=["newcastle"], remote_country="United Kingdom")
        for where in ("New South Wales, Australia", "Newcastle, New South Wales"):
            with self.subTest(where):
                self.assertFalse(places.eligible(job(location=where, remote_search=True), s)[0])

    def test_the_users_own_town_with_two_letters(self):
        for country, town, where in (("Slovakia", "bratislava", "Bratislava, SK"), ("Malta", "birkirkara", "Birkirkara, MT")):
            with self.subTest(where):
                s = settings(location_words=[town], remote_country=country)
                self.assertTrue(places.eligible(job(location=where), s)[0])


class Asking(Case):
    def setUp(self):
        super().setUp()
        quiet = mock.patch.object(start.jobscan, "daily_job", lambda: None)      # never the daily search of the person who runs these tests
        quiet.start()
        self.addCleanup(quiet.stop)

    def talk(self, place, *typed):
        """-> (a talk that types these answers, everything it says, what is left to type)."""
        web = Web().add("typeaheadType=GEO", [{"id": "1", "displayName": place}]).add("typeaheadType=COMPANY", [])
        typed, said = list(typed), []

        def no_ai(*_, **__):
            raise start.NoAnswer("none here")

        t = start.Talk(self.store, client(web), ask=lambda prompt: typed.pop(0), say=lambda line="": said.append(str(line)), find_ai=no_ai)
        return t, said, typed

    def ask(self, place, pay, *more):
        """The questions, answered. -> (the settings, everything that was said)."""
        country = [] if places.countries_in(place) else [""]
        t, said, left = self.talk(place, "nurse", "", place, *country, "", "", "", "", pay, *more, "", "", "", "", "")
        a = t.answers()
        self.assertEqual(left, [])
        return start.make_settings(a), "\n".join(said)

    def again(self, old, pay="", *more):
        """"Change my answers": Enter everywhere but at pay. -> (currency, a year, an hour)."""
        place = old["linkedin"]["searches"][0]["location"]
        country = [] if places.countries_in(place) else [""]
        t, _, left = self.talk(place, "", "", "", *country, "", "", "", "", pay, *more, "", "", "", "", "")
        cfg = t.setup(self.folder / "scanner-config.json", old)
        self.assertEqual(left, [])
        return cfg.get("currency"), cfg["pay_floor"], cfg["contracts"]["hourly_floor"]

    def test_the_money_is_asked_when_the_country_does_not_tell(self):
        cfg, said = self.ask("Rosario, Argentina", "900000 a month", "ars")
        self.assertIn("Which money is that?", said)
        self.assertEqual((cfg["currency"], cfg["pay_floor"]), ("ARS", 10800000))
        cfg, said = self.ask("Rosario, Argentina", "900000 a month", "")
        self.assertIn("pay hides no job", said)
        self.assertEqual((cfg["currency"], cfg["pay_floor"]), ("XXX", 0))

    def test_an_answer_that_is_no_money_is_asked_again(self):
        cfg, said = self.ask("Rosario, Argentina", "900000 a month", "pesos", "yes", "ars")
        self.assertEqual(said.count("Three letters, like"), 2)
        self.assertEqual((cfg["currency"], cfg["pay_floor"]), ("ARS", 10800000))
        cfg = self.ask("Rosario, Argentina", "900000 a month", "yes", "")[0]
        self.assertEqual((cfg["currency"], cfg["pay_floor"]), ("XXX", 0))

    def test_no_period_is_guessed_for_other_money(self):
        cfg, said = self.ask("San Juan, Puerto Rico", "38000", "", "year", "usd")      # Enter at the period is not enough
        self.assertIn("This one is needed.", said)
        self.assertEqual((cfg["currency"], cfg["pay_floor"]), ("USD", 38000))

    def test_a_known_country_is_not_asked(self):
        cfg, said = self.ask("Bratislava, Slovakia", "3000 a month")
        self.assertNotIn("Which money", said)
        self.assertEqual(cfg["currency"], "EUR")

    def test_an_old_floor_in_an_unknown_country_can_be_changed_and_removed(self):
        answers = {**ANSWERS, "place": "Rosario, Argentina", "country": "Argentina", "title_words": "nurse", "pay": "30000"}
        old = {**made("Argentina"), "currency": "USD", "pay_floor": 30000, "contracts": {"allowed": True, "hourly_floor": 14.42},
               "linkedin": {"searches": [{"location": "Rosario, Argentina"}]}, "_answers": answers}
        self.assertEqual(self.again(old, "-"), ("XXX", 0, 0))
        self.assertEqual(self.again(old, "90000 a year", ""), ("USD", 90000, 43.27))       # [USD] was shown, and Enter kept it
        self.assertEqual(self.again(old, "90000 a year", "-"), ("XXX", 0, 0))
        self.assertEqual(self.again(old, "90000 a year", "ars"), ("ARS", 90000, 43.27))

    def test_the_money_in_the_file_is_the_usual_answer(self):
        old = {"keywords": ["nurse"], "linkedin": {"searches": [{"location": "Rosario, Argentina"}]}, "currency": "ARS", "pay_floor": 9000000,
               "contracts": {"hourly_floor": 4000}}
        self.assertEqual(self.again(old, "", ""), ("ARS", 9000000, 4000))
        old = {**old, "linkedin": {"searches": [{"location": "Pune, India"}]}, "currency": "INR", "remote_country": "India"}
        self.assertEqual(self.again(old, ""), ("INR", 9000000, 4000))       # not asked again which period it is

    def test_a_floor_without_money_in_the_file_is_in_dollars_and_can_be_removed(self):
        old = {"keywords": ["nurse"], "linkedin": {"searches": [{"location": "Rosario, Argentina"}]}, "pay_floor": 60000}
        self.assertEqual(self.again(old, "-")[1:], (0, 0))

    def test_a_place_without_a_country_setting_keeps_its_floors(self):
        old = {"keywords": ["nurse"], "linkedin": {"searches": [{"location": "Houston, TX"}]}, "currency": "USD", "pay_floor": 60000,
               "contracts": {"hourly_floor": 40}}
        self.assertEqual(self.again(old, ""), ("USD", 60000, 40))


if __name__ == "__main__":
    unittest.main()
