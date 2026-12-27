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
        due, coming, quiet = pipeline.look(ROWS, dt.date(2027, 2, 15))
        text = "\n".join(due)
        for name in ("Clearhaven", "PrairieBeacon", "CedarVale", "Bayfield", "Northwind", "Orchardline"):
            self.assertIn(name, text)
        self.assertNotIn("Alderbridge", text + str(coming) + str(quiet))      # rejected, so finished
        self.assertIn("Meridian Vale", coming[0])

    def test_an_interview_goes_before_an_old_application(self):
        text = pipeline.report(ROWS, dt.date(2027, 2, 8))
        self.assertTrue(text.startswith("FIRST\n- 2027-02-10 Bayfield"))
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

    def test_empty(self):
        self.assertIn("no rows yet", pipeline.report(rows(), dt.date(2027, 2, 1)))


if __name__ == "__main__":
    unittest.main()
