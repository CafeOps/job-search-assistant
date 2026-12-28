import datetime as dt
import hashlib
import re
import sys
import tempfile
import tracemalloc
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_resume  # noqa: E402

JOHN = ROOT / "examples" / "john-smith"


def row(figure, confirmed="2027-01-17", status="measured", meaning="what it counts"):
    return f"| {figure} | {meaning} | {status} | notes | {confirmed} | 2027-01-20 |"


def check(line, *rows, head="| Figure | Meaning | Status | Source | Confirmed by user | Locked on |"):
    return build_resume.check_numbers([line], "\n".join([head, "|---|---|---|---|---|---|", *rows]))


class Confirmed(unittest.TestCase):
    def test_only_a_yes_confirms_a_figure(self):
        for said in ("no, checked 2026-12-15", "No", "not yet", "not yet (asked 2026-12-15)", "open", "open since 2026-12-15", "?", "", "yes?", "2026-12-15?",
                     "not confirmed", "unconfirmed", "asked 2026-12-15", "pending 2026-12-15", "2026-12-15: wrong", "2026-12-15, rejected", "not ok", "to be confirmed",
                     "yes, but not this one", "he doesn't know", "incorrect", "2026-12-15: to confirm", "2026-12-15, change to 25",
                     "2027-01-17: incorrect", "2027-01-17: false", "2027-01-17: disputed", "2027-01-17: declined", "2027-01-17: withdrawn",
                     "\u274c 2027-01-17", "\u2717 2027-01-17", "\u2718 2027-01-17", "haven\u2019t checked", "haven't checked", "n/a", "confirmed by nobody", "2026-02-30"):
            with self.subTest(said):
                self.assertIn("not confirmed", "; ".join(check("Raised sales by 30%.", row("30%", said))))
        for said in ("yes", "Yes", "**yes**", "ok", "OK, 2027-01-17", "okay", "confirmed", "Confirmed by John 2027-01-17", "2027-01-17", "2027-01-17 (by phone)",
                     "yes (2027-01-17)", "approved", "correct", "right", "Yes, confirmed by user", "yes, 2026-12-15 (in person)", "\u2713", "\u2705 2027-01-17"):
            with self.subTest(said):
                self.assertEqual(check("Raised sales by 30%.", row("30%", said)), [])

    def test_without_the_column_nothing_is_confirmed(self):
        old = "| Figure | Meaning | Status | Source | Locked on |"
        self.assertIn("not confirmed", check("Led 30 people.", "| 30 | people | measured | notes | 2027-01-20 |", head=old)[0])
        self.assertIn("Confirmed by user", check("Led 30 people.", "| 30 | people | measured | notes | 2027-01-20 |", head=old)[0])
        self.assertEqual(check("Led 30 people.", "| 30 | yes |", head="| Figure | Confirmed |"), [])


class Units(unittest.TestCase):
    def test_a_percentage_needs_a_percentage(self):
        for line in ("Raised sales by 30%.", "Raised sales by 30 percent.", "Raised sales by 30 per cent."):
            with self.subTest(line):
                self.assertIn("percentage", "; ".join(check(line, row("30 tickets a week"))))
                self.assertIn("not confirmed", "; ".join(check(line, row("30 tickets a week"), row("30%", "no"))))
                self.assertEqual(check(line, row("30%")), [])

    def test_money_needs_money(self):
        for line, figure in (("Saved $30 a week.", "$30"), ("Saved \u20ac30 a week.", "30 EUR"), ("Ran a budget of \u00a330k.", "\u00a330k a year"), ("Saved $30 a week.", "30 dollars")):
            with self.subTest(line):
                self.assertIn("money", "; ".join(check(line, row("30 items"))))
                self.assertIn("money", "; ".join(check(line, row("30 per day"))))
                self.assertEqual(check(line, row(figure)), [])

    def test_an_honest_line_passes_however_it_is_written(self):
        for line, *figures in (("Cut denials from 11 to 4%.", "11% to 4%"), ("Cut denials from 11% to 4%.", "11 to 4 percent"), ("Grew orders 30-40%.", "30 to 40%"),
                               ("Cut unpaid claims from $52,000 to 17,000.", "$52,000 to $17,000"), ("Saved \u20ac15 a day, up from 10.", "10 to 15 EUR"),
                               ("Gave $5,000 to 3 charities.", "$5,000", "3 charities"), ("Trained 12 to 100% pass rate.", "12 people", "100%"),
                               ("Saved 30 CHF a week.", "CHF 30"), ("Allocated 30 per centre across the region.", "30 kits"), ("Lifted 50 pounds all day.", "50 pounds"), ("Handled 1,100 calls a day.", "1,100 calls")):
            with self.subTest(line):
                self.assertEqual(check(line, *map(row, figures)), [])

    def test_found_money_was_never_saved(self):
        found = row("$50,000", status="identified (not realized)")
        for line in ("Delivered savings of about $50,000.", "Saved an estimated $50,000.", "Cut costs by up to $50,000."):
            with self.subTest(line):
                self.assertIn("identified or potential", "; ".join(check(line, found)))
        for line in ("Identified $50,000 in potential savings.", "Found about $50,000 in possible double charges.", "Proposed a change that could save $50,000.",
                     "Delivered an audit that identified $50,000 in savings.", "Recommended changes worth about $50,000."):
            with self.subTest(line):
                self.assertEqual(check(line, found), [])
        self.assertEqual(check("Saving about 4 hours a week.", row("4 hours", status="estimated")), [])
        self.assertIn("is an estimate", check("Saving 4 hours a week.", row("4 hours", status="estimated"))[0])


