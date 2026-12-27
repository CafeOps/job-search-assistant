import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_resume  # noqa: E402

SAMPLE = ROOT / "examples" / "john-smith" / "resume.md"


class BuildResume(unittest.TestCase):
    def test_parse_sample(self):
        d = build_resume.parse(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(d["name"], "John Smith")
        self.assertIn("@", d["contact"])
        titles = [s["title"] for s in d["sections"]]
        self.assertEqual(titles[:3], ["Summary", "Skills", "Experience"])
        kinds = [k for k, _, _ in d["sections"][2]["items"]]
        self.assertEqual(kinds.count("role"), 2)
        self.assertEqual(kinds.count("bullet"), 10)

    def test_build_docx_named_and_archived(self):
        try:
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("python-docx not installed")
        with tempfile.TemporaryDirectory() as t:
            live = Path(t) / "resume" / "live"
            live.mkdir(parents=True)
            (live / "Old_Resume.docx").write_bytes(b"old")
            moved = build_resume.archive_live(live)
            self.assertTrue((moved / "Old_Resume.docx").exists())
            self.assertTrue((live.parent / "history" / "README.md").exists())
            out = live / "John_Smith_Resume.docx"
            build_resume.build_docx(build_resume.parse(SAMPLE.read_text(encoding="utf-8")), out)
            self.assertTrue(out.exists() and out.stat().st_size > 5000)

    def test_a_failed_build_leaves_the_approved_resume_alone(self):
        with tempfile.TemporaryDirectory() as t:
            live = Path(t) / "resume" / "live"
            live.mkdir(parents=True)
            for name in ("Sam_Resume.docx", "Sam_Resume.pdf", "Sam_Resume_Sales.docx"):
                (live / name).write_bytes(b"approved")
            broken = mock.patch.object(build_resume, "build_docx", side_effect=RuntimeError("Word crashed"))
            with broken, mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": t}), mock.patch.object(sys, "argv", ["x", str(SAMPLE)]):
                with self.assertRaises(RuntimeError):
                    build_resume.main()
            self.assertEqual(len(list(live.iterdir())), 3)
            new = Path(t) / "Sam_Resume.docx"
            new.write_bytes(b"new")
            moved = build_resume.publish([new], live, "Sam_Resume")
            self.assertEqual(sorted(p.name for p in moved.iterdir()), ["Sam_Resume.docx", "Sam_Resume.pdf"])
            self.assertEqual((live / "Sam_Resume_Sales.docx").read_bytes(), b"approved")      # another version stays

    def test_numbers_have_to_be_the_locked_ones(self):
        numbers = (ROOT / "examples" / "john-smith" / "NUMBERS.md").read_text(encoding="utf-8")
        good = ["Saved 6.5 planning hours per week on the schedule of 14 staff.", "Reminders, with an estimated 31% drop in missed appointments.",
                "Cut manual steps from 12 to 3."]
        self.assertEqual(build_resume.check_numbers(good, numbers), [])
        for line, words in (("Planned shifts for 2027 staff.", "2027 in"), ("Saved $8,400 on supplies.", "interviews only"),
                            ("Reminders, with a 31% drop in missed appointments.", "is an estimate"), ("Led 20 teams.", "20 in")):
            with self.subTest(line):
                self.assertIn(words, "; ".join(build_resume.check_numbers([line], numbers)))
        unconfirmed = numbers.replace("| 2027-01-17 | 2027-01-20 |", "| no | |", 1)
        self.assertIn("not confirmed", build_resume.check_numbers(good[:1], unconfirmed)[0])
        self.assertIn("not confirmed", build_resume.check_numbers(good[:1], unconfirmed.replace("| no | |", "| pending | |"))[0])

    def test_text_that_got_lost_in_the_pdf_is_noticed(self):
        doc = build_resume.parse(SAMPLE.read_text(encoding="utf-8"))
        everything = " ".join([doc["contact"], doc["headline"], *(f"{a} {b}" for s in doc["sections"] for _, a, b in s["items"])])
        self.assertEqual(build_resume.missing_text(doc, everything), [])
        self.assertEqual(len(build_resume.missing_text(doc, everything.replace("Trained 9 new staff on booking", ""))), 1)
        phone = doc["contact"].split("|")[1].strip()
        self.assertEqual(build_resume.missing_text(doc, everything.replace(phone, "")), [phone])

    def test_the_live_resume_changes_only_when_the_user_approves(self):
        def pretend_pdf(docx_path, pdf_path):
            pdf_path.write_bytes(b"new")
            return dict(ok=True, pages=pages, how="test", wraps=[])
        for pages in (2, 1):
            with self.subTest(pages=pages), tempfile.TemporaryDirectory() as t:
                live = Path(t) / "resume" / "live"
                live.mkdir(parents=True)
                (live / "John_Smith_Resume.pdf").write_bytes(b"approved")
                fakes = dict(build_docx=lambda doc, path, *a: Path(path).write_bytes(b"new"), make_pdf=pretend_pdf, pdf_text=lambda p: (None, None),
                             render_pages=lambda *a, **k: [])
                with mock.patch.multiple(build_resume, **fakes), mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": t}), \
                        mock.patch.object(sys, "argv", ["x", str(SAMPLE)]), self.assertRaises(SystemExit) as done:
                    build_resume.main()
                self.assertEqual(done.exception.code, int(pages == 2))
                self.assertEqual((live / "John_Smith_Resume.pdf").read_bytes(), b"approved")
                with mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": t}), mock.patch.object(sys, "argv", ["x", str(SAMPLE), "--publish"]):
                    if pages == 2:
                        with self.assertRaises(SystemExit):         # it failed the checks
                            build_resume.main()
                    else:
                        build_resume.main()
                self.assertEqual((live / "John_Smith_Resume.pdf").read_bytes(), b"approved" if pages == 2 else b"new")

    def test_a_word_file_nobody_has_seen_as_a_page_is_not_published(self):
        with tempfile.TemporaryDirectory() as t:
            live, draft = Path(t) / "resume" / "live", Path(t) / "resume" / "draft"
            live.mkdir(parents=True)
            draft.mkdir()
            (live / "John_Smith_Resume.pdf").write_bytes(b"approved")
            (draft / "John_Smith_Resume.docx").write_bytes(b"unchecked")
            with mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": t}), mock.patch.object(sys, "argv", ["x", str(SAMPLE), "--publish"]), self.assertRaises(SystemExit):
                build_resume.main()
            self.assertEqual([f.name for f in live.iterdir()], ["John_Smith_Resume.pdf"])

    def test_an_honest_short_resume_with_years_only_passes(self):
        doc = build_resume.parse("# Ana Lopez\nBristol | ana@example.com\n\n## Experience\n### Stylist | 2013 to Present\n- Cut and colour\n### Junior | 2010 to 2013\n- Washed hair\n")
        prof = build_resume.read_profile(None)
        text = "Ana Lopez Bristol ana@example.com Ten years of experience. EXPERIENCE Stylist 2013 to Present Cut and colour Junior 2010 to 2013 Washed hair"
        rows = {name: status for name, status, _ in build_resume.gate(doc, prof, {"pages": 1, "wraps": []}, text, 0.58, 1)}
        self.assertEqual((rows["Page fill"], rows["One date format"], rows["ATS text order"]), ("LOOK", "PASS", "PASS"))

    def test_numbers_that_are_part_of_a_name(self):
        numbers = (ROOT / "examples" / "john-smith" / "NUMBERS.md").read_text(encoding="utf-8")
        for line in ("Supported Microsoft 365, Windows 11 and AWS S3.", "Kept the kitchen to ISO 22000 standards.", "Gave Tier 2 support 24/7.", "Drove Class 1 vehicles."):
            self.assertEqual(build_resume.check_numbers([line], numbers), [], line)
        for line in ("Administered 401(k) plans.", "Checked 1099 forms.", "Passed the 2025 safety audit."):
            self.assertEqual(build_resume.check_numbers([line], numbers), [], line)
        for line in ("Managed 37 people.", "Cut Costs by 35%.", "Ran 8 sites.", "Packed 1099 orders."):
            self.assertEqual(len(build_resume.check_numbers([line], numbers)), 1, line)

    def test_dates(self):
        for good in ("Mar 2023 to present", "Paused", "Expected May 2027", "March 2023 to Present", "Sep 2019 to Aug 2021", "2013 to 2016", "2020"):
            self.assertRegex(good, build_resume.DATE_RE)
        self.assertNotRegex("a while ago", build_resume.DATE_RE)

    def test_a_number_used_for_something_else(self):
        numbers = (ROOT / "examples" / "john-smith" / "NUMBERS.md").read_text(encoding="utf-8")
        odd = "; ".join(build_resume.number_meanings(["Managed 14 clinics.", "Saved 14% on supplies.", "A weekly schedule for 14 staff."], numbers))
        self.assertIn("14 in 'Managed 14 clinics", odd)
        self.assertIn("14% in 'Saved", odd)
        self.assertNotIn("schedule for", odd)

    def test_bold_words_in_front_of_a_bullet(self):
        doc = build_resume.parse("# Ana Lopez\nBristol | ana@example.com\n\n## Experience\n### Stylist | 2013 to Present\n- **Colour:** Mixed Series 40 dyes\n- Cut hair\n")
        prof = {**build_resume.read_profile(None), "per_role": (2, 0), "numbers": "| Figure | Meaning |\n|---|---|\n| N01: 5 | chairs |"}
        rows = {name: (status, note) for name, status, note in build_resume.gate(doc, prof, {"pages": 1, "wraps": []}, None, 0.9, 1)}
        self.assertEqual((rows["Bullets per role"][0], rows["Numbers in names"]), ("PASS", ("LOOK", rows["Numbers in names"][1])))
        self.assertIn("Series 40", rows["Numbers in names"][1])      # shown, not swallowed: it could be a count

    def test_banned_words_without_quotes(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "VOICE.md").write_text('## Added by the user\n- rockstar, guru, AI\n- Avoid "ninja" and "KPI"\n', encoding="utf-8")
            self.assertLessEqual({"rockstar", "guru", "ai", "ninja", "kpi"}, set(build_resume.read_profile(Path(t))["banned"]))

    def test_help_exits_clean(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "build_resume.py"), "--help"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("build_resume.py", r.stdout)


if __name__ == "__main__":
    unittest.main()
