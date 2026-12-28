import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import pipeline  # noqa: E402

ROWS = pipeline.read((ROOT / "examples" / "john-smith" / "PIPELINE.md").read_text(encoding="utf-8"))
HEAD = "| Date | Company | Role / req | Contact | Sent | Next step | Status |\n|---|---|---|---|---|---|---|\n"


def rows(*lines):
    return pipeline.read(HEAD + "\n".join(lines))


class Pipeline(unittest.TestCase):
    def test_what_is_due(self):
        due, coming, quiet = pipeline.look(ROWS, dt.date(2026, 12, 19))
        text = "\n".join(due)
        for name in ("Clearhaven", "PrairieBeacon", "CedarVale", "Bayfield", "Northwind", "Orchardline"):
            self.assertIn(name, text)
        self.assertNotIn("Alderbridge", text + str(coming) + str(quiet))      # rejected, so finished
        self.assertIn("Meridian Vale", coming[0])

    def test_an_interview_goes_before_an_old_application(self):
        text = pipeline.report(ROWS, dt.date(2026, 12, 12))
        self.assertTrue(text.startswith("FIRST\n- 2026-12-14 Bayfield"))
        self.assertLess(text.index("Bayfield"), text.index("Northwind"))
        self.assertEqual(text.count("Bayfield"), 1)

    def test_only_real_applications_count(self):
        sent, answers, by = pipeline.numbers(ROWS)
        self.assertEqual((sent, answers), (5, 1))       # outreach, rate-first, ready and pay check are not applications
        self.assertEqual(by, {"employer watchlist": (3, 1), "linkedin": (2, 0)})

    def test_a_form_that_froze_and_a_late_withdrawal(self):
        r = rows("| 2027-01-25 | Acme | Clerk | | Applied. | | SUBMITTED? |", "| 2027-01-20 | Bolt | Clerk | | Applied. | | WITHDRAWN after interview |")
        self.assertIn("find out whether it really went out", pipeline.look(r, dt.date(2027, 1, 26))[0][0])
        self.assertEqual(pipeline.numbers(r)[:2], (1, 1))
        for status, answered in (("REJECTED before interview", 0), ("REJECTED after interview, no offer", 1), ("REJECTED after phone screen, before the interview", 1)):
            self.assertEqual(pipeline.numbers(rows(f"| 2027-01-20 | Bolt | Clerk | | Applied. | | {status} |"))[:2], (1, answered), status)

    def test_working_days(self):
        self.assertEqual(pipeline.working_days(dt.date(2027, 2, 5), dt.date(2027, 2, 8)), 1)    # Friday to Monday

    def test_an_application_without_a_date_goes_quiet(self):
        r = rows("| 2027-01-25 | Acme | Clerk | | Applied. | | APPLIED |")
        self.assertEqual(pipeline.look(r, dt.date(2027, 2, 5))[2], [])
        self.assertIn("10 working days", pipeline.look(r, dt.date(2027, 2, 8))[2][0])

    def test_fifteen_applications_without_calls(self):
        r = rows(*[f"| 2027-01-{n + 1:02d} | Co {n} | Clerk | | Applied. Source: LinkedIn. | | APPLIED |" for n in range(15)])
        self.assertIn("STOP AND LOOK", pipeline.report(r, dt.date(2027, 2, 1)))
        self.assertIn("comes at 15", pipeline.report(r[:14], dt.date(2027, 2, 1)))

    def test_the_ways_a_day_is_written(self):
        for text in ("2026-12-27", "2026-12-27T17:00", "2026-12-27T17:00:00Z", "2026/12/27", "27 Dec 2026", "27th of December, 2026", "27-Dec-2026",
                     "Dec 27, 2026", "December 27th 2026", "Sunday, Dec. 27, 2026", "27/12/2026", "12/27/2026", "27.12.2026.",
                     "27. December 2026"):
            due = pipeline.look(rows(f"| 2026-12-01 | Acme | Clerk | | | Accept by {text} | OFFER |"), dt.date(2026, 12, 27))[0]
            self.assertEqual(len(due), 1, text)
            self.assertIn("(offer): today.", due[0], text)

    def test_a_day_that_cannot_be_read_is_asked_about(self):
        for text, asked in (("Reply by 05/06/2027", "05/06/2027"), ("Reply by 31/02/2027", "31/02/2027"), ("Reply by 27/12/26", "27/12/26"),
                            ("Reply by 27 Dec", "27 Dec"), ("Reply by Dec 27 at 17:00", "Dec 27"), ("Reply by 27/12", "27/12"),
                            ("Reply by Friday. Start date 2027-03-01", "Friday"), ("Antwort bis 27. Dezember 2026", "27. Dezember 2026"),
                            ("Reply by Friday the 8th. Start date 2027-03-01", "Friday"), ("Reply by today", "today"),
                            ("Reply by 5pm Friday. Start date 2027-03-01", "Friday"), ("Reply by COB on Friday", "Friday"),
                            ("Reply by Friday 29/1. Start date 2027-03-01", "Friday"), ("Reply by Friday, start date 2027-03-01", "Friday"),
                            ("Reply by Fri. Start date 2027-03-01", "Fri"), ("Reply by Thurs. Start date 2027-03-01", "Thurs"),
                            ("Reply by end of week. Start date 2027-03-01", "end of week"), ("Reply by next week. Start date 2027-03-01", "next week"),
                            ("Reply within 5 days. Start date 2027-03-01", "5 days"), ("Reply within 2 weeks. Start date 2027-03-01", "2 weeks"), ("Reply by the 30th. Start date 2027-03-01", "the 30th")):
            due = pipeline.look(rows(f"| 2026-12-01 | Acme | Clerk | | | {text} | OFFER |"), dt.date(2026, 12, 27))[0]
            self.assertEqual(len(due), 1, text)
            self.assertIn(f'which day is "{asked}"?', due[0], text)
        for text in ("Reply by 05/05/2027", "Reply by Friday, 8 January 2027", "Round 2 Jan 8, 2027 at 10:00", "Call 2027-01-08, round 2 may follow",
                     "Reply by Friday: 2027-01-08", "Reply by Friday - 2027-01-08", "Reply by Friday noon, 2027-01-08",
                     "Reply by Friday at 17:00 (2027-01-08)", "Reply by Friday 5pm ET, 8 January 2027", "Confirm before Monday's call on 2027-01-11",
                     "Prepare before the 2nd interview on 2027-01-11", "They want 5 years 2021-2026. Call 2027-01-08"):
            self.assertNotIn("which day", str(pipeline.look(rows(f"| 2026-12-01 | Acme | Clerk | | | {text} | OFFER |"), dt.date(2026, 12, 27))), text)

    def test_a_date_inside_a_link_is_not_a_day_to_act(self):
        r = rows("| 2026-12-01 | Acme | Clerk | | | See https://jobs.example.com/2026/05/06/clerk | OFFER |")
        due = pipeline.look(r, dt.date(2026, 12, 27))[0]
        self.assertEqual(len(due), 1)
        self.assertIn("no day to act", due[0])

    def test_a_question_does_not_hide_that_an_application_went_quiet(self):
        r = rows("| 2026-12-01 | Acme | Clerk | | | Ask about the Level 2 nurse 2027 intake | APPLIED |")
        due, _, quiet = pipeline.look(r, dt.date(2027, 1, 6))
        self.assertEqual(len(due), 1)
        self.assertIn("without news", quiet[0])
        for status in ("APPLIED", "READY"):     # one question, no second line about the same row
            due = pipeline.look(rows(f"| 2026-12-01 | Acme | Clerk | | | Reply by 05/06/2027 | {status} |"), dt.date(2027, 1, 6))[0]
            self.assertEqual(len(due), 1, status)

    def test_an_offer_test_or_interview_without_a_day_is_not_silent(self):
        for step, status in (("", "OFFER"), ("Wait for their call", "INTERVIEW"), ("Do the online assessment", "APPLIED"), ("They gave a deadline", "APPLIED"),
                             ("", "OFFER, counter declined"), ("", "OFFER, to be accepted"), ("", "INTERVIEW, invite accepted")):
            due = pipeline.look(rows(f"| 2026-12-20 | Acme | Clerk | | | {step} | {status} |"), dt.date(2026, 12, 27))[0]
            self.assertIn("no day to act", "\n".join(due), step or status)
        for step, status in (("", "OFFER, declined"), ("", "OFFER accepted"), ("", "REJECTED after interview"), ("Wait for an interview", "APPLIED")):
            self.assertEqual(pipeline.look(rows(f"| 2026-12-20 | Acme | Clerk | | | {step} | {status} |"), dt.date(2026, 12, 27))[0], [], status)

    def test_a_day_for_something_else_does_not_hide_an_urgent_step(self):
        for step, status, named in (("Interview tomorrow. Start on 2027-02-01.", "INTERVIEW", "Interview tomorrow"),
                                    ("Offer expires in 48 hours, start 2027-02-01", "OFFER", "Offer expires in 48 hours"),
                                    ("Interview tomorrow. Follow up 2027-01-04", "APPLIED", "Interview tomorrow"),
                                    ("Phone screen Friday and start on 2027-02-01", "CALL", "Phone screen Friday"),
                                    ("Do the online assessment; applied 2026-12-20", "APPLIED", "Do the online assessment"),
                                    ("Call tomorrow. Start on 2027-02-01", "CALL", "Call tomorrow")):
            due = pipeline.look(rows(f"| 2026-12-20 | Acme | Clerk | | | {step} | {status} |"), dt.date(2026, 12, 27))[0]
            self.assertTrue(f'no day to act for "{named}"' in "\n".join(due) or 'which day is "tomorrow"' in "\n".join(due), (step, due))
        for step in ("Interview tomorrow", "Interview at 10 a.m. tomorrow", "Interview tomorrow for a 2027-02-01 start."):
            due = pipeline.look(rows(f"| 2026-12-20 | Acme | Clerk | | | {step} | APPLIED |"), dt.date(2026, 12, 27))[0]
            self.assertIn('which day is "tomorrow"', "\n".join(due), step)
        for step, status in (("Interview on Tuesday, 2027-01-12", "INTERVIEW"), ("Recruiter interview 2027-01-12 at 12:00. Prepare two stories", "INTERVIEW"),
                             ("Reply by 5pm ET on 2027-01-12, start 2027-02-01", "OFFER"), ("Wait for an interview. Follow up 2027-01-12", "APPLIED"),
                             ("Call HR about the start on 2027-02-01", "OFFER accepted"),
                             ("Interview at 10 a.m. on 2027-01-12", "INTERVIEW"), ("Reply by 5 p.m. 2027-01-12", "OFFER"),
                             ("Interview 2027-01-12, 10:00, Teams call", "INTERVIEW"), ("Interview Tuesday, 10:00 on 2027-01-12", "INTERVIEW"),
                             ("Sign by 2027-01-12. Ask for the offer in writing.", "OFFER"), ("3 days in office. Check status 2027-01-04", "APPLIED")):
            self.assertEqual(pipeline.look(rows(f"| 2026-12-20 | Acme | Clerk | | | {step} | {status} |"), dt.date(2026, 12, 27))[0], [], step)
        for step in ("Follow up once after 10 days", "Nothing today", "Call centre job. Applied Monday."):    # everyday notes
            due, _, quiet = pipeline.look(rows(f"| 2026-12-01 | Acme | Clerk | | | {step} | APPLIED |"), dt.date(2026, 12, 27))
            self.assertEqual((due, len(quiet)), ([], 1), step)

    def test_several_days_in_one_row(self):
        r = rows("| 2026-12-01 | Acme | Clerk | | | Reply by 2026-12-20, then by 2026-12-26. Interview 2027-01-02 | INTERVIEW |")
        due, coming, _ = pipeline.look(r, dt.date(2026, 12, 27))
        self.assertEqual(len(due), 1)
        self.assertIn("was due 2026-12-26", due[0])
        self.assertTrue(coming[0].startswith("2027-01-02 Acme"))

    def test_an_earlier_day_that_is_only_a_note_is_not_overdue(self):
        for step in ("Offer received 2027-01-05, reply by 2027-01-12", "Applied 2027-01-04. Check status 2027-01-12",
                     "Phone screen done 2027-01-04; panel 2027-01-12", "Posted 2026-12-20, apply by 2027-01-12"):
            due, coming, _ = pipeline.look(rows(f"| 2026-12-01 | Acme | Clerk | | | {step} | OFFER |"), dt.date(2027, 1, 6))
            self.assertEqual(due, [], step)
            self.assertTrue(coming[0].startswith("2027-01-12 Acme"), step)
        for step in ("Reply by 20 December 2026", "Due: Sunday, Dec. 20, 2026", "Reply by 5pm ET on 2026-12-20", "Offer expires 2026-12-20",
                     "The deadline is 2026-12-20"):
            due = pipeline.look(rows(f"| 2026-12-01 | Acme | Clerk | | | {step}. Start 2027-03-01 | OFFER |"), dt.date(2027, 1, 6))[0]
            self.assertIn("was due 2026-12-20", "\n".join(due), step)

    def test_the_empty_template(self):
        text = (ROOT / "templates" / "profile" / "PIPELINE.md").read_text(encoding="utf-8")
        self.assertIn("YYYY-MM-DD", text)
        self.assertEqual(pipeline.read(text), [])
        self.assertEqual(pipeline.read(text.rstrip() + "\n| 2027-01-25 | Acme | Clerk | | | | APPLIED |\n")[0]["company"], "Acme")

    def test_empty(self):
        self.assertIn("no rows yet", pipeline.report(rows(), dt.date(2027, 2, 1)))


if __name__ == "__main__":
    unittest.main()