class TheExample(unittest.TestCase):
    def test_every_figure_of_the_example_still_passes(self):
        numbers = (JOHN / "NUMBERS.md").read_text(encoding="utf-8")
        for figures, cells in build_resume.locked_figures(numbers):
            if "interview only" not in " ".join(cells.values()).lower():
                line = "About " + cells["figure"].partition(": ")[2] + "."
                with self.subTest(line):
                    self.assertEqual(build_resume.check_numbers([line], numbers), [])
        doc = build_resume.parse((JOHN / "resume.md").read_text(encoding="utf-8"))
        lines = [f"{a} {b}" for s in doc["sections"] for _, a, b in s["items"] if s["title"] != "Education" and not s["title"].startswith("Cert")]
        self.assertEqual(build_resume.check_numbers(lines, numbers), [])
        letter = (JOHN / "cover-letter.md").read_text(encoding="utf-8").split("Dear", 1)[1]
        said = [x for part in letter.split("\n\n") for x in re.split(r'(?<=[.!?])\s+(?=[A-Z])', part.strip())]
        self.assertEqual(build_resume.check_numbers(said, numbers, doc, ("", "northwind")), [])


EMPTY = "| Figure | Meaning | Status | Source | Confirmed by user |\n|---|---|---|---|---|\n"
PAGE = "# Ana Lopez\nBristol | ana@example.com\n\n## Experience\n### Stylist | 2021 to Present\n- Cut hair\n## Education\n### Diploma | 2015 to 2018\n"


def refused(line, *rows, ad=None):
    return build_resume.check_numbers([line], EMPTY + "\n".join(rows), build_resume.parse(PAGE), ad)


