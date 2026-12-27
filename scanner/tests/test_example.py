"""John Smith, the made-up example, run through the real scanner. If the example and the kit disagree, this fails.

After a change of the digest's look: python scanner/tests/test_example.py --write"""
import datetime as dt
import json
import re
import sys
import unittest
from pathlib import Path

from helpers import HERE, Case, make_job

from engine.settings import Settings, check
from engine.sources import BOARDS

JOHN = HERE.parent.parent / "examples" / "john-smith"
MORNING = dt.datetime(2027, 2, 7, 12, 15, tzinfo=dt.timezone.utc)
SCREENED = (JOHN / "sample-screen.md").read_text(encoding="utf-8").split("\n\n")[1]       # the posting John pasted
SKILLS = "Scheduling, insurance claims, Excel and supplies."


def morning():
    """What the sources returned that day."""
    def j(source, number, title, company, place, desc, day="2027-02-06", **more):
        return make_job(source, "" if source == "linkedin" else "x", number, title, company, place, day,
                        more.pop("link", f"https://www.linkedin.com/jobs/view/{number}/"), desc, **more)
    return [
        j("greenhouse", "4471", "Office Administrator", "Northwind Clinics", "Chicago, IL (Hybrid)", SCREENED, type="Full-time",
          link="https://northwind-clinics.example.com/jobs/4471"),
        j("linkedin", "0000000001", "Office Administrator", "Bramble Point Staffing", "Chicago, IL", SKILLS + " 12 month contract. 5 days a week in the office.",
          type="Contract", seniority="Associate"),
        j("linkedin", "0000000003", "Office Coordinator", "Orchardline Distribution", "Chicago, IL", SKILLS + " QuickBooks.", type="Full-time", seniority="Associate"),
        j("linkedin", "0000000004", "Administrative Assistant", "Brightwater Foods", "Evanston, IL", "Scheduling, Excel and front desk. $46,000 to $49,500 a year."),
        j("linkedin", "0000000005", "Senior Office Administrator", "Quillstone Retail", "Chicago, IL", SKILLS),
        j("linkedin", "0000000006", "Office Administrator", "Meridian Vale Financial", "Chicago, IL", SKILLS),      # John applied on Feb 3
        j("linkedin", "0000000007", "Dental Assistant", "Fernwood Dental", "Chicago, IL", "Help the dentist."),
        j("linkedin", "0000000008", "Office Administrator", "Saltmarsh Energy", "Boston, MA", SKILLS),
    ]


class Example(Case):
    def digest(self):
        config = json.loads((JOHN / "scanner-config.json").read_text(encoding="utf-8"))
        self.unread = make_job("linkedin", "", "0000000002", "Administrative Coordinator", "Lakeview Freight", "Chicago, IL", "2027-02-06",
                               "https://www.linkedin.com/jobs/view/0000000002/", "")
        from engine import scan
        source = type(scan.source_for("linkedin"))
        original, source.read = source.read, lambda self_, j, ctx: (ctx.report.could_not_read("LinkedIn", "LinkedIn refused it (HTTP 429)"), "failed")[1]
        self.addCleanup(setattr, source, "read", original)
        self.store.update_status(last_scan="2027-02-06 07:15", last_scan_utc=(MORNING - dt.timedelta(days=1)).isoformat())     # an ordinary day
        body, _, _ = self.scan([*morning(), self.unread], Settings(config), MORNING)
        return re.sub(r"Batch: \S+", "Batch: 20270207-121500", body)

    def test_the_sample_digest_is_what_the_scanner_writes(self):
        self.assertEqual(self.digest().strip(), (JOHN / "sample-digest.txt").read_text(encoding="utf-8").strip(),
                         "run: python scanner/tests/test_example.py --write, and read the result")

    def test_the_posting_with_the_apply_verdict_is_a_pick(self):
        body = self.digest()
        self.assertIn("1. Office Administrator - Northwind Clinics", body)
        self.assertIn("Pay: $56,000 to $64,000 a year", body)       # it says "4 office days a week", which is not weekly pay

    def test_settings_follow_his_own_files(self):
        config = json.loads((JOHN / "scanner-config.json").read_text(encoding="utf-8"))
        self.assertEqual(check(config, {n: b.fields for n, b in BOARDS.items()}), [])
        profile = (JOHN / "PROFILE.md").read_text(encoding="utf-8").lower()
        for skill in config["skills"]:
            names = skill if isinstance(skill, list) else [skill]
            self.assertTrue(any(n in profile for n in names), f"{names[0]} is not in PROFILE.md")
        applied = [r for r in (JOHN / "PIPELINE.md").read_text(encoding="utf-8").splitlines() if "| Applied with" in r]
        for row in applied:
            company, role = (c.strip() for c in row.split("|")[2:4])
            self.assertIn(f"{company} | {role.split(' / ')[0]}", config["exclude_postings"])
        address = re.search(r"linkedin\.com/in/[\w-]+", (JOHN / "resume.md").read_text(encoding="utf-8")).group()
        for name in ("PROFILE.md", "applications/northwind-clinics-4471.md"):
            self.assertIn(address, (JOHN / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    if "--write" in sys.argv:
        case = Example("digest")
        case.setUp()
        (JOHN / "sample-digest.txt").write_text(case.digest() + "\n", encoding="utf-8", newline="\n")
        case.doCleanups()
        print(Path(JOHN / "sample-digest.txt").read_text(encoding="utf-8"))
    else:
        unittest.main()
