import datetime as dt
import time
import unittest

from helpers import NOW, Case, job, settings

from engine import contracts, jobs, places, rules, signals
from engine.jobs import (cities, job_key, merge_duplicates, ms_to_iso, norm_company, norm_title, old_key, parse_when,
                         resolve_dates)
from engine.settings import Settings, words
from engine.sources import rank

TODAY = NOW.date()
NOTHING = ({"ids": {}, "keys": {}}, {"ids": set(), "keys": {}}, TODAY)


def ago(days):
    return (TODAY - dt.timedelta(days=days)).isoformat()


class Words(unittest.TestCase):
    def test_boundaries(self):
        self.assertIsNone(words(["grill"]).search("We use NoSQL"))
        self.assertIsNone(words(["baking"]).search("an excellent team"))
        self.assertTrue(words(["c++"]).search("Skills: C++, Pastry"))
        self.assertTrue(words([".net"]).search("uses .NET today"))

    def test_one_skill_with_several_names_counts_once(self):
        s = settings(stack_terms=[["grill", "postgresql", "t-grill"], "pastry"], core_terms=[["grill", "postgresql"]])
        j = job(desc="PostgreSQL, T-Grill and Grill")
        self.assertEqual(rules.judge(j, s), "too few of your skills")
        self.assertEqual(j["stack_hits"], ["grill"])
        self.assertIsNone(rules.judge(job(desc="PostgreSQL and Pastry"), s))

    def test_skill_in_the_title_counts(self):
        self.assertIsNone(rules.judge(job(title="Grill Line Cook", desc="Pastry daily"), settings()))

    def test_core_skill_is_needed_even_without_other_skills(self):
        s = settings(stack_terms=[], core_terms=["registered nurse"], lane_title_words=[])
        self.assertEqual(rules.judge(job(title="Ward Clerk", desc="Answer phones"), s), "a must-have word is missing")
        self.assertIsNone(rules.judge(job(title="Registered Nurse", desc="Care for patients"), s))


class Contracts(unittest.TestCase):
    def test_months(self):
        for text, want in {"6 month contract": 6, "Term: 1 year": 12, "six (6) month contract": 6, "Term: 6 months in Toronto": 6,
                           "contract of 6 to 12 months": 6, "long-term contract": 999, "10 years experience in a contract role": None,
                           "5 years in a similar role, contract": None}.items():
            with self.subTest(text):
                self.assertEqual(contracts.contract_months(text), want)

    def judge(self, title="Line Cook", kind="Contract", text="", **c):
        j = job(title=title, desc="Grill Pastry Sauces. " + text, type=kind)
        return rules.judge(j, settings(contracts={"allowed": True, "min_months": 12, **c})), j["flags"]

    def test_length(self):
        self.assertEqual(self.judge(text="3 month contract.")[0], "short contract")
        self.assertEqual(self.judge(text="10 years experience. 3 month contract.")[0], "short contract")
        self.assertEqual(self.judge(title="Line Cook (3 month contract)", text="Contract role.")[0], "short contract")
        self.assertIn("contract length unknown", self.judge(text="Contract role.")[1])

    def test_kind_is_read_from_the_text_when_the_type_only_says_full_time(self):
        self.assertEqual(self.judge(kind="Full time", text="This is a 3 month contract position.")[0], "short contract")
        self.assertEqual(self.judge(title="Line Cook (Contract)", kind="", text="3 month contract.")[0], "short contract")

    def test_short_contract_that_can_turn_permanent_is_kept_and_says_so(self):
        why, flags = self.judge(text="3 month contract-to-hire")
        self.assertIsNone(why)
        self.assertIn("the first term is 3 months, under your 12", flags)

    def test_choices(self):
        self.assertEqual(self.judge(allowed=False)[0], "contract")
        self.assertEqual(self.judge(text="12 month contract.", contract_to_perm_only=True)[0], "contract (not to perm)")
        self.assertEqual(self.judge(text="12 month contract. $35 - $45 per hour", hourly_floor=50)[0], "under hourly floor")


