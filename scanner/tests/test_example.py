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
MORNING = dt.datetime(2026, 12, 11, 12, 15, tzinfo=dt.timezone.utc)
SCREENED = (JOHN / "sample-screen.md").read_text(encoding="utf-8").split("\n\n")[1]       # the posting John pasted
SKILLS = "Scheduling, insurance claims, Excel and supplies."


def morning():
    """What the sources returned that day."""
    def j(source, number, title, company, place, desc, day="2026-12-10", **more):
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
        j("linkedin", "0000000006", "Office Administrator", "Meridian Vale Financial", "Chicago, IL", SKILLS),      # John applied on Dec 7
        j("linkedin", "0000000007", "Dental Assistant", "Fernwood Dental", "Chicago, IL", "Help the dentist."),
        j("linkedin", "0000000008", "Office Administrator", "Saltmarsh Energy", "Boston, MA", SKILLS),
    ]


class Example(Case):
    def digest(self):
        config = json.loads((JOHN / "scanner-config.json").read_text(encoding="utf-8"))
        self.store.update_status(last_scan="2026-12-10 07:15", last_scan_utc=(MORNING - dt.timedelta(days=1)).isoformat())     # an ordinary day
        body, _, _ = self.scan(morning(), Settings(config), MORNING)
        return re.sub(r"Batch: \S+", "Batch: 20261211-121500", body)

    def test_the_sample_digest_is_what_the_scanner_writes(self):
        self.assertEqual(self.digest().strip(), (JOHN / "sample-digest.txt").read_text(encoding="utf-8").strip(),
                         "run: python scanner/tests/test_example.py --write, and read the result")

    def test_the_posting_with_the_apply_verdict_is_a_pick(self):
        body = self.digest()
        self.assertIn("1. Office Administrator - Northwind Clinics", body)
        self.assertIn("Pay: $56,000 to $64,000 a year", body)       # it says "4 office days a week", which is not weekly pay

    def test_the_sample_list_does_not_open_with_a_problem(self):
        body = (JOHN / "sample-digest.txt").read_text(encoding="utf-8")
        self.assertTrue(body.startswith(f"Job scan {MORNING:%Y-%m-%d}"), body[:80])
        self.assertNotIn("COULD NOT CHECK", body)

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
            self.assertTrue(any(x.startswith(f"{company} | {role.split(' / ')[0]} | https://") for x in config["exclude_postings"]), company)
        address = re.search(r"linkedin\.com/in/[\w-]+", (JOHN / "resume.md").read_text(encoding="utf-8")).group()
        for name in ("PROFILE.md", "applications/northwind-clinics-4471.md"):
            self.assertIn(address, (JOHN / name).read_text(encoding="utf-8"))


