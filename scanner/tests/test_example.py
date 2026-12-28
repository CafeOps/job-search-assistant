"""John Smith, the made-up example, run through the real scanner. If the example and the kit disagree, this fails.

After a change of the digest's look: python scanner/tests/test_example.py --write"""
import datetime as dt
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import HERE, Case, make_job

from engine import network
from engine.settings import Settings, check
from engine.sources import BOARDS

JOHN = HERE.parent.parent / "examples" / "john-smith"
MORNING = dt.datetime(2026, 12, 11, 12, 15, tzinfo=dt.timezone.utc)
SCREENED = (JOHN / "sample-screen.md").read_text(encoding="utf-8").split("\n\n")[1]       # the posting John pasted
KNOWS = {"orchardline distribution": [("Marcus Bell", "Dispatch Supervisor")]}         # from John's Connections.csv


def morning():
    """What the sources returned that day."""
    def j(source, number, title, company, place, desc="", day="2026-12-10", **more):
        return make_job(source, "" if source == "linkedin" else "x", number, title, company, place, day,
                        more.pop("link", f"https://www.linkedin.com/jobs/view/{number}/"), desc, **more)
    real = [
        j("greenhouse", "4471", "Office Administrator", "Northwind Clinics", "Chicago, IL (Hybrid)", SCREENED, type="Full-time",
          link="https://northwind-clinics.example.com/jobs/4471"),
        j("linkedin", "0000000003", "Office Coordinator", "Orchardline Distribution", "Chicago, IL",
          "Keep the weekly schedule for dispatch and the front office, order supplies for two warehouses, and match invoices in QuickBooks and Excel.\n"
          "2+ years of office or coordination experience.\nHybrid, 3 days a week in the office. $54,000 to $62,000 a year.",
          type="Full-time", seniority="Associate", ago="17 hours ago", applicants="27 applicants"),
        j("linkedin", "0000000002", "Administrative Coordinator", "Kinzie Health System", "Chicago, IL",
          "Support two outpatient clinics: provider schedules, front desk coverage, supplies, and a first look at insurance claims before billing (CPT, ICD-10). Excel every day.\n"
          "At least 3 years of experience in a medical or dental office.\nAssociate degree preferred.\nHybrid, 3 days a week in the office. $57,000 to $66,500 a year.",
          type="Full-time", seniority="Associate", ago="21 hours ago", applicants="41 applicants"),
        j("linkedin", "0000000001", "Office Administrator", "Bramble Point Staffing", "Chicago, IL",
          "Our client in the Loop needs scheduling, supplies and Excel.\n1+ years of office experience.\n12 month contract, 5 days a week in the office. Send your resume today.",
          type="Contract", seniority="Associate", ago="14 hours ago", applicants="Over 200 applicants"),
        j("linkedin", "0000000004", "Administrative Assistant", "Brightwater Foods", "Evanston, IL", "Scheduling, Excel and front desk. $46,000 to $49,500 a year."),
        j("linkedin", "0000000006", "Office Administrator", "Meridian Vale Financial", "Chicago, IL", "Scheduling, Excel and supplies."),      # John applied on Dec 7
    ]
    # An ordinary morning is mostly this: settled by the title or the place, without opening the ad
    others = [(title, company, "Chicago, IL") for title in ("Senior Office Administrator", "Executive Assistant", "Office Manager", "Dental Assistant", "Medical Assistant")
              for company in ("Quillstone Retail", "Fernwood Dental", "Tallgrass Insurance", "Harrow Street Hotels", "Pell and Marsh Law")]
    others += [(title, "Saltmarsh Energy", place) for title in ("Office Administrator", "Office Coordinator") for place in ("Boston, MA", "Houston, TX", "Denver, CO")]
    return real + [j("linkedin", f"00000001{n:02d}", *ad) for n, ad in enumerate(others)]