class Places(unittest.TestCase):
    def ok(self, location, s=None, **extra):
        return places.eligible(job(location=location, **extra), s or settings())

    def test_city_and_remote(self):
        self.assertEqual(self.ok("Chicago, IL"), (True, None))
        self.assertEqual(self.ok("Remote - US"), (True, None))
        self.assertFalse(self.ok("Remote - Canada")[0])
        self.assertFalse(self.ok("Boston, MA")[0])
        self.assertFalse(self.ok("London, United Kingdom", src="linkedin", remote_search=True)[0])

    def test_unknown_country_is_kept_with_a_note(self):
        for where in ("Remote", "Remote - Narnia"):
            ok, note = self.ok(where)
            self.assertTrue(ok)
            self.assertIn("remote country unknown", note)

    def test_a_whole_country_is_probably_remote(self):
        ok, note = self.ok("United States", src="linkedin")
        self.assertTrue(ok)
        self.assertIn("probably remote", note)
        self.assertFalse(self.ok("Canada", src="linkedin")[0])

    def test_country_code_ca_is_canada_not_california(self):
        canada = settings(location_words=["toronto"], remote_country="Canada")
        self.assertEqual(self.ok("Remote", canada, remote_search=True, country_hint="CA"), (True, None))
        self.assertFalse(self.ok("Remote", canada, remote_search=True, country_hint="US")[0])
        self.assertEqual(self.ok("Remote, ON", canada), (True, None))

    def test_perth_wa_is_not_in_washington(self):
        s = settings(location_words=["perth"], remote_country="Australia")
        self.assertTrue(places.eligible(job(location="Perth, WA"), s)[0])
        self.assertFalse(places.eligible(job(location="Perth, WA, United States"), s)[0])

    def test_a_site_that_says_remote_is_believed(self):
        s = settings(location_words=["chicago"])
        text = "Work from anywhere in the US. We offer a hybrid work model for our office staff."
        self.assertTrue(places.eligible(job(location="San Francisco, CA", desc=text, remote_search=True), s)[0])
        self.assertFalse(places.eligible(job(location="San Francisco, CA", desc=text), s)[0])

    def test_one_word_where_a_list_belongs(self):
        s = Settings({"linkedin": {"employers": "Acme", "searches": 1}, "contracts": {"hourly_floor": "17,50"}, "pay_floor": "$38,000"})
        self.assertEqual((s.linkedin["employers"], s.linkedin["searches"], s.hourly_floor, s.pay_floor), (["Acme"], [], 17.5, 38000))
        self.assertIn("linkedin.searches", " ".join(s.problems))
        floor = lambda typed: Settings({"pay_floor": typed})
        self.assertEqual([floor(x).pay_floor for x in ("40k", "$38,000", "90,000", "17,5")], [40000, 38000, 90000, 17.5])
        self.assertIn("pay_floor", " ".join(floor("forty").problems))

    def test_country_names(self):
        self.assertIn("united states", places.countries_in("Austin, TX"))
        self.assertNotIn("united states", places.countries_in("Remote in or around town"))
        self.assertNotIn("mexico", places.countries_in("Santa Fe, New Mexico"))

    def test_place_that_is_not_known_yet_is_never_a_no(self):
        two = job(location="2 Locations", src="workday")
        self.assertIsNone(rules.late({**two, "age_hours": 1}, settings()))
        two["uncertain"] = "the full posting could not be opened"
        self.assertIsNone(rules.judge(two, settings()))


class SameJob(unittest.TestCase):
    def test_names(self):
        self.assertEqual(norm_company("Acme, Inc."), norm_company("ACME"))
        self.assertNotEqual(norm_company("Acme Health"), norm_company("Acme"))
        self.assertEqual(norm_title("Cook I"), norm_title("Cook 1"))
        self.assertNotEqual(norm_title("Cook I"), norm_title("Cook II"))
        self.assertEqual(norm_title("Line Cook (Hybrid)"), norm_title("Line Cook"))
        self.assertEqual(cities(job(location="Greater Chicago Area")), {"chicago"})

    def merge(self, *jobs):
        kept, dropped = merge_duplicates(jobs, rank)
        return [j["id"] for j in kept], len(dropped)

    def test_two_sites_one_job(self):
        li, gh = job(src="linkedin", jid="9", published="2027-02-06"), job(published="", company="Acme Inc.")
        kept, dropped = merge_duplicates([li, gh], rank)
        self.assertEqual([k["source"] for k in kept], ["greenhouse"])
        self.assertEqual(kept[0]["published_at"], "2027-02-06")     # the missing date comes from the other copy
        self.assertEqual(len(dropped), 1)

    def test_the_same_title_in_another_city_is_another_job(self):
        ids, dropped = self.merge(job(location="Vancouver, BC"), job(src="linkedin", jid="2", location="Chicago, IL"))
        self.assertEqual((len(ids), dropped), (2, 0))

    def test_two_openings_on_one_site_are_two_jobs(self):
        self.assertEqual(self.merge(job(jid="1"), job(jid="2"))[1], 0)


