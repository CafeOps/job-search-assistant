import json
import os
import plistlib
import sys
import unittest
from unittest import mock

from helpers import Case, Web, card, client, job, posting

import start
from engine import rules
from engine.settings import Settings, check, load_config
from engine.sources import BOARDS

NURSE = {"titles": "registered nurse, care assistant", "place": "Leeds, England, United Kingdom", "miles": "15", "remote": "no", "hours": "part-time",
         "temporary": "no", "pay": "17.50", "employers": "", "skip_employers": "Acme Agency", "skip_titles": "manager", "skills": "phlebotomy", "warn": "nights"}


class Answers(unittest.TestCase):
    def test_answers_become_settings_that_work(self):
        cfg = start.make_settings(NURSE)
        self.assertEqual(check(cfg, {n: b.fields for n, b in BOARDS.items()}), [])
        self.assertEqual((cfg["currency"], cfg["contracts"]["hourly_floor"], cfg["pay_floor"], cfg["job_banks"]), ("GBP", 17.5, 0, ["nhs-jobs"]))
        s = Settings(cfg)
        judge = lambda title, desc="Care for patients.", **more: rules.rejudge(job(title=title, desc=desc, location="Leeds, England", **more), s)
        self.assertIsNone(judge("Staff Nurse - Ward 4"))                    # skills are a bonus, not a must
        self.assertIsNone(judge("Healthcare Assistant", "Care Assistant wanted. \u00a318 per hour, 20 hours per week."))
        self.assertEqual(judge("Registered Nurse", "\u00a314.20 per hour"), "under hourly floor")
        self.assertEqual(judge("Nurse Manager"), "title you don't want")
        self.assertEqual(judge("Bank Nurse"), "contract")
        self.assertEqual(judge("Registered Nurse", type="Full-time"), "job type you don't want")
        self.assertEqual(judge("Truck Driver"), "title not on your list")

    def test_the_least_pay_however_it_is_typed(self):
        for typed, want in {"38000": (38000, 18.27), "\u00a338,000 a year": (38000, 18.27), "40k": (40000, 19.23), "2600 a month": (31200, 15.0), "21.50": (0, 21.5),
                            "$22/hr": (0, 22), "550 a week": (28600, 13.75), "120 a day": (31200, 15.0), "1500 biweekly": (39000, 18.75), "": (0, 0)}.items():
            self.assertEqual(start.least_pay(typed), want, typed)
        self.assertEqual([x for x in ("480", "38k", "21.50", "2600", "480 a week") if start.pay_unclear(x, "United Kingdom")], ["480"])     # then it asks
        self.assertTrue(start.pay_unclear("250000", "Japan"))

    def test_only_remote(self):
        cfg = start.make_settings({**NURSE, "country": "United Kingdom", "remote": "only remote"})
        self.assertEqual((cfg["linkedin"]["searches"], cfg["allow_remote"]), ([{"location": "United Kingdom", "remote": True}], True))
        judge = lambda place, text: rules.rejudge(job(title="Nurse", location=place, desc=text), Settings(cfg))
        self.assertIsNone(judge("United Kingdom", "This is a fully remote role within the UK."))
        self.assertEqual(judge("Leeds, England", "On the ward."), "location")
        self.assertEqual([len(start.make_settings({**NURSE, "remote": x})["linkedin"]["searches"]) for x in ("no", "sure", "yes please")], [1, 2, 2])
        for typed in ("local only", "no, only near me"):
            self.assertEqual(start.make_settings({**NURSE, "remote": typed})["linkedin"]["searches"][0]["location"], NURSE["place"], typed)

    def test_what_ordinary_people_type_for_a_job(self):
        ads = {"accounts payable": ["AP Specialist"], "bank teller": ["Personal Banker"], "financial analyst": ["FP&A Analyst"], "auditors": ["Internal Audit Associate"],
               "sysadmin": ["Systems Administrator"], "network administrator": ["Network Engineer"], "security analyst": ["Cybersecurity Specialist"],
               "project manager": ["Project Coordinator"], "help desk": ["Service Desk Analyst"], "underwriter": ["Underwriting Assistant"],
               "RN": ["Registered Nurse"], "finance": ["Financial Analyst", "Accountant", "Bookkeeper"], "nurses": ["Staff Nurse", "Registered Nurses (Ward 4)"], "nursing": ["Staff Nurse", "RN - Med Surg"], "cleaning jobs": ["Cleaner", "Cleaning Operative"],
               "admin": ["Administrator", "Office Assistant", "Receptionist"], "office work": ["Office Administrator"], "driving": ["HGV Drivers", "Delivery Driver"],
               "cook/chef": ["Chef de Partie", "Line Cook"], "cook and chef": ["Sous Chef", "Cook"], "truck drivers": ["Lorry Driver"], "waitress": ["Waiting Staff"],
               "warehouse work": ["Picker Packer"], "childcare": ["Nursery Practitioner"], "IT": ["Service Desk Analyst"], "sales": ["Sales Executive"], "engineering": ["Mechanical Engineer"]}
        for typed, titles in ads.items():
            s = Settings(start.make_settings({**NURSE, "titles": typed, "hours": "both", "skip_titles": ""}))
            for title in titles:
                self.assertIsNone(rules.rejudge(job(title=title, desc="Join us.", location="Leeds, England"), s), f"{typed}: {title}")
        for typed, title in (("financial analyst", "Financial Planner, Acme Financial Planning"), ("graphic designer", "Kitchen Designer"), ("qa tester", "Quality Assurance Technician, Bakery")):
            s = Settings(start.make_settings({**NURSE, "titles": typed, "hours": "both", "skip_titles": ""}))
            self.assertIsNotNone(rules.rejudge(job(title=title, desc="Join us.", location="Leeds, England"), s), f"{typed}: {title}")
        self.assertEqual(start.search_words(["Registered Nurse", "nurses", "cleaning jobs"]), ["Registered Nurse", "nurse", "cleaner", "housekeeper"])
        self.assertEqual(start.title_words(["health and safety officer"])[0], "health and safety officer")       # one job, not two
        self.assertEqual([start.search_words([x]) for x in ("Nurse / RN", "DevOps", "analytics", "AP/AR clerk")], [["Nurse", "RN"], ["DevOps"], ["analytics"], ["AP/AR clerk"]])
        self.assertEqual([start.title_words([x])[0] for x in ("warehouse associates", "financial analysts", "paramedics", "coaches", "RNs")],
                         ["warehouse associate", "financial analyst", "paramedic", "coach", "rn"])
        s = Settings(start.make_settings({**NURSE, "titles": "HR", "skip_titles": ""}))
        self.assertIsNotNone(rules.rejudge(job(title="Cleaner (20 hrs)", desc="Clean.", location="Leeds, England"), s))

    def test_distance_and_hours_in_words(self):
        self.assertEqual([start.in_miles(x) for x in ("1 hour", "half an hour", "45 minutes", "30 km", "25", "", "any distance")], [30, 15, 22, 19, 25, 25, 100])
        self.assertEqual([start.in_miles(x) for x in ("1 hr 30 min", "an hour and a half", "20 miles (kingston)")], [45, 45, 20])
        types = lambda hours: start.make_settings({**NURSE, "hours": hours})["exclude_types"][3:]
        self.assertEqual([types(x) for x in ("full-time or part-time", "full-time", "part time", "both")], [[], ["part-time"], ["full-time"], []])
        self.assertEqual(start.least_pay("35 thousand"), (35000, 16.83))

    def test_a_nurse_gets_no_vet_nurse_jobs(self):
        skipped = lambda titles: start.make_settings({**NURSE, "titles": titles})["title_exclude_words"]
        self.assertEqual([w in skipped("community nurse") for w in ("veterinary", "nurse associate")], [True, True])
        for own in ("veterinary nurse", "vet nurse"):
            self.assertFalse({"veterinary", "vet"} & set(skipped(own)))
        self.assertNotIn("veterinary", skipped("line cook"))

    def test_people_write_the_no_again(self):
        cfg = start.make_settings({**NURSE, "skip_titles": "no nights, Manager", "skip_employers": "staffing agencies, Acme Agency Ltd"})
        s = Settings(cfg)
        self.assertEqual(cfg["title_exclude_words"][:3], ["nights", "night", "Manager"])
        self.assertEqual(start.unwanted("no nights or weekends"), ["nights", "night", "weekends", "weekend"])
        self.assertFalse(s.exclude_companies.search("Walter Reed National Medical Center") or s.exclude_companies.search("Hays CISD"))
        self.assertTrue(s.exclude_companies.search("ABC Staffing") and s.exclude_companies.search("Acme Agency Ltd"))
        self.assertFalse(s.exclude_companies.search("City Hospital"))

    def test_no_is_not_a_word_to_look_for(self):
        cfg = start.make_settings({**NURSE, "skip_employers": "nope", "skip_titles": "None", "skills": "n/a", "warn": "No."})
        self.assertEqual([cfg[k] for k in ("exclude_companies", "skills", "watch_for")], [[], [], []])
        self.assertNotIn("no", cfg["title_exclude_words"])

    def test_part_time_and_salaried_jobs_against_an_hourly_wish(self):
        s = Settings(start.make_settings({**NURSE, "hours": "both", "pay": "17.50"}))
        judge = lambda text, **more: rules.rejudge(job(title="Nurse", desc="Ward. " + text, location="Leeds, England", **more), s)
        self.assertIsNone(judge("\u00a322 per hour, 20 hours per week"))
        self.assertEqual(judge("Salary: \u00a320,000 a year"), "under hourly floor")
        self.assertIsNone(judge("Salary: \u00a334,500 a year. 37.5 hours per week."))         # 17.69 an hour
        self.assertEqual(judge("Salary: \u00a334,500 a year. 40 hours per week."), "under hourly floor")
        weekly = Settings(start.make_settings({**NURSE, "hours": "both", "pay": "450 a week"}))
        for text, want in (("Salary of \u00a314,026 per annum, 20 hours per week.", None), ("Salary of \u00a39,000 per annum, 20 hours per week.", "under pay floor")):
            self.assertEqual(rules.rejudge(job(title="Nurse", desc=text, location="Leeds, England"), weekly), want, text)
        yearly = Settings(start.make_settings({**NURSE, "hours": "both", "pay": "40k"}))
        self.assertIsNone(rules.rejudge(job(title="Nurse", desc="\u00a322 per hour, 20 hours per week", location="Leeds, England"), yearly))
        few = job(title="Nurse", desc="\u00a322 per hour, 10 hours per week", location="Leeds, England")
        self.assertIsNone(rules.rejudge(few, yearly))
        self.assertIn("pays less than you asked for", " ".join(few["flags"]))
        most = job(title="Nurse", type="Part-time", desc="Pay: up to \u00a322 per hour", location="Leeds, England")
        rules.rejudge(most, yearly)
        self.assertEqual(most["pay"], "up to \u00a322.00 an hour")
        part = job(title="Nurse", type="Part-time", desc="\u00a322 to \u00a324.50 per hour", location="Leeds, England")
        rules.rejudge(part, yearly)
        self.assertEqual(part["pay"], "\u00a322.00 to \u00a324.50 an hour")          # no hours, so no made-up year

    def test_the_word_that_counts(self):
        fits = lambda wanted, title: rules.by_listing(job(title=title), Settings({"wanted_titles": start.title_words([wanted])})) is None and bool(
            Settings({"wanted_titles": start.title_words([wanted])}).lane.search(title))
        for wanted, good, bad in (("Registered Nurse", "RN - Med Surg", "Nursing Home Cook"), ("data analyst", "BI Analyst", "Data Entry Clerk"),
                                  ("warehouse worker", "Warehouse Associate", "Truck Driver"), ("finance assistant", "Finance Officer", "Finance Director"),
                                  ("pediatric nurse", "Nurse, Children's Ward", "Pediatric Dentist"), ("cashier", "Store Associate", "Cash Management Lead")):
            self.assertTrue(fits(wanted, good), f"{wanted}: {good}")
            self.assertFalse(fits(wanted, bad), f"{wanted}: {bad}")
        self.assertIsNone(rules.judge(job(title="Director of Sales", seniority="Director"), Settings({"keywords": ["director of sales"], "location_words": ["chicago"]})))

    def test_only_a_changed_answer_changes_a_setting(self):
        old = start.make_settings(NURSE)
        old["min_skills"], old["contracts"]["min_months"], old["linkedin"]["enabled"], old["wanted_titles"] = 1, 12, False, ["nurse", "matron"]
        new = start.make_settings({**NURSE, "pay": "21.50"}, old)
        self.assertEqual((new["min_skills"], new["contracts"], new["linkedin"]["enabled"], new["wanted_titles"]),
                         (1, {"allowed": False, "hourly_floor": 21.5, "min_months": 12}, False, ["nurse", "matron"]))

    def test_settings_written_by_an_ai_become_the_first_answers(self):
        cfg = {"keywords": ["cook"], "wanted_titles": ["cook", "chef"], "linkedin": {"searches": [{"location": "Cork, Ireland", "distance": 10}]}, "pay_floor": 30000,
               "skills": [["haccp", "food safety"]], "min_skills": 1, "contracts": {"allowed": False}, "exclude_types": ["part-time"]}
        a = start.answers_from(cfg)
        self.assertEqual(a["hours"], "full-time")
        self.assertEqual((a["titles"], a["title_words"], a["place"], a["miles"], a["pay"], a["skills"], a["temporary"]),
                         ("cook", "cook, chef", "Cork, Ireland", "10", "30000", "haccp", "no"))
        new = start.make_settings({**a, "miles": "30 km"}, {**cfg, "_answers": a})
        self.assertEqual((new["linkedin"]["searches"][0]["distance"], new["skills"], new["min_skills"]), (19, [["haccp", "food safety"]], 1))

    def test_what_was_set_by_hand_stays(self):
        old = {**start.make_settings(NURSE), "max_picks": 5, "email": {"mode": "smtp", "to": "sam@example.com"}}
        new = start.make_settings({**NURSE, "pay": "38000", "remote": "yes"}, old)
        self.assertEqual((new["max_picks"], new["email"]["mode"], new["pay_floor"], len(new["linkedin"]["searches"])), (5, "smtp", 38000, 2))