class Folders(unittest.TestCase):
    """The made-up people's own files have to agree with each other."""

    def read(self, name):
        return (JOHN.parent / name).read_text(encoding="utf-8")

    def test_nothing_has_happened_after_the_day_of_the_example(self):
        day = f"{MORNING:%Y-%m-%d}"
        for file in JOHN.rglob("*"):
            if file.suffix in (".md", ".txt", ".json") and file.name != "PIPELINE.md":     # its next steps are still to come
                self.assertEqual([d for d in re.findall(r"\d{4}-\d\d-\d\d", file.read_text(encoding="utf-8")) if d > day], [], file.name)
        self.assertLessEqual(max(re.findall(r"^\| (\d{4}-\d\d-\d\d) \|", self.read("john-smith/PIPELINE.md"), re.M)), day)

    def test_no_figure_counts_a_year_that_is_not_over(self):
        for file in JOHN.rglob("*.md"):
            self.assertNotRegex(file.read_text(encoding="utf-8"), rf"\b([Ii]n|all of) {MORNING.year}\b", file.name)

    def test_his_years_fit_the_day(self):
        since = lambda year, month: "{} years {} months".format(*divmod((MORNING.year - year) * 12 + MORNING.month - month, 12))
        for name in ("TARGETS.md", "PERSONA.md", "sample-interview-prep.md"):
            text = self.read(f"john-smith/{name}")
            self.assertIn(since(2023, 3), text, name)      # as Office Administrator
            self.assertIn(since(2021, 6), text, name)      # with the front desk before that

    def test_the_invoice_line_says_what_was_counted(self):
        line = re.search(r'"(Check about 60 invoices[^"]*)"', self.read("john-smith/STORIES.md")).group(1)
        self.assertIn(" 31 wrong ", line)        # N31 counts invoices, and one invoice can hold two errors
        self.assertIn(f"\n- {line}\n", self.read("john-smith/resume.md"))

    def test_every_resume_line_is_the_approved_one(self):
        stories = self.read("john-smith/STORIES.md")
        for line in re.findall(r"^- (?!\*\*)(.+)$", self.read("john-smith/resume.md").replace("**", "").partition("## Experience")[2], re.M):
            self.assertIn(f'"{line}"', stories)
        updated = re.search(r"Last resume update: (\S+)\.", self.read("john-smith/RESUME-RULES.md"))[1]
        approved = re.search(r"^- resume: approved .+$", self.read("john-smith/PROGRESS.md"), re.M)[0]
        self.assertEqual(max(re.findall(r"\d{4}-\d\d-\d\d", approved)), updated)

    def test_john_is_they(self):
        self.assertIn("Pronouns: they/them", self.read("john-smith/PROFILE.md"))
        for file in JOHN.rglob("*.md"):
            self.assertNotRegex(file.read_text(encoding="utf-8"), r"\b([Hh]e|[Hh]is|[Hh]im|[Hh]imself)\b", file.name)

    def test_the_screen_lists_the_must_haves(self):
        for must in ("Scheduling", "Insurance claims", "Excel", "Supplies", "Written procedures"):
            self.assertIn(f"\n- {must}: met (", self.read("john-smith/sample-screen.md"))

    def test_a_pick_over_his_office_days_is_not_chased(self):
        over = [b.splitlines()[0].split(" - ")[1] for b in self.read("john-smith/sample-digest.txt").split("\n\n") if "office days a week. Your limit" in b]
        self.assertEqual(over, ["Bramble Point Staffing"])
        row = next(r for r in self.read("john-smith/PIPELINE.md").splitlines() if over[0] in r)
        self.assertTrue(row.endswith("| SKIP |"), row)

    def test_the_handoff_names_the_letter(self):
        job = "northwind-clinics-4471"
        handoff = self.read(f"john-smith/applications/{job}.md")
        self.assertIn("examples/john-smith/cover-letter.md", handoff)
        self.assertIn(f"/cover-letters/John_Smith_Cover_Letter_{job.replace('-', '_')}.pdf", handoff)      # as tools/build_resume.py names it

    def test_the_letter_gives_a_reason_that_fits_only_this_employer(self):
        self.assertIn("Northwind", self.read("john-smith/cover-letter.md"))
        for name in ("cover-letter.md", "PERSONA.md", "sample-interview-prep.md"):
            self.assertRegex(self.read(f"john-smith/{name}"), "scheduling and claims of (all )?18 clinics", name)

    def test_the_interview_sheet_says_what_his_files_say(self):
        sheet = self.read("john-smith/sample-interview-prep.md")
        pay = re.search(r"expectation \$([\d,]+)", self.read("john-smith/SCREEN.md"))[1]
        self.assertIn(f"I'm looking for {pay}, depending", sheet)
        for name in ("STORIES.md", "NUMBERS.md"):
            self.assertIn("the birth dates of all 1,900", self.read(f"john-smith/{name}"), name)      # not the whole files
        mistake = re.search(r"\*\*A mistake\?\*\* (.+)", sheet)[1]
        self.assertNotRegex(mistake, "claim|file|record|birth date|schedule|invoice")      # not about the main duty of the job
        self.assertIn(re.search(r"Now I send .+", mistake)[0], self.read("john-smith/STORIES.md"))
        self.assertLess(len(sheet.split()), 1600)

    def test_the_messages_belong_to_his_pipeline(self):
        text, rows = self.read("john-smith/messages.md"), self.read("john-smith/PIPELINE.md")
        jobs = re.findall(r"^## .+\n(.+?), (.+?), (\w+)\.", text, re.M)
        self.assertEqual(len(jobs), 5)
        for company, role, number in jobs:
            self.assertIn(f"| {company} | {role} / {number} |", rows)
        self.assertLess(len(re.search(r"^## 2\..*?^> (.+?)$", text, re.M | re.S)[1]), 200)      # LinkedIn's limit
        offer = text.partition("## 5. ")[2]
        named = re.search(r"expectation (\$[\d,]+)", self.read("john-smith/SCREEN.md"))[1]
        self.assertIn(f"Offered: {named} ", offer)      # John named it, so the answer leaves the pay alone (docs/10-offers.md)
        self.assertNotIn("$", offer.partition("\n> ")[2])
        today = re.search(r"^\| Base pay.*\| (\$[\d,]+) \|$", offer, re.M)
        self.assertTrue(today and f"base {today[1]} " in self.read("john-smith/PROFILE.md"))

    def test_certificates_are_newest_first(self):
        for resume in JOHN.parent.rglob("resume.md"):
            certificates = resume.read_text(encoding="utf-8").partition("## Certifications")[2]
            years = re.findall(r"^### .*\| (\d{4})$", certificates, re.M)
            self.assertEqual(years, sorted(years, reverse=True), resume.parent.name)

    def test_a_letter_does_not_repeat_its_resume(self):
        six = lambda text: {" ".join(w[i:i + 6]) for w in [re.findall(r"[\w']+", text.lower())] for i in range(len(w) - 5)}
        for letter in JOHN.parent.rglob("cover-letter.md"):
            body = letter.read_text(encoding="utf-8").split("\n\n", 1)[1]        # without the name and contact line
            lines = (letter.parent / "resume.md").read_text(encoding="utf-8").replace("**", "").splitlines()
            self.assertEqual(six(body) & set().union(*map(six, lines)), set(), letter.parent.name)


if __name__ == "__main__":
    if "--write" in sys.argv:
        case = Example("digest")
        case.setUp()
        (JOHN / "sample-digest.txt").write_bytes((case.digest() + "\n").encode("utf-8"))
        case.doCleanups()
        print(Path(JOHN / "sample-digest.txt").read_text(encoding="utf-8"))
    else:
        unittest.main()