class AlreadyKnown(unittest.TestCase):
    def sent(self, j, key, value):
        return rules.early(j, settings(), {"ids": {}, "keys": {key: value}}, *NOTHING[1:]) == "already sent"

    def test_repost_under_a_new_id(self):
        j = job(src="linkedin", jid="77")
        self.assertTrue(self.sent(j, job_key(j), f"{ago(10)}|linkedin"))
        self.assertFalse(self.sent(j, job_key(j), f"{ago(61)}|linkedin"))
        self.assertFalse(self.sent(job(src="linkedin", location="Boston, MA"), job_key(j), f"{ago(10)}|linkedin"))

    def test_second_opening_on_an_employers_own_board_is_new(self):
        j = job(jid="2")
        self.assertFalse(self.sent(j, job_key(j), f"{ago(3)}|greenhouse"))
        self.assertTrue(self.sent(j, job_key(j), f"{ago(3)}|linkedin"))

    def test_memory_from_older_versions_still_counts(self):
        j = job()
        self.assertTrue(self.sent(j, old_key(j), ago(10)))

    def test_applied(self):
        s = settings(exclude_postings=["Acme | Line Cook (Term)", "Bolt | Clerk | https://jobs.example.com/linkedin/5", "no bar here"])
        same = job(src="linkedin", company="Acme Inc.", title="Line Cook - Term")
        self.assertEqual(rules.early(same, s, *NOTHING), "already applied")
        self.assertIsNone(rules.early(job(company="Acme Health", title="Line Cook (Term)"), s, *NOTHING))
        self.assertIsNone(rules.early(job(title="Kitchen Lead"), s, *NOTHING))
        self.assertEqual(rules.early(job(src="linkedin", company="Bolt", title="Clerk", jid="5"), s, *NOTHING), "already applied")
        self.assertIsNone(rules.early(job(src="linkedin", company="Bolt", title="Clerk", jid="6"), s, *NOTHING))

    def test_include_companies_limits_linkedin_only(self):
        s = settings(include_companies=["university", "school board"])
        self.assertEqual(rules.early(job(src="linkedin"), s, *NOTHING), "employer not on include list")
        self.assertIsNone(rules.early(job(src="linkedin", company="Lakeside University"), s, *NOTHING))
        self.assertIsNone(rules.early(job(), s, *NOTHING))


class TemporaryWork(unittest.TestCase):
    def test_every_trade_has_its_own_word_for_it(self):
        for title, text in (("Bank Nurse", ""), ("RN - PRN", ""), ("Supply Teacher", ""), ("Office Administrator (Maternity Cover)", ""), ("Receptionist", "12 month FTC."),
                            ("Clerk", "This is a temporary full-time position."), ("Cook", "Casual position, as needed."), ("Nurse", "Contract length: 6 months"),
                            ("Project Officer", "Fixed-term contract until March."), ("Aide", "Per diem position.")):
            with self.subTest(title + " " + text):
                self.assertEqual(rules.judge(job(title=title, desc="Grill Pastry Sauces. " + text), settings(contracts={"allowed": False}, lane_title_words=[])), "contract")

    def test_a_permanent_job_about_contracts_is_not_one(self):
        for title, text in (("Contract Administrator", ""), ("Buyer", "Negotiate contract terms with vendors."), ("Trainer", "Help people on temporary assignments settle in."),
                            ("Clerk", "Contract length: permanent"), ("Teller", "TD Bank is hiring. Bank holidays off."), ("Driver", "Per diem for travel.")):
            with self.subTest(title + " " + text):
                self.assertIsNone(rules.judge(job(title=title, desc="Grill Pastry Sauces. " + text), settings(contracts={"allowed": False}, lane_title_words=[])))