class ReadyMade(unittest.TestCase):
    """examples/searches: one file per kind of work. Each has to let a fitting advert through and keep a wrong one out."""
    FITS = {"nurse-england": ("Staff Nurse - Ward 4", "Dental Nurse"), "nurse-united-states": ("RN - Med Surg", "Travel Registered Nurse"),
            "electrician-united-states": ("Industrial Electrician", "Electrician Sales Estimator"), "school-support-canada": ("School Secretary", "School Principal"),
            "teacher-england": ("Year 4 Teacher", "Headteacher"), "warehouse-and-driving-canada": ("Warehouse Associate", "Warehouse Manager"),
            "retail-and-hospitality-ireland": ("Barista", "Area Sales Manager"), "office-and-reception-united-states": ("Receptionist", "Senior Office Coordinator"),
            "bookkeeping-australia": ("Bookkeeper", "Senior Payroll Officer"), "care-work-england": ("Care Assistant", "Care Home Manager"),
            "finance-and-banking-canada": ("Accounts Payable Specialist", "Finance Director"),
            "it-support-and-systems-united-states": ("Service Desk Technician", "IT Support Manager"),
            "software-and-data-remote": ("Data Analyst", "Senior Data Analyst"), "student-and-first-job": ("Marketing Intern", "Marketing Manager")}

    def test_each_kind_of_work(self):
        folder = start.HERE.parent / "examples" / "searches"
        self.assertEqual(sorted(f.stem for f in folder.glob("*.json")), sorted(self.FITS))
        for name, (good, bad) in self.FITS.items():
            with self.subTest(name):
                cfg = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
                self.assertEqual(check(cfg, {n: b.fields for n, b in BOARDS.items()}, example=load_config(start.HERE / "config.example.json")), [])
                s, place = Settings(cfg), cfg["linkedin"]["searches"][0]["location"]
                kind = "Internship" if "Intern" in good else "Full-time"
                self.assertIsNone(rules.rejudge(job(title=good, desc="Join our team.", location=place, type=kind), s))
                self.assertIsNotNone(rules.rejudge(job(title=bad, desc="Join our team.", location=place), s))
                self.assertEqual(rules.rejudge(job(title=good, desc="Join our team.", location="Oslo, Norway", type=kind), s), "location")