class Example(Case):
    def digest(self):
        config = json.loads((JOHN / "scanner-config.json").read_text(encoding="utf-8"))
        self.store.update_status(last_scan="2026-12-10 07:15", last_scan_utc=(MORNING - dt.timedelta(days=1)).isoformat())     # an ordinary day
        with mock.patch.object(network, "note", lambda job, _, said=network.note: said(job, KNOWS)):
            body, _, _ = self.scan(morning(), Settings(config), MORNING)
        return re.sub(r"Batch: \S+", "Batch: 20261211-121500", body)

    def test_the_sample_digest_is_what_the_scanner_writes(self):
        self.assertEqual(self.digest().strip(), (JOHN / "sample-digest.txt").read_text(encoding="utf-8").strip(),
                         "run: python scanner/tests/test_example.py --write, and read the result")

    def test_the_posting_with_the_apply_verdict_is_a_pick(self):
        body = self.digest()
        self.assertIn("1. Office Administrator - Northwind Clinics", body)
        self.assertIn("Pay: $56,000 to $64,000 a year", body)       # it says "4 office days a week", which is not weekly pay

    def test_the_sample_shows_what_a_good_morning_looks_like(self):
        picks = re.split(r"^(?=\d\. )", self.digest().partition("JUST MISSED")[0], flags=re.M)[1:]
        strong = [p for p in picks if "\nFlag: " not in p]
        self.assertEqual((len(picks), len(strong)), (4, 3))
        self.assertTrue(all("\nAsks for: " in p and "\nPay: $" in p for p in strong))
        self.assertEqual([p.split(" - ")[1].split("\n")[0] for p in picks if "Good news: You know 1 person there" in p], ["Orchardline Distribution"])
        self.assertTrue(all("hours ago, " in p and "applicants)" in p for p in picks if "(source: linkedin)" in p))
        self.assertEqual([p.count("\nFlag: A staffing agency") for p in picks], [0, 0, 0, 1])

    def test_each_pick_of_the_morning_has_its_row(self):
        rows = (JOHN / "PIPELINE.md").read_text(encoding="utf-8")
        for title, company in re.findall(r"^\d\. (.+) - (.+)$", (JOHN / "sample-digest.txt").read_text(encoding="utf-8"), re.M):
            self.assertRegex(rows, rf"\| {MORNING:%Y-%m-%d} \| {company} \| {title}\b")
        for (company, known), in [KNOWS.items()]:
            self.assertRegex(rows.lower(), rf"{company} \|.*{known[0][0]}, {known[0][1]}".lower())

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

    def test_the_invoice_count_is_told_as_counted(self):
        row = re.search(r"^\| N31: .+$", self.read("john-smith/NUMBERS.md"), re.M)[0]
        self.assertIn("60 invoices a month, 31 wrong in 12 months", row)        # it counts invoices, and one invoice can hold two errors
        self.assertIn("In 12 months I caught 31 wrong ones", self.read("john-smith/sample-interview-prep.md"))

    def test_a_believable_share_of_the_lines_has_a_figure(self):
        lines = re.findall(r"^- (?!\*\*\w+:)(.+)$", self.read("john-smith/resume.md"), re.M)
        counted = [x for x in lines if re.search(r"\d", x.replace("ICD-10", ""))]
        self.assertTrue(0.6 <= len(counted) / len(lines) <= 0.7, f"{len(counted)} of {len(lines)}")
        self.assertEqual([x for x in lines if re.search(r"\b(?:I|my|me)\b", x)], [])

    def test_john_sounds_like_chicago(self):
        british = r"[Kk]ind regards|stand-ins?\b|paid days off|days suit|\b(?:till|rota|whilst|fortnight|CV)\b|[Cc]o-pay|[Ss]ick cover|\bOne of \d+ (?:in|people|staff)"
        for file in [*JOHN.rglob("*.md"), JOHN / "sample-digest.txt"]:
            self.assertNotRegex(file.read_text(encoding="utf-8"), british, file.name)

    def test_dental_billing_is_not_called_medical_billing(self):
        for name in ("sample-screen.md", "sample-interview-prep.md", "PERSONA.md", "PROFILE.md"):
            for code in ("CDT", "CPT", "ICD-10"):
                self.assertIn(code, self.read(f"john-smith/{name}"), name)
        self.assertIn("- **The gap: dental billing is not medical billing.**", self.read("john-smith/sample-screen.md"))
        self.assertIn('**"Our claims are medical. Have you done that?"** "Partly.', self.read("john-smith/sample-interview-prep.md"))
        for name in ("resume.md", "cover-letter.md"):
            self.assertNotIn("medical", self.read(f"john-smith/{name}").lower(), name)
        self.assertNotIn("billing company", self.read("john-smith/cover-letter.md"))        # shared credit is for an interview

    def test_the_market_map_counts_real_postings(self):
        part = self.read("john-smith/PERSONA.md").partition("## Market map")[2].partition("\n## ")[0]
        named = re.findall(r"([A-Z][\w ]+?) (?=\w*\d{3}\b)(\w+)[,.]", part.split("\n")[1])
        self.assertEqual(len(named), int(re.match(r" \(from (\d+) postings", part)[1]))
        rows = self.read("john-smith/PIPELINE.md")
        for company, number in named:
            self.assertRegex(rows, rf"\| {company} \| [^|]+ / {number} \|")
        self.assertTrue(all(1 <= int(n) <= len(named) for n in re.findall(r"^\| [^|]+ \| (\d+) \|", part, re.M)))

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
        self.assertLess(len(sheet.split()), 1650)

    def test_the_messages_belong_to_his_pipeline(self):
        text, rows = self.read("john-smith/messages.md"), self.read("john-smith/PIPELINE.md")
        jobs = re.findall(r"^## .+\n(.+?), (.+?), (\w+)\.", text, re.M)
        self.assertEqual(len(jobs), 5)
        for company, role, number in jobs:
            self.assertIn(f"| {company} | {role} / {number} |", rows)
        self.assertLess(len(re.search(r"^## 2\..*?^> (.+?)$", text, re.M | re.S)[1]), 200)      # LinkedIn's limit
        offer = text.partition("## 5. ")[2]
        dollars = lambda words, where=offer: int(re.search(words + r"\$([\d,]+)", where)[1].replace(",", ""))
        offered, target = dollars("Offered: "), dollars("expectation ", self.read("john-smith/SCREEN.md"))
        asked, top = dollars("raise the base to "), dollars(r"Posted: \$[\d,]+ to ")
        self.assertEqual(asked, 2 * target - offered)       # as far above the target as the offer is below it (docs/10-offers.md)
        self.assertTrue(offered < target < asked <= top)
        self.assertIn(f"would a ${target - offered:,} signing bonus be possible?", offer.partition("**If the base is fixed:**")[2])
        sent = "\n".join(re.findall(r"^> (.+)$", offer, re.M))
        for private in ("floor", "$46,000", "$52,000"):
            self.assertNotIn(private, sent)
        base, pension, costs, left = (dollars(rf"\| {row}[^|]*\| ") for row in ("Base pay", "The employer pays", "John pays", "What that leaves"))
        self.assertEqual((base, pension, left), (offered, offered * 3 // 100, base + pension - costs))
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