class Levels(unittest.TestCase):
    def test_someone_who_wants_director_roles_gets_them(self):
        j = lambda: job(title="Director of Data", seniority="Director", desc="Grill Pastry Sauces Baking")
        self.assertEqual(rules.judge(j(), settings(title_exclude_seniority=["director"], title_exceptions=["director of data"])), "level too senior")
        self.assertIsNone(rules.judge(j(), settings(title_exclude_seniority=["junior"])))

    def test_hours_further_down_in_the_ad(self):       # jobs.nhs.uk: the type is "Permanent", and the text says the hours
        s = settings(exclude_types=["full-time"])
        ad = lambda hours: job(type="Permanent", desc=f"Grill and Pastry and Sauces\nContract\nPermanent\nWorking pattern\n{hours}\nReference number\n12")
        self.assertEqual([rules.judge(ad(x), s) for x in ("Full-time", "Full-time, Part-time", "Part-time")], ["job type you don't want", None, None])
        self.assertEqual(rules.type_said(ad("Full-time, Part-time")), "Permanent, Full-time, Part-time")

    def test_job_types(self):
        want = lambda kind, **over: rules.judge(job(type=kind), settings(**over))
        self.assertEqual(want("Seasonal"), "job type you don't want")
        self.assertIsNone(want("Internship", keywords=["marketing intern"]))
        titled = lambda title: rules.judge(job(title=title, type="Full-time", desc="Grill and Pastry."), settings(exclude_types=["internship"]))
        self.assertEqual(titled("Line Cook - Intern"), "job type you don't want")
        self.assertIsNone(titled("Line Cook, Internal Kitchen"))
        self.assertIsNone(want("Seasonal", exclude_types=[]))
        self.assertEqual(want("Bank", exclude_types=["bank", "part-time"]), "job type you don't want")
        self.assertIsNone(want("Full-time, Part-time", exclude_types=["part-time"]))        # it can be had full-time
        titled = lambda title, **over: rules.judge(job(title=title, type="Full-time"), settings(lane_title_words=[], **over))
        self.assertEqual(titled("Data Support Volunteer"), "job type you don't want")
        self.assertEqual(titled("Cook, Part-Time", exclude_types=["part-time"]), "job type you don't want")
        self.assertIsNone(titled("Cook (full-time or part-time)", exclude_types=["part-time"]))
        ticked = lambda text: rules.judge(job(type="Internship", desc="Grill and Pastry. " + text), settings(exclude_types=["internship"]))
        self.assertIsNone(ticked("Clean kitchens, 16 hours a week."))         # small employers tick it by mistake
        self.assertEqual(ticked("This is a paid internship."), "job type you don't want")
        said = lambda text: rules.judge(job(desc="Grill and Pastry. " + text, type=""), settings(exclude_types=["part-time", "volunteer"]))
        for text in ("This is a part-time position.", "Part time only.", "Employment type: Part-time", "This is an unpaid volunteer role."):
            self.assertEqual(said(text), "job type you don't want", text)
        for text in ("Employment Type: Full-time or part-time", "We offer part-time and full-time roles.", "Lead our volunteer team.", "Dental cover is for part-time only."):
            self.assertIsNone(said(text), text)

    def test_the_text_can_name_the_job_when_the_title_does_not(self):
        s = settings(lane_title_words=["nurse"], stack_terms=[], core_terms=[], title_exclude_words=["veterinary"])
        judge = lambda text: rules.judge(job(title="Screening Practitioner", desc=text), s)
        self.assertIsNone(judge("Clinics in Leeds. We are looking for a registered nurse to join us."))
        self.assertEqual(judge("We are looking for a registered veterinary nurse."), "title not on your list")
        self.assertEqual(judge("You will work next to a nurse."), "title not on your list")

    def test_a_word_in_the_users_own_title_is_not_held_against_it(self):
        s = settings(keywords=["staff nurse", "account manager"], title_exclude_seniority=["senior", "staff", "manager"])
        title = lambda t: rules.by_listing(job(title=t), s)
        self.assertIsNone(title("Staff Nurse - Ward 4"))
        self.assertIsNone(title("Account Manager"))
        self.assertEqual(title("Senior Staff Nurse"), "title too senior")
        self.assertEqual(title("Staff Engineer"), "title too senior")
        self.assertEqual(title("Sr. Account Manager"), "title too senior")

    def test_jobs_nobody_outside_can_get(self):
        self.assertEqual(rules.early(job(title="Line Cook (Internal Applicants Only)"), settings(), *NOTHING), "internal applicants only")
        self.assertEqual(rules.judge(job(desc="Grill Pastry Sauces. Open to current employees only."), settings()), "internal applicants only")
        self.assertEqual(rules.judge(job(desc="Grill Pastry Sauces. This post is only open to existing Leeds Teaching Hospitals staff."), settings()),
                         "internal applicants only")
        self.assertIsNone(rules.judge(job(desc="Grill Pastry Sauces. Work with internal applicants and teams."), settings()))
        self.assertIsNone(rules.judge(job(desc="Grill Pastry Sauces. This job is only open to current residents of Illinois."), settings()))

    def test_internship_is_not_internal(self):
        self.assertEqual(rules.judge(job(type="Internship", title="Kitchen Intern Cook"), settings()), "job type you don't want")
        self.assertIsNone(rules.judge(job(type="Internal transfer"), settings()))