class EveryPartOfThePage(unittest.TestCase):
    def numbers_row(self, parts, numbers=EMPTY, which="Numbers in NUMBERS.md"):
        head, summary, scope = (parts.get(x, "Stylist") for x in ("headline", "summary", "scope"))
        doc = build_resume.parse(f"# Ana Lopez\nBristol\nHeadline: {head}\n\n## Summary\n{summary}\n\n## Experience\n### Stylist | 2019 to Present\n**Salon** | Bristol\n{scope}\n- Cut hair\n")
        rows = build_resume.gate(doc, {**build_resume.read_profile(None), "numbers": numbers}, {"pages": 1, "wraps": []}, None, 0.9, 1)
        return next(((status, note) for name, status, note in rows if name == which), None)

    def test_headline_summary_and_scope_line_fail_too(self):
        self.assertEqual(self.numbers_row({})[0], "PASS")
        for part in ("headline", "summary", "scope"):
            with self.subTest(part):
                status, note = self.numbers_row({part: "Salon with 12 chairs"})
                self.assertEqual(status, "FAIL")
                self.assertIn("12 in 'Salon with 12", note)
                self.assertIn("Confirm it in NUMBERS.md", note)
                self.assertIn("take it out", note)
                self.assertEqual(self.numbers_row({part: "Salon with 12 chairs"}, EMPTY + row("12 chairs"))[0], "PASS")

    def test_a_number_that_was_confirmed_for_something_else_is_named_on_the_whole_page(self):
        hires = EMPTY + row("9 new hires", meaning="people trained at the front desk")
        for part in ("headline", "summary", "scope"):
            with self.subTest(part):
                self.assertIn("9 in 'Supported nine hospitals", self.numbers_row({part: "Supported nine hospitals"}, hires, "What numbers mean")[1])
                self.assertIsNone(self.numbers_row({part: "Trained nine new hires"}, hires, "What numbers mean"))
        both = "Supported nine hospitals before. Runs the front desk."          # the second sentence is about the right thing, the first is not
        self.assertIn("nine hospitals", self.numbers_row({"summary": both}, hires, "What numbers mean")[1])

    def test_a_folder_without_the_table_has_no_confirmed_number(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertIsNone(build_resume.read_profile(Path(t))["numbers"])          # no user's folder at all
            (Path(t) / "RESUME-RULES.md").write_text("# rules\n", encoding="utf-8")
            self.assertEqual(build_resume.read_profile(Path(t))["numbers"], "")
            (Path(t) / "NUMBERS.md").write_text("", encoding="utf-8")
            self.assertEqual(build_resume.read_profile(Path(t))["numbers"], "")
        self.assertEqual(self.numbers_row({"summary": "Salon with 12 chairs"}, "")[0], "FAIL")

    def test_small_numbers_as_words_count(self):
        for line, n in (("Trained six new stylists.", 6), ("Runs five dental clinics.", 5), ("Manage a team of six.", 6), ("A fourteen-person team.", 14), ("Covered two busy city stores.", 2),
                        ("Twenty-five staff report to me.", 25), ("Handled two hundred calls a day.", 200), ("Cut training to three weeks.", 3), ("Stayed for eleven months in twelve locations.", 12),
                        ("Support nine hospitals from one desk.", 9), ("Cleaned four hotels", 4)):
            with self.subTest(line):
                self.assertIn(f"{n} in ", "; ".join(refused(line)))
        for line in ("One of the first.", "The first clinic.", "Two of our team left.", "Worked one day.", "Saw both sides in two ways."):
            self.assertEqual(refused(line), [], line)
        self.assertEqual(refused("Trained six stylists.", row("6 stylists")), [])
        self.assertEqual(refused("Trained 6 stylists.", row("six stylists")), [])
        self.assertIn("not confirmed", "; ".join(refused("Trained six stylists.", row("6 stylists", "no"))))

    def test_words_are_compared_with_what_a_number_was_confirmed_for(self):
        odd = build_resume.number_meanings(["Trained six barbers."], EMPTY + row("6 vans", meaning="delivery vans"))
        self.assertIn("6 in 'Trained six barbers", odd[0])

    def test_an_honest_line_is_not_refused(self):
        for line in (
                "Stylist with 6 years in busy salons.", "Over five years of experience.", "18 months as a lead.", "5+ yrs on the floor.", "Stylist since 2019.", "Diploma, 2015.", "2022 audit passed.",
                "Joined on 12 March 2025.", "Renewed March 12, 2025.", "Audit of 2025-03-12.", "Windows 11 rollouts and support.", "Supported Windows 11 and Microsoft 365.", "NVQ level 3 in hairdressing.",
                "NVQ 3 holder.", "Class 2 driver.", "Band 5 nurse.", "Administered 401(k) plans.", "Call 312-555-0146 or +44 7700 900162.", "Phone 07700 900 162.", "(312) 555-0146",
                "Applying for req 4471.", "Your job (req 4471).", "Job number 20317, posting #4471.", "Open 24 hours a day, 7 days a week.", "Locked up by 9:30 and opened at 7am.", "Chicago, IL 60614.",
                "A 24-hour helpline.", "Used 3D printers and 5S.", "Taught Year 6 and Grade 5.", "A 2:1 degree.", "I can start in two weeks.", "I studied and can start in May.", "Two weeks' notice.", "I live 20 minutes away.",
                "Available 3 evenings a week.", "Finished a 120-hour HR certificate.", "A two-day first aid course.", "Tel 030 1234567.",
                "4 years of study behind me, plus work.", "8 years of study and work behind me."):
            with self.subTest(line):
                self.assertEqual(refused(line), [])

    def test_an_honest_person_is_not_refused(self):
        for line in (
                # a name, not a count
                "Band 5 Staff Nurse | Acute Medicine", "Band 6 Staff Nurse", "Electrician working to AS/NZS 3000.", "Tested and tagged to AS/NZS 3760", "Licensed 309A Electrician",
                "I hold a 309A licence", "Elementary Teacher | Grades 3-5", "Maths Teacher | Years 7 to 11", "18th Edition (BS 7671:2018) electrician.", "OSHA 30 certified electrician.",
                "Files W-2s, 1099-NEC and Form 941.", "Software: Sage 50, Office 365", "Finished a four-year electrical and mechanical apprenticeship.", "I can work 12-hour shifts.",
                # dates and phone numbers
                "I hold a ServSafe certificate valid to 2028.", "My DOT medical card runs through 2027.", "My CDL is good through 2028.", "My visa runs to 2030.", "Licence renewed to 2029.",
                "Served in the Army 2012-2016.", "Graduating 2028.", "Call me on (02) 9374 4000.", "Call (020) 7946 0958.",
                # when and where they can work
                "I am free to start in 2 weeks.", "I would be ready to start after 2 weeks.", "Happy to begin in 3 weeks.", "I am happy to work 4 nights a week.",
                "I am looking for 20 to 25 hours a week.", "I am seeking 38 hours a week.", "I can start within 2 weeks.", "I need at least 30 hours a week.", "I have 3 evenings a week free.",
                "I can work 3 evenings a week and 2 weekends a month.", "4 days a week in the office suits me.", "I am moving to Leeds in 3 weeks.", "My course ends in 2 months.",
                "I have a 4 week notice period.", "My notice period is 4 weeks.", "I live only 2 miles from the site.", "I am 10 minutes away.",
                # experience that the dates show
                "Chef with 6 years' experience.", "Chef, 6 years.", "6 years cutting hair.", "Six years of ICU nursing.", "6 years kitchen experience.", "6 years retail.", "A 6-year veteran of kitchens.",
                "I have been a chef for six years.", "In 6 years as a chef I never missed a shift.", "After 6 years in kitchens, I want days.", "My 6 years there taught me a lot.",
                "I am 2 years into a 4-year apprenticeship.", "Experience: 6 years"):
            with self.subTest(line):
                self.assertEqual(refused(line), [])

    def test_a_pay_word_does_not_cover_a_result(self):
        for line in ("I raised sales by 40%, far beyond what was expected.", "I saved $250,000 and exceeded every expectation.", "I grew our product range by 300%.",
                     "I raised $90,000 just by asking.", "My expected salary is met: I saved $250,000.", "My pass rate is 98%.", "I am seeking 20 new clients."):
            with self.subTest(line):
                self.assertTrue(refused(line, ad=("", "")))
        for line in ("My expected salary is $60,000.", "I am asking for $22 an hour.", "I am looking for $60,000 to $70,000 a year.", "My salary expectation is $60,000 to $70,000.",
                     "Salary expectation: $60,000", "My current rate is $22 an hour.", "I would be happy with $22 an hour.", "$60,000 is my salary expectation.",
                     "My expectations are $60,000.", "The range you list, $60,000 to $70,000, works for me.", "I am asking for a 10% raise."):
            with self.subTest(line):
                self.assertEqual(refused(line, ad=("", "")), [])
        self.assertEqual(refused("$22 an hour works for me.", ad=("Pay: $22 an hour.", "")), [])          # the ad's own amount
        self.assertTrue(refused("$30 an hour works for me.", ad=("Pay: $22 an hour.", "")))

    def test_availability_words_do_not_cover_a_result(self):
        for line in ("Raised system availability and cut outages to 3 minutes a month", "Cut notice letter turnaround to 2 days", "Cut emergency response to 4 minutes and availability rose.",
                     "I live by one rule, and answered every call within 2 minutes.", "I can clear 40 orders in 4 minutes.", "I move stock in 2 days."):
            for ad in (None, ("", "")):
                with self.subTest(line, ad=ad):
                    self.assertTrue(refused(line, ad=ad))

    def test_months_and_years_of_a_result_need_a_row(self):
        for line in ("Cleared an 18-month backlog", "Cleared an 18 month backlog", "Cleared 18 months of backlog", "Doubled the ward's audit score in 3 months",
                     "Trained new cooks to run a station in 2 months", "Electrician who finished a 4-year apprenticeship in 2 years.", "I turned a failing store around in 6 months.",
                     "Delivered with 3 months to spare."):
            with self.subTest(line):
                self.assertTrue(refused(line))

    def test_one_word_of_the_employer_is_not_the_employer(self):
        self.assertEqual(build_resume.employer_name("care-uk-4471"), "care uk")
        self.assertEqual(build_resume.employer_name("acme-JR-10022"), "acme JR")
        self.assertEqual(build_resume.employer_name("cover-letter"), "")
        care, motors = ("", "care uk"), ("", "general motors")
        self.assertTrue(refused("Led 40 carers and looked after 120 residents in dementia care.", ad=care))
        self.assertTrue(refused("Ran 12 sites as general manager.", ad=motors))
        self.assertTrue(refused("Led 40 carers for Care UK.", ad=care))
        self.assertEqual(refused("Care UK has 40 homes.", ad=care), [])
        self.assertEqual(refused("General Motors runs 12 sites.", ad=motors), [])
        self.assertEqual(refused("Founded in 1990, Northwind has 40 staff.", ad=("", "northwind")), [])

    def test_a_number_of_the_ad_counts_the_same_thing(self):
        ad = ("We work 40 hours a week. We supervise 30 trainees. We have 18 chairs.", "acme")
        for line in ("Previously supervised 40 people.", "Supervised 30 trainees.", "A team of 40 people.", "I ran 18 chairs."):
            with self.subTest(line):
                self.assertTrue(refused(line, ad=ad))
        for line in ("The 40 hour week in the ad works well.", "With 18 chairs to fill, speed matters.", "Training 30 trainees takes patience."):
            with self.subTest(line):
                self.assertEqual(refused(line, ad=ad), [])

    def test_a_name_after_a_bar_or_a_colon_is_no_name_when_it_is_a_verb(self):
        for line in ("Head Chef | Ran 300 covers a night", "Leadership: Led 25 carers", "Night lead: Supervised 30 forklifts", "Barista | Serves 200 guests", "Trained in March 25 new starters"):
            with self.subTest(line):
                self.assertTrue(refused(line))

    def test_large_numbers_as_words_and_numbers_glued_to_a_unit_count(self):
        for line, n in (("Managed one hundred staff.", 100), ("Saved forty thousand dollars a year.", 40000), ("Served three hundred covers a night", 300),
                        ("Looked after a hundred patients a day", 100), ("Cooked two hundred and fifty meals a day", 250), ("Clerk with 15yrs in accounts.", 15),
                        ("Saved 300hrs a month", 300), ("Brought in $2bn of work", 2), ("Answered the phones, 2000 calls a month", 2000),
                        ("Grew the mailing list by 2000 names", 2000), ("Fitted on every job 450 sockets", 450),
                        ("Answered three hundred emails a day", 300), ("Packed two thousand jars", 2000)):
            with self.subTest(line):
                self.assertIn(f"{n} in ", "; ".join(refused(line)))
        self.assertIn("250 in ", "; ".join(refused("Saw two hundred and fifty patients a day", row("50 patients"))))
        self.assertEqual(refused("Saw two hundred and fifty patients a day", row("250 patients")), [])

    def test_a_claim_that_looks_like_an_honest_line_is_still_refused(self):
        for line in ("Stylist with 9 years in salons.", "Stylist with 10 years of hair.", "Cut waits from 3 years to 1.", "Store manager. Led 6 stores.", "Manager Who Ran 6 Stores.", "Stylist With 12 Years.", "At 6 clinics.",
                     "Served 2019 customers.", "Sold 2,023 of them.", "Saved 3 months of work.", "Finished 2 months early.", "Made stock available in 2 days.", "I worked there for two weeks.", "New starters can start work after 2 weeks.", "Did the job 365 times.", "Ran a \u00a3160,000 store."):
            with self.subTest(line):
                self.assertTrue(refused(line))

    def test_a_year_that_stands_alone_is_a_date(self):
        for line in ("Ran the desk between 2022 and 2023.", "Alone on nights from 2017, with the chief engineer on call.", "Alone on nights from 2017 with the chief engineer on call.",
                     "From 2019 onwards team lead.", "Head of the night desk 2019.", "Nights 2017 covering weekends.", "A family firm, 1950 was its first year, and 1962 saw a move."):
            with self.subTest(line):
                self.assertEqual(check(line), [])
        later = dt.date.today().year + 2
        for line in ("Packed 2017 orders.", "Sold 2000 used bikes.", "Cared for 2000 children.", "Fixed 2019 PCs.", "Answered 2000 a day.", "Handled 2000+ calls.", "Moved 2000 kg.",
                     "Served between 2000 and 2,500 guests.", "Led a team of two thousand.", "Raised $2000.", "Raised 2000 EUR.", "Raised 2000 CHF.", "Grew sales 2019%.",
                     "Sold 2000 of them.", "Made 1949 in all.", f"Made {later} in all."):
            with self.subTest(line):
                self.assertTrue(check(line))

    def test_a_clock_time_is_no_figure(self):
        lines = ["Locked up by 9:30.", "Opened the Annex at 9.30 am.", "Worked from 6 a.m. to 2 p.m. on the desk.", "Shut the Depot 22:00 each night.", "Open 6 A.M. to 10 p.m. daily.",
                 "Took the desk from 6 to 9 p.m. on weekdays."]
        doc = build_resume.parse("# Ana Lopez\nBristol\n\n## Experience\n### Porter | 2019 to Present\n" + "".join(f"- {x}\n" for x in lines))
        numbers = EMPTY + "\n".join(row(f"{n} vans", meaning="delivery vans") for n in (2, 6, 9, 10, 22, 30))          # none of them is a time
        for table in (EMPTY, numbers):
            rows = build_resume.gate(doc, {**build_resume.read_profile(None), "numbers": table}, {"pages": 1, "wraps": []}, None, 0.9, 1)
            self.assertEqual([(name, status) for name, status, _ in rows if "umber" in name], [("Numbers in NUMBERS.md", "PASS")])
        self.assertIn("30 in ", "; ".join(refused("Answered 30 calls by 9:30 a.m.")))
        self.assertIn("40 in ", "; ".join(refused("Took 40 calls before 6 p.m.")))
        self.assertIn("30 in ", "; ".join(refused("Grew the rota from 30 to 6 p.m.")))

    def test_two_summers_are_not_two_years_of_work(self):
        for when in ("May to Sep 2025, May to Sep 2026", "Summers 2025 and 2026"):
            doc = build_resume.parse(f"# Ana Lopez\nBristol\n\n## Experience\n### Lifeguard | {when}\n- Watched the pool\n")
            with self.subTest(when):
                self.assertTrue(build_resume.check_numbers(["Lifeguard with 2 years' experience."], EMPTY, doc))
                self.assertTrue(build_resume.check_numbers(["Lifeguard with 1 year of experience."], EMPTY, doc))
                self.assertEqual(build_resume.check_numbers(["Lifeguard with 6 months' experience."], EMPTY, doc), [])
        winter = build_resume.parse("# Ana Lopez\nBristol\n\n## Experience\n### Picker | Nov to Feb 2026\n- Picked\n")
        self.assertEqual(build_resume.dated(winter)[:2], (4, 4))

    def test_a_letter_file_with_underscores_is_like_one_with_hyphens(self):
        try:
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("python-docx not installed")
        with tempfile.TemporaryDirectory() as t:
            text = Path(t) / "cover-letters" / "northwind_clinics_4471.md"
            posting, resume = Path(t) / "applications" / "northwind-clinics-4471-posting.md", Path(t) / "resume" / "resume.md"          # docs/07 writes hyphens
            for file in (text, posting, resume):
                file.parent.mkdir()
            resume.write_text(PAGE, encoding="utf-8")
            posting.write_text("We have 18 chairs.", encoding="utf-8")
            text.write_text("Dear Hiring Manager,\n\nWith 18 chairs, a plan matters. Northwind Clinics has 12 rooms.\n\nKind regards,\n\nAna Lopez\n", encoding="utf-8")
            with mock.patch.object(build_resume, "make_pdf", lambda docx, out: {"ok": True, "pages": 1}), mock.patch.object(build_resume, "render_pages", lambda *a: []), \
                    mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": t}), mock.patch("builtins.print") as said:
                try:
                    build_resume.letter(text)
                except SystemExit:
                    self.fail("\n".join(str(c.args[0]) for c in said.call_args_list if c.args))

    def test_a_letter_may_say_what_the_ad_says(self):
        ad = ("", "northwind")
        for line in ("I know your 18 clinics well.", "Your 18 clinics need that.", "Northwind brought 18 clinics into one office.", "You run 18 clinics.", "The 18 clinics you run need that.",
                     "The ad asks for 9 years.", "Your team of 12 would get my help.", "My expected salary is $60,000."):
            with self.subTest(line):
                self.assertEqual(refused(line, ad=ad), [])
        for line in ("I cut costs for your shop by 30%.", "I would cut your costs by 30%.", "I bring 9 years.", "I ran 18 clinics for Northwind.", "I saved Northwind $500.",
                     "I can save your team 10 hours a week.", "You need me: I raised sales 30%.", "I ran their 14 stores."):
            with self.subTest(line):
                self.assertTrue(refused(line, ad=ad))
        check = lambda lines, posting="": build_resume.check_numbers(lines, EMPTY, None, (posting, "acme"))
        self.assertEqual(check(["Your shop has 18 chairs.", "With 18 chairs, that takes a plan."]), [])          # said once as theirs
        self.assertEqual(check(["With eighteen chairs, that takes a plan."], "We have 18 chairs."), [])          # the saved ad has it
        self.assertTrue(check(["I ran 18 chairs."], "We have 18 chairs."))
        self.assertTrue(build_resume.check_numbers(["A salon with 18 chairs."], EMPTY, None, ("", "")))          # no employer in the file's name

    def test_the_letter_is_refused_and_says_what_to_do(self):
        try:
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("python-docx not installed")
        with tempfile.TemporaryDirectory() as t:
            text = Path(t) / "cover-letters" / "acme-4471.md"          # no VOICE.md and no NUMBERS.md: nothing is confirmed
            posting, resume = Path(t) / "applications" / "acme-4471-posting.md", Path(t) / "resume" / "resume.md"
            for file in (text, posting, resume):
                file.parent.mkdir()
            resume.write_text(PAGE, encoding="utf-8")
            posting.write_text("Acme has 18 chairs.", encoding="utf-8")

            def build(body):
                text.write_text(f"# Ana Lopez\nBristol\n\nDear Hiring Manager,\n\n{body}\n\nKind regards,\n\nAna Lopez\n312-555-0146\n", encoding="utf-8")
                with mock.patch.object(build_resume, "make_pdf", lambda docx, out: {"ok": True, "pages": 1}), mock.patch.object(build_resume, "render_pages", lambda *a: []), \
                        mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": t}), mock.patch("builtins.print") as said:
                    try:
                        build_resume.letter(text)
                        code = 0
                    except SystemExit as e:
                        code = e.code
                return code, "\n".join(str(c.args[0]) for c in said.call_args_list if c.args)
            code, said = build("I want the job (req. 4471). Acme 4471 is the one. With 18 chairs, a plan matters. I have 5 years at the chair and can start in two weeks.")
            self.assertEqual(code, 0, said)
            code, said = build("I looked after six clients an hour.")
            self.assertEqual(code, 1)
            self.assertIn("6 in 'I looked after six", said)
            self.assertIn("Confirm it in NUMBERS.md", said)
            self.assertIn("NOT DONE", said)


def word_file(path, body, **parts):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")
        for name, text in parts.items():
            z.writestr(name.replace("__", "/") + ("" if name.endswith("bin") else ".xml"), text.replace("<w:comments>", f"<w:comments {w}>"))


def run(text):
    return f"<w:r><w:t>{text}</w:t></w:r>"


class WordFile(unittest.TestCase):
    def looked(self, path, code):
        with mock.patch.object(sys, "argv", ["x", "--check-docx", str(path)]), mock.patch("builtins.print") as said:
            try:
                build_resume.main()
                got = 0
            except SystemExit as e:
                got = e.code
        text = "\n".join(str(c.args[0]) for c in said.call_args_list if c.args)
        self.assertEqual(got, code, text)
        return text

    def test_what_an_employer_could_find_is_named(self):
        body = ("<w:p>" + run("Ana Lopez")
                + '<w:del w:author="Boss"><w:r><w:delText>12 Home Road, wants 40,000</w:delText></w:r></w:del>'
                + f'<w:ins w:author="Boss">{run("Seeking work")}</w:ins>'
                + "<w:r><w:rPr><w:vanish/></w:rPr><w:t>let go in May</w:t></w:r>"
                + '<w:r><w:rPr><w:vanish w:val="0"/></w:rPr><w:t>shown</w:t></w:r></w:p>')
        core = ('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                "<dc:creator>Ana Lopez</dc:creator><cp:lastModifiedBy>Pat Boss</cp:lastModifiedBy></cp:coreProperties>")
        app = '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Company>Old Employer Ltd</Company></Properties>'
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            word_file(file, body, word__comments="<w:comments><w:comment><w:p>" + run("Why was she dismissed?") + "</w:p></w:comment></w:comments>",
                      word__embeddings__oleObject1__bin="x", docProps__core=core, docProps__app=app,
                      docProps__custom='<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"><property name="Label"/></Properties>')
            before = hashlib.sha256(file.read_bytes()).hexdigest()
            said = self.looked(file, 1)
            self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), before)
            self.assertEqual([f.name for f in Path(t).iterdir()], ["Ana_Resume.docx"])
        for words in ("1 comment", "Why was she dismissed?", "tracked change", "12 Home Road", "hidden text", "let go in May", "1 file packed inside", "Pat Boss", "Old Employer Ltd", "1 more that a program added"):
            self.assertIn(words, said)
        self.assertNotIn("shown", said)

    def test_text_hidden_by_the_documents_defaults_is_named(self):
        styles = ('<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:vanish/></w:rPr></w:rPrDefault>'
                  "</w:docDefaults></w:styles>")
        shown = '<w:r><w:rPr><w:vanish w:val="0"/></w:rPr><w:t>seen</w:t></w:r>'
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            word_file(file, "<w:p>" + shown + "</w:p><w:p>" + run("private note") + "</w:p>", word__styles=styles)
            said = self.looked(file, 1)
        self.assertIn("private note", said)
        self.assertNotIn("seen", said)

    def test_text_hidden_by_a_style_is_named(self):
        style = lambda name, rpr="", more="": f'<w:style w:type="character" w:styleId="{name}">{more}<w:rPr>{rpr}</w:rPr></w:style>'
        styles = ('<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' + style("Secret", "<w:vanish/>")
                  + style("Child", more='<w:basedOn w:val="Secret"/>') + style("Back", '<w:vanish w:val="0"/>', '<w:basedOn w:val="Secret"/>')
                  + style("Note", "<w:vanish/>") + style("Box", "<w:vanish/>") + style("Unused", "<w:vanish/>") + style("Plain") + "</w:styles>")
        styled = lambda name, text, more="": f'<w:r><w:rPr><w:rStyle w:val="{name}"/>{more}</w:rPr><w:t>{text}</w:t></w:r>'
        body = ("<w:p>" + styled("Secret", "wants 40,000") + styled("Plain", "seen one") + styled("Back", "seen two")
                + styled("Secret", "seen three", '<w:vanish w:val="0"/>') + "</w:p><w:p>" + styled("Child", "left in May") + "</w:p>"
                + '<w:p><w:pPr><w:pStyle w:val="Note"/></w:pPr>' + run("call my old boss") + "</w:p>"
                + '<w:tbl><w:tblPr><w:tblStyle w:val="Box"/></w:tblPr><w:tr><w:tc><w:p>' + run("home address") + "</w:p></w:tc></w:tr></w:tbl>")
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            word_file(file, body, word__styles=styles)
            found = "; ".join(build_resume.word_leftovers(file)[0])
            self.assertEqual(found, "hidden text, 'wants 40,000', 'left in May', 'call my old boss'")
            word_file(file, '<w:tbl><w:tblPr><w:tblStyle w:val="Box"/></w:tblPr><w:tr><w:tc><w:p>' + run("home address") + "</w:p></w:tc></w:tr></w:tbl>", word__styles=styles)
            self.assertIn("home address", self.looked(file, 1))
            word_file(file, "<w:p>" + run("Ana Lopez") + "</w:p>", word__styles=styles)
            self.looked(file, 0)

    def test_a_small_file_that_unpacks_to_a_huge_one_is_not_opened_up(self):
        w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        part = lambda tag, megabytes: f"<w:{tag} {w}>" + " " * (megabytes * 1024 * 1024) + f"</w:{tag}>"
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"

            def packed(**parts):
                with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr("word/document.xml", parts.pop("document", part("document", 0)))
                    for name, text in parts.items():
                        z.writestr(f"word/{name}.xml", text)
            packed(document=part("document", 11))
            self.assertLess(file.stat().st_size, 100_000)
            self.assertIn("more than 10 MB", self.looked(file, 1))
            packed(styles=part("styles", 11))
            self.assertIn("more than 10 MB", self.looked(file, 1))
            packed(**{f"header{n}": part("hdr", 9) for n in range(4)})          # each one is small enough, all of them are not
            self.assertIn("more than 10 MB", self.looked(file, 1))
            packed(document=part("document", 9))          # a very big file of an honest kind is still read
            self.looked(file, 0)
            with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z, z.open("word/document.xml", "w") as f:
                for _ in range(100):
                    f.write(b" " * (1024 * 1024))
            tracemalloc.start()
            try:
                self.looked(file, 1)
                self.assertLess(tracemalloc.get_traced_memory()[1], 60 * 1024 * 1024)          # not all 100 MB were unpacked
            finally:
                tracemalloc.stop()

    def test_a_part_that_is_packed_in_another_way_is_not_unpacked(self):
        """Python before 3.13 unpacks all of a bzip2 or LZMA part at once, however little is asked for. Word writes neither."""
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            for method in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
                with self.subTest(method):
                    with zipfile.ZipFile(file, "w", method) as z:
                        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
                    self.assertIn("could not be looked into", self.looked(file, 1))
            with zipfile.ZipFile(file, "w", zipfile.ZIP_STORED) as z:
                z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
            self.looked(file, 0)

    def test_a_clean_file_and_a_file_that_is_no_word_file(self):
        for file in (JOHN / "John_Smith_Resume.docx", ROOT / "templates" / "resume" / "Resume-Template.docx"):
            self.assertIn("No comments, tracked changes, hidden text or files inside", self.looked(file, 0))
        with tempfile.TemporaryDirectory() as t:
            other = Path(t) / "old.doc"
            other.write_bytes(b"\xd0\xcf\x11\xe0 an old Word file")
            self.assertIn("could not be looked into", self.looked(other, 1))
            self.assertIn("--check-docx needs", self.looked(Path(t) / "gone.docx", 1))


if __name__ == "__main__":
    unittest.main()