class Conversation(Case):
    @staticmethod
    def ai():
        raise start.NoAnswer("none here")

    def setUp(self):
        super().setUp()
        self.really = start.jobscan.daily_job              # never the daily search of the person who runs these tests
        quiet = mock.patch.object(start.jobscan, "daily_job", lambda: None)
        quiet.start()
        self.addCleanup(quiet.stop)

    def test_a_short_list_offers_the_titles_that_came_up_a_lot(self):
        for typed, want in (("1", ["nurse", "carer"]), ("the support worker ones", ["nurse", "support worker"]), ("yes", ["nurse", "carer", "support worker"]), ("yes 2", ["nurse", "support worker"]),
                            ("yes, carer", ["nurse", "carer"]), ("no", ["nurse"]), ("", ["nurse"])):
            self.store.update_status(near_titles=[["carer", 9], ["support worker", 4]])
            t = start.Talk(self.store, client(), ask=lambda prompt: typed, say=lambda line: None)
            t.file, cfg = self.folder / "c.json", {"keywords": ["nurse"], "wanted_titles": ["nurse"]}
            self.assertEqual(t.widen(cfg), want != ["nurse"], typed)
            self.assertEqual(cfg["wanted_titles"], want)
        self.store.update_status(near_titles=[])
        self.assertFalse(start.Talk(self.store, client(), ask=lambda prompt: self.fail("nothing to ask")).widen({"wanted_titles": ["nurse"]}))

    def talk(self, web, *typed):
        typed, said = list(typed), []
        store_folder = self.folder / "scan"
        t = start.Talk(start.Store(store_folder), client(web), ask=lambda prompt: typed.pop(0), say=lambda line="": said.append(str(line)), find_ai=self.ai)
        t.menu(self.folder / "scanner-config.json")
        self.assertEqual(typed, [])
        return "\n".join(said), t.store

    def web(self):
        web = Web().add("typeaheadType=GEO", [{"id": "1", "displayName": "Leeds, England, United Kingdom"}]).add("search_xml", "<nhsJobs></nhsJobs>")
        web.add("typeaheadType=COMPANY", [{"id": "9", "displayName": "Leeds Trust"}]).add("companies.csv", "ats,name,slug,url,options\nlever,Other,o,https://jobs.lever.co/o,\n")
        web.add("/jobs/search?", card(1, "Staff Nurse", "Leeds Trust", "Leeds, England") + card(2, "Truck Driver", "Haul", "Leeds, England"))
        return web.add("seeMoreJobPostings", "").add("jobPosting/", posting("<p>We care for patients. Five years of experience and NMC registration.</p>"))

    def test_from_nothing_to_a_first_list_and_an_opinion(self):
        said, store = self.talk(self.web(), "registered nurse", "", "Leeds", "yes", "", "", "", "", "", "Leeds Trust", "", "", "", "", "1 yes", "8")
        cfg = json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["linkedin"]["searches"], [{"location": "Leeds, England, United Kingdom", "distance": 25}])
        self.assertEqual(cfg["linkedin"]["employers"], ["Leeds Trust"])
        self.assertIn("1. Staff Nurse - Leeds Trust", said)
        self.assertIn("Asks for: Five years of experience and NMC registration", said)
        self.assertNotIn("Truck Driver -", said)
        self.assertEqual(store.outbox()["jobs"], [])                # it was read, so it doesn't come back
        self.assertIn('"answer": "yes"', "".join(f.read_text(encoding="utf-8") for f in store.log.iterdir()))

    def test_a_local_ai_is_found_and_told_who_the_user_is(self):
        class Model:
            model = "qwen"

            def answer(self, question):
                return "FIT: yes\nWHY: It is ward work.\nQUOTE: We care for patients"
        self.ai = Model
        original, start.Scan.__init__.__defaults__ = start.Scan.__init__.__defaults__, (*start.Scan.__init__.__defaults__[:-1], Model())
        self.addCleanup(setattr, start.Scan.__init__, "__defaults__", original)
        said, store = self.talk(self.web(), "registered nurse", "", "Leeds", "yes", "", "", "", "", "", "", "", "", "phlebotomy", "nights", "yes", "8 years on a ward", "", "8")
        self.assertIn("My experience: 8 years on a ward", (self.folder / "about.txt").read_text(encoding="utf-8"))
        self.assertIn('Your local AI: yes. It is ward work. ("We care for patients")', said)

    def test_a_changed_answer_keeps_employers_that_were_added_by_hand(self):
        by_hand = {"company": "Acme", "ats": "lever", "slug": "acme"}
        cfg = {**start.make_settings(NURSE), "watchlist": [by_hand], "_added": {"watchlist": [], "employers": ["Old Trust"]}}
        cfg["linkedin"]["employers"] = ["Old Trust", "Added By Hand"]
        (self.folder / "scanner-config.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.talk(self.web(), "3", "", "", "", "", "", "", "", "", "Leeds Trust", "", "", "", "", "8")
        new = json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))
        self.assertEqual((new["watchlist"], new["linkedin"]["employers"]), ([by_hand], ["Added By Hand", "Leeds Trust"]))

    def test_the_towns_own_employers(self):
        web = self.web().add("companies.csv", "ats,name,slug,url,options\nlever,Leeds Hospital,lh,https://jobs.lever.co/lh,\nlever,Leeds Schools,ls,https://jobs.lever.co/ls,\n"
                                              "lever,Leeds Zoo,lz,https://jobs.lever.co/lz,\n").add("postings/", [])
        asked = []
        t = start.Talk(self.store, client(web), ask=lambda prompt: "1 2", say=asked.append)
        cfg = t.employers(["Leeds"], start.make_settings(NURSE))
        self.assertEqual([w["company"] for w in cfg["watchlist"]], ["Leeds Zoo", "Leeds Schools"])       # the shortest names first
        self.assertIn("1 Leeds Zoo   2 Leeds Schools   3 Leeds Hospital", "\n".join(asked))

    def test_a_town_becomes_the_employers_that_were_picked(self):
        web = self.web().add("companies.csv", "ats,name,slug,url,options\nlever,Leeds Zoo,lz,https://jobs.lever.co/lz,\nlever,Leeds Schools,ls,https://jobs.lever.co/ls,\n")
        web.add("postings/", [])
        self.talk(web, "registered nurse", "", "Leeds", "yes", "", "", "", "", "", "Leeds", "", "", "", "", "2", "", "8")
        saved = lambda: json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))
        self.assertEqual((saved()["_answers"]["employers"], [w["slug"] for w in saved()["watchlist"]]), ("Leeds Schools", ["ls"]))
        asked = len(web.asked)
        self.talk(web, "3", "", "", "", "", "", "", "", "20", "", "", "", "", "", "8")       # only the pay changes: the employers stay, and nobody is asked again
        self.assertEqual(([w["slug"] for w in saved()["watchlist"]], saved()["contracts"]["hourly_floor"]), (["ls"], 20))
        self.assertFalse([u for u in web.asked[asked:] if "COMPANY" in u or "postings/" in u])

    def test_the_link_of_a_job_site(self):
        t = start.Talk(self.store, client(self.web().add("postings/acme", [])), ask=lambda prompt: self.fail("nothing to ask"), say=lambda line: None)
        self.assertEqual([w["slug"] for w in t.employers(["https://jobs.lever.co/acme"], start.make_settings(NURSE))["watchlist"]], ["acme"])

    def test_a_setting_that_is_too_tight_is_loosened_with_one_yes(self):
        web = self.web().add("/jobs/search?", card(1, "Staff Nurse", "Leeds Trust", "Leeds, England") + card(2, "Ward Helper", "Haul", "Leeds, England"))
        web.add("jobPosting/2", posting("<p>Help on the ward. Phlebotomy is useful.</p>"))
        said, _ = self.talk(web, "registered nurse", "", "Leeds", "yes", "", "", "", "", "", "", "", "", "phlebotomy", "", "", "4", "yes", "8")
        self.assertIn("What if you ask only 1 of your skills of a job with another title? Then 1 more would have fitted: Ward Helper - Haul", said)
        self.assertIn("- Ward Helper - Haul (Leeds, England): https://www.linkedin.com/jobs/view/2/", said)      # the next search only looks at new ads
        self.assertEqual(json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))["min_skills_other_titles"], 1)
        report = said[said.index("HOW YOUR JOB SEARCH"):said.index("What if you")]
        for name in ("min_skills", "jobscan.py", "exclude_types", "hourly_floor", "linkedin.pages"):
            self.assertNotIn(name, report)

    def test_a_place_that_linkedin_does_not_know(self):
        web = self.web().add("typeaheadType=GEO", [])
        self.talk(web, "registered nurse", "", "Smallville, Ireland", "", "", "", "", "", "", "", "", "", "", "", "8")
        saved = json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["linkedin"]["searches"][0]["location"], "Smallville, Ireland")

    def test_applied_twice_is_one_application(self):
        t = start.Talk(start.Store(self.folder / "scan"), client(), say=lambda line: None)
        x = {"company": "Diner", "title": "Line Cook", "source": "linkedin", "link": "https://x/1"}
        t.applications([x])
        self.assertIn("1 applications sent", t.applications([x]))
        self.assertIn("2 applications sent", t.applications([{**x, "link": "https://x/2"}]))         # another opening with the same title

    def test_a_setup_that_was_interrupted_goes_on(self):
        web = self.web().add("companies.csv", "ats,name,slug,url,options\nlever,Leeds Zoo,lz,https://jobs.lever.co/lz,\n").add("postings/", [])
        first = ("registered nurse", "", "Leeds", "yes", "", "", "", "", "", "Leeds Zoo", "", "", "", "")
        with mock.patch.object(start.Talk, "employers", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.talk(web, *first)
        said, _ = self.talk(web, "", "8")           # nothing is asked again
        self.assertIn("Your answers are still here", said)
        saved = json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))
        self.assertEqual(([w["slug"] for w in saved["watchlist"]], "_unfinished" in saved), (["lz"], False))

    def test_a_plain_yes_keeps_the_words(self):
        for typed in ("yes", "ok", "Enter", "that's fine"):
            self.setUp()
            self.talk(self.web(), "registered nurse", typed, "Leeds", "yes", "", "", "", "", "", "", "", "", "", "", "", "8")
            saved = json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["wanted_titles"][:2], ["registered nurse", "nurse"], typed)

    def test_about_txt_follows_the_answers_until_the_user_writes_in_it(self):
        about, first = self.folder / "about.txt", ("registered nurse", "", "Leeds", "yes", "", "", "", "", "", "", "", "", "", "", "")
        self.talk(self.web(), *first, "7", "1", "8 years on a ward", "8")
        again = lambda pay: self.talk(self.web(), "3", "", "", "", "", "", "", "", pay, "", "", "", "", "", "8")[0]
        again("20")
        self.assertIn("Least pay: 20", about.read_text(encoding="utf-8"))
        self.assertIn("8 years on a ward", about.read_text(encoding="utf-8"))
        about.write_text("I am a nurse. Only days.", encoding="utf-8")
        self.assertIn("Check that it still says what you want", again("22"))
        self.assertEqual(about.read_text(encoding="utf-8"), "I am a nurse. Only days.")

    def test_a_question_about_any_linkedin_job(self):
        web = self.web().add("jobPosting/4000000009", '<h2 class="top-card-layout__title">Ward Clerk</h2>' + posting("<p>Answer the phone on the ward.</p>"))
        self.talk(web, "registered nurse", "", "Leeds", "yes", "", "", "", "", "", "", "", "", "", "", "", "7", "https://www.linkedin.com/jobs/search/?currentJobId=4000000009&geoId=1",
                  "8 years on a ward", "8")
        question = (self.folder / "ask-an-ai.txt").read_text(encoding="utf-8")
        self.assertIn("Ward Clerk", question)
        self.assertIn("Answer the phone on the ward.", question)
        self.assertIn("https://www.linkedin.com/jobs/view/4000000009/\n", question)

    def test_a_question_for_any_ai_chat(self):
        said, _ = self.talk(self.web(), "registered nurse", "", "Leeds", "yes", "", "", "", "", "", "", "", "", "phlebotomy", "", "", "7", "1", "8 years on a ward", "8")
        question = (self.folder / "ask-an-ai.txt").read_text(encoding="utf-8")
        for words in ("Never make up experience", "My experience: 8 years on a ward", "Staff Nurse - Leeds Trust", "Five years of experience and NMC registration"):
            self.assertIn(words, question)
        self.assertIn("ask-an-ai.txt", said)

    def test_a_skipped_word_also_goes_from_the_other_names(self):
        s = lambda **over: Settings(start.make_settings({**NURSE, "titles": "office administrator", "skip_titles": "senior, manager", **over}))
        self.assertEqual(rules.by_listing(job(title="Office Manager"), s()), "title you don't want")
        self.assertIsNone(rules.by_listing(job(title="Office Manager"), s(titles="office manager")))       # that one was typed

    def test_the_scan_need_not_ask_for_an_employer_again(self):
        web = Web().add("query=Acme+Life", [{"id": "7", "displayName": "Acmelife"}]).add("query=Acmelife", []).add("companies.csv", "ats,name,slug,url,options\n")
        t = start.Talk(start.Store(self.folder / "scan"), client(web), say=lambda line: None)
        cfg = t.employers(["Acme Life"], {"linkedin": {}})
        self.assertEqual(cfg["linkedin"]["employers"], ["Acmelife"])         # how LinkedIn writes it, and it doesn't find that
        remembered = json.loads((self.folder / "scan" / "lookups.json").read_text(encoding="utf-8"))
        self.assertEqual(start.LinkedIn(client(web), remembered).company("Acmelife"), {"id": "7", "name": "Acmelife"})

    def test_a_name_that_several_employers_share(self):
        t = start.Talk(self.store, client(), ask=lambda prompt: "2", say=lambda line: None)
        found = [{"company": "Lakeside Health Ohio"}, {"company": "Lakeside Health Texas"}]
        self.assertEqual(t.which("Lakeside Health", found), [found[1]])
        self.assertEqual(t.which("Home Depot", [{"company": "The Home Depot"}, {"company": "Home Depot Canada"}]), [{"company": "The Home Depot"}])
        self.assertEqual(t.which("Nobody", []), [])

    def test_an_employer_that_is_in_the_list_twice(self):
        web = self.web().add("companies.csv", "ats,name,slug,url,options\nlever,Acme,old,https://jobs.lever.co/old,\nlever,Acme,new,https://jobs.lever.co/new,\n")
        web.add("postings/old", []).add("postings/new", [{"id": "1", "text": "Nurse", "hostedUrl": "https://l/1"}])
        t = start.Talk(self.store, client(web), ask=lambda prompt: self.fail("nothing to ask"), say=lambda line: None)
        self.assertEqual(t.employers(["Acme"], start.make_settings(NURSE))["watchlist"][0]["slug"], "new")

    def test_an_area_instead_of_a_town(self):
        web = self.web().add("typeaheadType=GEO", [{"id": "5", "displayName": "New York City Metropolitan Area"}])
        web.add("/jobs/search?", card(1, "Line Cook", "Diner", "New York, NY"))
        said, _ = self.talk(web, "cook", "", "New York", "yes", "", "", "", "", "18", "", "", "", "", "", "1 applied", "6", "8")
        cfg = json.loads((self.folder / "scanner-config.json").read_text(encoding="utf-8"))
        self.assertEqual((cfg["currency"], cfg["remote_country"]), ("USD", "United States"))
        self.assertIn("1. Line Cook - Diner", said)
        self.assertEqual(cfg["exclude_postings"], ["Diner | Line Cook | https://www.linkedin.com/jobs/view/1/"])     # applied: never offered again
        self.assertIn("| Diner | Line Cook |  | Applied. Source: linkedin. https://www.linkedin.com/jobs/view/1/ |", (self.folder / "PIPELINE.md").read_text(encoding="utf-8"))
        self.assertIn("1 applications sent", said)

    def test_an_employer_without_openings_today_is_kept(self):
        web = self.web().add("companies.csv", "ats,name,slug,url,options\nlever,Acme,acme,https://jobs.lever.co/acme,\n").add("postings/acme", [])
        t = start.Talk(self.store, client(web), say=lambda line: None)
        self.assertEqual(t.employers(["Acme"], start.make_settings(NURSE))["watchlist"], [{"company": "Acme", "ats": "lever", "slug": "acme"}])

    def test_times_and_folders(self):
        typed, ran = ["25:00", "soon", "7:30 pm"], []
        t = start.Talk(self.store, client(), ask=lambda prompt: typed.pop(0), say=lambda line: None)
        t.file, cfg = self.folder / "c.json", start.make_settings(NURSE)
        del cfg["email"]        # settings written by hand can leave it out
        with mock.patch.object(start.subprocess, "run", lambda command, check: ran.append(command) or mock.Mock(returncode=0)), \
                mock.patch.object(start.sys, "platform", "win32"):
            t.daily(cfg)
        self.assertEqual((ran[0][-1], cfg["email"]["open_list"]), ("19:30", True))
        typed[:] = ["stop"]
        with mock.patch.object(start.subprocess, "run", lambda command, check: ran.append(command) or mock.Mock(returncode=0)), \
                mock.patch.object(start.sys, "platform", "win32"):
            t.daily(cfg)
        self.assertEqual(ran[-1][-1], "-Uninstall")
        typed[:], said = [""], []
        t.say = said.append
        with mock.patch.object(start.subprocess, "run", lambda command, check: mock.Mock(returncode=1)), mock.patch.object(start.sys, "platform", "darwin"):
            t.daily(cfg)            # a Mac that refuses, for example because the kit is in Downloads
        self.assertEqual(said[-1], "  That did not work. The lines above say why.")
        folders = [str(start.HERE), str(self.folder / "mine")]
        with mock.patch.object(start.paths, "is_chosen", lambda: False), mock.patch.object(start.paths, "data_dir", lambda: self.folder), \
                mock.patch.object(start.paths, "set_data_dir", lambda p: p):
            self.assertEqual(start.data_folder(lambda prompt: folders.pop(0), lambda line: None).name, "mine")      # never inside the kit

    def daily(self, job, *typed, platform="win32", email=None):
        """The menu's question about another copy. -> (the commands that ran, what was said)"""
        ran, said, typed = [], [], list(typed)
        t = start.Talk(self.store, client(), ask=lambda prompt: typed.pop(0), say=said.append)
        t.file, cfg = self.folder / "c.json", {**start.make_settings(NURSE), "email": email or {}}
        with mock.patch.object(start.jobscan, "daily_job", lambda: job), mock.patch.object(start.sys, "platform", platform), \
                mock.patch.object(start.subprocess, "run", lambda command, check: ran.append(command) or mock.Mock(returncode=0)):
            t.other_copy(cfg)
        self.assertEqual((typed, cfg["email"], t.file.exists()), ([], email or {}, False))        # the settings stay as they are
        return ran, "\n".join(said)

    def test_an_update_takes_the_daily_search_along(self):
        old = self.folder / "old kit" / "scanner"
        mine = self.folder / "Their Job Hunt"
        mine.mkdir()
        job = {"at": "06:45", "folder": old, "mail": "smtp", "data": str(mine)}
        self.assertEqual(self.daily(None), ([], ""))                                       # it was never switched on
        self.assertEqual(self.daily({**job, "folder": start.HERE}), ([], ""))              # it starts this copy
        ran, said = self.daily(job, "", email={"smtp_host": "smtp.example.com", "to": "sam@example.com"})
        self.assertEqual(ran[0][-6:], ["-Time", "06:45", "-Mail", "smtp", "-DataDir", str(mine)])         # two people can share a computer
        self.assertIn("old kit, which is gone, so nothing runs. Shall it start this one?", said)
        old.mkdir(parents=True)
        (old / "jobscan.py").write_text("")
        ran, said = self.daily(job, "no")
        self.assertEqual((ran, "which is gone" in said), ([], False))
        self.assertEqual(self.daily(job), ([], ""))                                        # a no counts, until that folder is gone or the next version comes
        self.store.update_status(keep_copy=self.store.status()["keep_copy"].replace(str(start.HERE), "the version before"))
        self.assertIn("Shall it start this one?", self.daily(job, "no")[1])
        (old / "jobscan.py").unlink()
        self.assertEqual(len(self.daily(job, "yes")[0]), 1)

    def test_an_older_copy_never_takes_over(self):
        there = self.folder / "newer kit" / "scanner"
        there.mkdir(parents=True)
        (there / "jobscan.py").write_text("")
        (there.parent / "VERSION").write_text("99.0.0\n")
        ran, said = self.daily({"at": "07:00", "folder": there, "mail": "", "data": ""})
        self.assertEqual(ran, [])
        self.assertIn("This is an older copy of the kit", said)

    def test_the_mac_gets_the_python_that_can_do_the_job(self):
        job = {"at": "07:00", "folder": self.folder / "gone" / "scanner", "mail": "", "data": str(self.folder / "gone too")}
        for has_keyring, email, mine in ((False, {"mode": "none"}, True), (False, {"mode": "smtp"}, False), (True, {"mode": "smtp"}, True)):
            with mock.patch.object(start.importlib.util, "find_spec", lambda name: has_keyring or None):
                ran, _ = self.daily(job, "", platform="darwin", email=email)
            self.assertEqual((ran[0][0], f"PYTHON={sys.executable}" in ran[0], ran[0][-1]), ("/usr/bin/env", mine, "07:00"), (has_keyring, email))
            self.assertIn(f"DATA_DIR={self.store.folder.parent}", ran[0])

    def test_what_a_mac_says_about_its_daily_search(self):
        plist = self.folder / "Library" / "LaunchAgents" / "com.jobsearchassistant.scan.plist"
        plist.parent.mkdir(parents=True)
        run, here = self.folder / "kit" / "scanner" / "run.sh", start.jobscan.HERE
        def says(folder, known=0):
            plist.write_bytes(plistlib.dumps({"ProgramArguments": ["/bin/bash", str(folder / "run.sh")], "StartCalendarInterval": {"Hour": 7, "Minute": 5}, "EnvironmentVariables": {"MAIL": "none", "JOBHUNT_DATA_DIR": "/Users/sam/Job Hunt"}}))
            with mock.patch.object(start.jobscan, "daily_job", self.really), mock.patch.object(start.Path, "home", lambda: self.folder), mock.patch.object(start.sys, "platform", "darwin"), \
                    mock.patch.object(start.os, "getuid", lambda: 501, create=True), mock.patch.object(start.jobscan.subprocess, "run", lambda *a, **k: mock.Mock(returncode=known)):
                self.assertEqual(self.really(), {"at": "07:05", "folder": folder, "mail": "none", "data": "/Users/sam/Job Hunt"})
                return start.jobscan.next_run()
        self.assertEqual(says(here), "daily at 07:05")
        self.assertIn("this Mac let go of it", says(here, known=113))
        self.assertIn("which is gone, so nothing runs", says(run.parent))
        run.parent.mkdir(parents=True)
        (run.parent / "jobscan.py").write_text("")
        self.assertIn("(but it starts the copy in", says(run.parent))

    def test_what_windows_says_about_its_daily_search(self):
        folder = self.folder / "Kit & Co" / "scanner"
        xml = ("<Task><Triggers><CalendarTrigger><StartBoundary>2026-12-27T18:30:00-05:00</StartBoundary></CalendarTrigger></Triggers><Actions><Exec><Arguments>-NoProfile -File &quot;"
               + str(folder / "run.ps1").replace("&", "&amp;") + "&quot; -Mail claude -Python &quot;C:\\py.exe&quot; -DataDir &quot;D:\\Job Hunt&quot;</Arguments></Exec></Actions></Task>")
        with mock.patch.object(start.sys, "platform", "win32"), mock.patch.object(start.jobscan.subprocess, "run", lambda *a, **k: mock.Mock(stdout=xml.encode("ascii", "replace"))), \
                mock.patch.object(start.jobscan, "OEM", "utf-8"):
            self.assertEqual(self.really(), {"at": "18:30", "folder": folder, "mail": "claude", "data": "D:\\Job Hunt"})

    def test_the_last_list_is_the_last_one_with_jobs(self):
        out = self.folder / "scan" / "out"
        out.mkdir(parents=True)
        for age, (name, text) in enumerate((("2027-02-10-070000.txt", "1. Cook\nLink: x"), ("2027-02-10.txt", "Nothing new."))):
            (out / name).write_text(text, encoding="utf-8")
            os.utime(out / name, (age, age))
        (self.folder / "scanner-config.json").write_text(json.dumps(start.make_settings(NURSE)), encoding="utf-8")
        self.assertIn("1. Cook", self.talk(self.web(), "2", "8")[0])

    def test_the_second_time_it_is_a_menu(self):
        (self.folder / "scanner-config.json").write_text(json.dumps(start.make_settings(NURSE)), encoding="utf-8")
        said, _ = self.talk(self.web(), "2", "4", "")
        self.assertIn("There is no list yet", said)
        self.assertIn("HOW YOUR JOB SEARCH IS DOING", said)


if __name__ == "__main__":
    unittest.main()