class Signals(unittest.TestCase):
    def test_what_a_posting_asks_for(self):
        text = "About us: 40 years of history.\n- Minimum of five (5) years of hands-on kitchen experience\n- Food handler certificate\n- Weekends"
        self.assertEqual(signals.asks_for(text), ["Minimum of five (5) years of hands-on kitchen experience", "Food handler certificate"])
        self.assertEqual(signals.asks_for("Be kind.\n- NMC registration fees paid\n- Over 30 years of experience as builders\n- A high degree of care"), [])
        self.assertEqual(signals.years_asked(text), 5)

    def test_office_days(self):
        for text, days in {"Hybrid, 3 days a week in the office": 3, "2 required office days a week": 2, "in office 4 days": 4,
                           "fully on-site role": 5, "Work from home": None, "5 days of paid leave": None,
                           "three days per week on-site": 3}.items():
            with self.subTest(text):
                self.assertEqual(signals.office_days(text), days)

    def test_years(self):
        for text, years in {"5+ years of experience": 5, "3-5 years experience": 3, "minimum 8 years of progressive HR experience": 8,
                            "our 25 year history": None, "experience: 4 years": 4}.items():
            with self.subTest(text):
                self.assertEqual(signals.years_asked(text), years)

    def test_a_worry_is_seen_however_the_ad_writes_it(self):
        notes = lambda word, text: signals.concerns(job(desc=text), settings(watch_for=[word]))
        for word, text in (("nights", "Night shift, 7 pm to 7 am."), ("night", "Overnight work."), ("weekends", "Monday to Saturday."), ("on-call", "You are on call.")):
            self.assertEqual(notes(word, text), [f"Mentions: {word}."], text)
        self.assertEqual(notes("weekends", "No weekend work."), [])

    def test_notes_never_reject(self):
        s = settings(max_office_days=2, years_experience=4, watch_for=["on-call", ["travel", "travelling"]])
        j = job(desc="Grill Pastry Sauces. 4 days a week in the office. 8+ years of experience. On-call rotation, some travelling.")
        self.assertIsNone(rules.judge(j, s))
        self.assertEqual(j["concerns"], ["Asks for 4 office days a week. Your limit is 2.",
                                         "Asks for 8 years of experience. You have 4.", "Mentions: on-call, travel."])


class Language(unittest.TestCase):
    GERMAN = ("Wir suchen zum n\u00e4chstm\u00f6glichen Zeitpunkt eine engagierte Person f\u00fcr unser Team in M\u00fcnchen. Sie erstellen Monats- und Jahresabschl\u00fcsse nach HGB, "
              "betreuen die Anlagenbuchhaltung und sind Ansprechpartner f\u00fcr unsere Wirtschaftspr\u00fcfer. Wir bieten flexible Arbeitszeiten, 30 Tage Urlaub, "
              "eine betriebliche Altersvorsorge und ein kollegiales Umfeld. Reisebereitschaft innerhalb Deutschlands ist erforderlich. Die Stelle ist auf ein Jahr befristet, "
              "eine \u00dcbernahme ist m\u00f6glich. Bitte senden Sie uns Ihre Unterlagen mit Gehaltsvorstellung per E-Mail.")

    def test_an_ad_in_another_language_says_so(self):
        flags = lambda text: (lambda j: (rules.judge(j, settings()), " ".join(j["flags"]))[1])(job(desc="Grill Pastry Sauces. " + text))
        self.assertIn("isn't in English", flags(self.GERMAN))
        for text in ("Work with patients on the ward. " * 20, "Nights. Forklift licence. Own car. " * 15 + "Call the site office and ask for Sam, or send your resume to us with the dates you can work.",
                     "Stelle in M\u00fcnchen"):
            self.assertNotIn("isn't in English", flags(text), text[:40])


class Dates(unittest.TestCase):
    def test_reading(self):
        self.assertEqual(ms_to_iso(0), "")
        self.assertEqual(parse_when("1970-01-01"), (None, False))
        self.assertEqual(parse_when(1770000000000), (None, False))     # a number where text belongs

    def test_age(self):
        now = dt.datetime(2026, 11, 7, 12, tzinfo=dt.timezone.utc)
        j = job(published="2026-11-05T00:00:00+01:00")
        resolve_dates(j, now, {})
        self.assertAlmostEqual(j["age_hours"], 61, delta=0.1)

    def test_no_date_uses_first_seen(self):
        j = job(published="", updated="2026-01-01T00:00:00Z")
        resolve_dates(j, NOW, {})
        self.assertTrue(j["date_unknown"])
        self.assertIn("date unknown", j["posted"])
        self.assertLess(j["age_hours"], 1)


class WhatAnAdWantsFirst(Case):
    """Money, bank details or a passport before there is a job."""
    MONEY = """You pay \u00a335 for your DBS check|You will need to pay \u00a338 for an enhanced DBS check|You'll have to pay a \u00a350 refundable deposit
        Contact us on WhatsApp. Small registration fee.|The registration fee must be paid before you start|We charge a training fee of \u00a3200
        Applicants must pay an admin fee of $45|Uniform deposit \u00a330, deducted from your first pay|DBS check (\u00a335, you pay)|DBS at your own expense
        Pay \u00a320 for your uniform|To apply, send \u00a325 to our office|A processing fee of $50 is required|You have to buy the starter kit for $80
        No experience needed and you pay $40 for the background check|Free uniform but a \u00a350 deposit is required
        There is a \u00a345 fee for your background check|You'll be charged \u00a330 for your DBS|The \u00a340 cost of the DBS will be taken from your first wage
        You pay a non-refundable fee of \u00a335.|You pay a small fee|Candidates pay a one-off charge of $40 for processing|You pay \u00a335 to apply|To apply you pay \u00a335
        Applicants must pay \u00a335 before the interview|You will be charged \u00a335 when you start|There is a fee of \u00a320 to apply|You pay an application cost of \u00a335"""
    PAPERS = """Send your bank details to apply|Please email a copy of your passport with your CV|WhatsApp your ID card and bank account number
        We need your name, address and bank details to register|We need a copy of your passport to apply|Send us a photo of your passport
        Please have your bank details ready and email them to us"""
    HONEST = """We pay for your DBS check|We will pay \u00a335 for your DBS check|Uniform provided|DBS check paid for by us|No registration fee|Registration fee covered
        There is no fee to apply and no deposit|We never ask you to pay a registration fee|You do not pay for your training|You pay nothing for your DBS check
        You pay attention to detail and enjoy training|You will pay suppliers and order equipment|Collect the \u00a350 deposit from guests at check-in
        Process registration fees from parents (\u00a350)|Your NMC registration fee is \u00a3120 a year|Pay \u00a312.50 an hour, uniform provided|Weekly pay by direct deposit
        Uniform provided and travel at your own expense|We'll send you a welcome pack|Help customers buy gift cards|Staff discount: you pay \u00a32 for a hot meal
        Bring your passport to the interview for the right to work check|You must have a valid passport|Beware of scams: never pay a \u00a350 registration fee
        Successful applicants will be asked for a copy of their passport|Once you have an offer, send us your bank details for payroll
        We will never ask for your bank details|Update customers' bank details in our system|If anyone asks you to pay a deposit, tell us|Send your CV today
        You'll reconcile bank deposits and prepare fee invoices|You will take payment and deposits from hotel guests|Bring photo ID on the day
        You will never pay a fee|We never ask candidates to pay a fee|You pay no fees|Employees pay a small charge for parking|Staff canteen: you pay \u00a33 a day for lunch
        Employees pay $40 a month for health insurance|You pay 5% into the pension and we pay \u00a312.50 an hour|Starters pay \u00a312.50 an hour|Clients pay a fee of \u00a335
        You will be paid \u00a312.50 an hour|Course fees paid|Our fee earners pay attention to detail|Workers pay: $22 an hour"""

    def each(self, ads):
        return [ad.strip() for ad in ads.replace("\n", "|").split("|")]

    def test_who_gets_a_warning_and_who_does_not(self):
        for ads, want in ((self.MONEY, [signals.MONEY_FIRST]), (self.PAPERS, [signals.PAPERS_FIRST]), (self.HONEST, [])):
            for ad in self.each(ads):
                self.assertEqual(signals.wants_first(ad), want, ad)
        self.assertEqual(signals.wants_first("Send your bank details.\nYou pay $99 to register."), [signals.MONEY_FIRST, signals.PAPERS_FIRST])

    def test_the_warning_is_in_the_list(self):
        honest, asks = "Grill, Pastry, Sauces. We pay for your background check.", "Grill, Pastry, Sauces. You pay $35 for your background check."
        body = self.scan([job(title="Line Cook", company="Asks", desc=asks, jid="1"), job(title="Line Cook", company="Honest", desc=honest, jid="2")])[0]
        self.assertEqual(body.count(f"Flag: {signals.MONEY_FIRST}"), 1)
        self.assertNotIn("$35", body)
        self.assertLess(body.index("- Honest"), body.index("- Asks"))           # and the honest one comes first

    def test_a_fee_in_the_field_for_the_pay(self):
        body = self.scan([job(title="Line Cook", company="Asks", desc="Grill, Pastry, Sauces.", salary_box="You pay $35 for your background check.")])[0]
        self.assertEqual(body.count(f"Flag: {signals.MONEY_FIRST}"), 1)

    def test_a_job_that_just_missed_brings_its_warning_along(self):
        ad = "Grill, Pastry, Sauces. $16.50 an hour. You pay $35 for your background check."
        body = self.scan([job(title="Line Cook", company="Asks", desc=ad)], contracts={"hourly_floor": 17.5}, pay_floor=0)[0]
        self.assertIn("JUST MISSED", body)
        self.assertEqual(body.count(signals.MONEY_FIRST), 1)

    def test_a_job_that_waited_a_day_keeps_its_warning(self):
        asks = job(title="Line Cook", company="Asks", desc="Grill, Pastry, Sauces. You pay $35 for your background check.", jid="1")
        self.scan([asks])
        self.scan([job(title="Line Cook", company="Later", desc="Grill, Pastry, Sauces.", jid="2")], now=NOW + dt.timedelta(days=1))
        again = [x for x in self.log("job", NOW + dt.timedelta(days=1)) if x.get("again")]
        self.assertEqual([x.get("notes") for x in again], [[signals.MONEY_FIRST]])

    def test_a_long_ad_takes_no_time(self):
        for part in ("send your ", "you pay ", "deposit ", "\u00a335 ", "you pay a small ", "you pay \u00a335 for the "):
            began = time.process_time()
            signals.wants_first(part * 3000)
            self.assertLess(time.process_time() - began, 2, part)


class HalfACharacter(Case):
    def test_it_does_not_end_the_search(self):
        """JSON allows it, and no file can hold it."""
        odd = job(title="Line \ud800 Cook", company="Ac\udfffme", desc="Grill and Pastry and Sauces \ud83d", jid="1\ud800", type="Full-time \ud800", extra_loc=["Chicago \ud800"])
        body, _, path = self.scan([odd, job(jid="2")])
        self.assertIn("Line \ufffd Cook - Ac\ufffdme", body)
        self.assertEqual(path.read_text(encoding="utf-8"), body)
        self.assertEqual(len(self.store.saved_postings(days=9999)), 2)

    def test_what_stays_and_what_goes(self):
        self.assertEqual(jobs.whole({"a": ["\ud800b", 1, None], "c": "\U0001f600 \u00e9"}), {"a": ["\ufffdb", 1, None], "c": "\U0001f600 \u00e9"})
        self.assertEqual(job(title="\u202eemcA\u2069 Cook", desc="a\u2066b")["title"], "emcA Cook")


if __name__ == "__main__":
    unittest.main()
