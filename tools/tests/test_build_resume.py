import datetime as dt
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_resume  # noqa: E402
import compare  # noqa: E402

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
        self.assertEqual((kinds.count("bullet"), kinds.count("text")), (13, 2))         # and a scope line under each employer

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
        good = ["Cut the planning from 8 hours to 1.5 a week for 38 staff.", "Recall letters by mail merge, saving an estimated 4 hours a week.",
                "Cut manual steps from 12 to 3."]
        self.assertEqual(build_resume.check_numbers(good, numbers), [])
        for line, words in (("Planned shifts for 2027 staff.", "2027 in"), ("Saved $8,400 on supplies.", "interviews only"),
                            ("Helped 15 patients a week with their bill.", "is an estimate"), ("Led 22 teams.", "22 in")):
            with self.subTest(line):
                self.assertIn(words, "; ".join(build_resume.check_numbers([line], numbers)))
        unconfirmed = numbers.replace("| 2027-01-17 | 2027-01-20 |", "| no | |", 1)
        for state in ("no", "pending"):
            self.assertIn("not confirmed", build_resume.check_numbers(["Planning takes 1.5 hours a week."], unconfirmed.replace("| no | |", f"| {state} | |"))[0])

    def test_text_that_got_lost_in_the_pdf_is_noticed(self):
        doc = build_resume.parse(SAMPLE.read_text(encoding="utf-8"))
        everything = " ".join([doc["contact"], doc["headline"], *(f"{a} {b}" for s in doc["sections"] for _, a, b in s["items"])])
        self.assertEqual(build_resume.missing_text(doc, everything), [])
        self.assertEqual(len(build_resume.missing_text(doc, everything.replace("Entered 1,900 paper files", ""))), 1)
        phone = doc["contact"].split("|")[1].strip()
        self.assertEqual(build_resume.missing_text(doc, everything.replace(phone, "")), [phone])

    def run_builder(self, folder, *more, pages=1, code=0):
        """main() with a pretended Word: the built files hold "new". -> what it printed"""
        def pretend_pdf(docx_path, pdf_path):
            pdf_path.write_bytes(b"new")
            return dict(ok=True, pages=pages, how="test", wraps=[])
        fakes = dict(build_docx=lambda doc, path, *a: Path(path).write_bytes(b"new"), make_pdf=pretend_pdf, pdf_text=lambda p: (None, None), render_pages=lambda *a, **k: [])
        with mock.patch.multiple(build_resume, **fakes), mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": str(folder)}), \
                mock.patch.object(sys, "argv", ["x", str(SAMPLE), *more]), mock.patch("builtins.print") as said:
            try:
                build_resume.main()
                got = 0
            except SystemExit as e:
                got = e.code
        text = " ".join(str(c.args[0]) for c in said.call_args_list if c.args)
        self.assertEqual(got, code, text)
        return text

    def compared(self, folder, **more):
        (Path(folder) / "resume" / "comparison.json").write_text(json.dumps({"file": "John_Smith_Resume", "lines": compare.wording(SAMPLE), "passed": True, **more}), encoding="utf-8")

    def test_the_live_resume_changes_only_when_the_user_approves(self):
        with tempfile.TemporaryDirectory() as t:
            live, draft = Path(t) / "resume" / "live" / "John_Smith_Resume.pdf", Path(t) / "resume" / "draft"
            live.parent.mkdir(parents=True)
            draft.mkdir()
            live.write_bytes(b"approved")
            (draft / "John_Smith_Resume.original.docx").write_bytes(b"the user's own")
            self.run_builder(t, pages=2, code=1)
            self.assertIn("does not pass the checks", self.run_builder(t, "--publish", code=1))
            self.run_builder(t)
            self.assertIn("not compared with an example", self.run_builder(t, "--publish", code=1))
            (Path(t) / "DECISIONS.md").write_text(f'{dt.date.today()} | finished as it is, the user wants to stop: "ok enough" | revisit when: a new job', encoding="utf-8")
            self.run_builder(t, "--publish", code=1)         # the user can end the questions, but not skip the critic
            self.assertEqual(live.read_bytes(), b"approved")
            self.compared(t, passed=False)
            self.run_builder(t, "--publish")
            self.assertEqual(live.read_bytes(), b"new")
            self.assertEqual([f.name for f in draft.iterdir()], ["John_Smith_Resume.original.docx"])

    def test_only_what_was_checked_is_published(self):
        with tempfile.TemporaryDirectory() as t:
            draft = Path(t) / "resume" / "draft"
            self.run_builder(t)
            self.compared(t)
            (draft / "John_Smith_Resume.docx").write_bytes(b"changed by hand")
            self.assertIn("changed after the last build", self.run_builder(t, "--publish", code=1))
            self.run_builder(t)
            now = build_resume.read_profile(SAMPLE.parent)
            with mock.patch.object(build_resume, "read_profile", lambda folder: {**now, "banned": ["insurance"]}):        # a word that the user banned after the build
                self.assertIn("Banned words: insurance", self.run_builder(t, "--publish", code=1))
            (draft / "John_Smith_Resume.check").write_text("", encoding="utf-8")          # the computer stopped in the middle
            self.assertIn("build again", self.run_builder(t, "--publish", code=1))
            self.assertEqual([f.name for f in draft.iterdir() if f.suffix == ".new"], [])
            self.run_builder(t, "--no-pdf")          # not a way around the checks
            self.assertIn("needs a PDF", self.run_builder(t, "--publish", code=1))
            (draft / "John_Smith_Resume.pdf").write_bytes(b"saved by hand")
            with mock.patch.object(build_resume, "gate", lambda *a: [("Page count", "FAIL", "2")]):
                self.assertIn("Page count: 2", self.run_builder(t, "--publish", code=1))
            with mock.patch.object(build_resume, "gate", lambda *a: []):
                self.run_builder(t, "--publish")
            self.run_builder(t, "--out", str(Path(t) / "resume" / "live"), code=1)
            self.run_builder(t, "--spacing", "wide", code=1)

    def test_a_resume_that_is_open_in_word(self):
        with tempfile.TemporaryDirectory() as t:
            self.run_builder(t)
            kept = {f: f.read_bytes() for f in (Path(t) / "resume" / "draft").iterdir()}

            def locked(file, mode="r", *a, **k):
                if str(file).endswith(".pdf") and mode == "ab":
                    raise PermissionError(13, "in use", str(file))
                return open(file, mode, *a, **k)
            with mock.patch.object(build_resume, "open", locked, create=True):
                self.assertIn("John_Smith_Resume.pdf is open in another program", self.run_builder(t, code=1))
            self.assertEqual({f: f.read_bytes() for f in kept}, kept)

    def test_an_honest_short_resume_needs_the_users_word(self):
        doc = build_resume.parse("# Ana Lopez\nBristol | ana@example.com\n\n## Experience\n### Stylist | 2013 to Present\n- Cut and colour\n- Swept the floor\n### Junior | 2010 to 2013\n- Washed hair\n")
        prof = build_resume.read_profile(None)
        text = "Ana Lopez Bristol ana@example.com Ten years of experience. EXPERIENCE Stylist 2013 to Present Cut and colour Swept the floor Junior 2010 to 2013 Washed hair"
        check = lambda fill, pages=1, **more: {name: status for name, status, _ in build_resume.gate(doc, prof, {"pages": pages, "wraps": []}, text, fill, 1, **more)}
        rows = check(0.58)
        self.assertEqual((rows["Page fill"], rows["Short bullets"], rows["One date format"], rows["ATS text order"]), ("FAIL", "FAIL", "PASS", "PASS"))
        self.assertEqual([check(x)["Page fill"] for x in (0.84, 0.85, 0.94)], ["FAIL", "PASS", "PASS"])
        rows = check(0.58, short_ok=True)
        self.assertEqual((rows["Page fill"], rows["Short bullets"], rows["Page count"]), ("SHORT", "SHORT", "PASS"))
        self.assertEqual(check(0.9, pages=2, short_ok=True)["Page count"], "FAIL")
        with tempfile.TemporaryDirectory() as t:
            agreed = lambda line, day=dt.date(2027, 2, 8): (Path(t) / "DECISIONS.md").write_text(line, encoding="utf-8") and build_resume.user_is_done([Path(t)], day)
            self.assertTrue(agreed('2027-02-01 | finished as it is, nothing more to add after the tick list: "that is all I did" | revisit when: a new job'))
            self.assertTrue(agreed('2027-02-01 | finished as it is, the user wants to stop: "ok enough" | revisit when: a new job'))
            self.assertFalse(agreed('2027-02-01 | finished as it is, the user wants to stop: "ok enough" | revisit when: a new job', dt.date(2028, 2, 9)))       # a year later there is more
            self.assertFalse(agreed('2027-02-01 | finished as it is: "no awards" | revisit when: a new job'))       # an answer to something else
            self.assertFalse(agreed("2027-02-01 | finished as it is, nothing more to add after the tick list | revisit when: a new job"))       # not the user's words
            self.assertTrue(agreed('| 2027-02-08 | finished as it is, the user said to save it like this: "looks good, save it" | a new job |'))         # a table row
            for wrong in ('2027-02-10 | finished as it is, the user wants to stop: "ok" |', '2027-99-99 | finished as it is, the user wants to stop: "ok" |', build_resume.FINISHED.replace("YYYY-MM-DD", "2027-02-01")):
                self.assertFalse(agreed(wrong), wrong)
            (Path(t) / "DECISIONS.md").unlink()
            (Path(t) / "resume.md").write_text(f"# Ana Lopez\nBristol\n\n## Experience\n### Stylist | {dt.date.today().year} to Present\n- Cut hair\n", encoding="utf-8")
            with mock.patch.object(sys, "argv", ["x", str(Path(t) / "resume.md"), "--out", str(Path(t) / "o"), "--allow-short"]), mock.patch("builtins.print") as said, self.assertRaises(SystemExit):
                build_resume.main()
            self.assertIn("Ask the tick list first", str(said.call_args))

    def test_a_long_line_and_a_lonely_word_fail(self):
        one = "word"
        while len(build_resume.broken(one, build_resume.line_room() + build_resume.INDENT)) == 1:
            one += " word"
        doc = build_resume.parse(f"# Ana Lopez\nBristol\n\n## Summary\n{one}\n\n## Experience\n### Stylist | 2013 to Present\n- " + "Cut and coloured hair for many people " * 4 + "\n")
        rows = {name: note for name, status, note in build_resume.gate(doc, build_resume.read_profile(None), {"pages": 1, "wraps": None}, None, 0.9, 1) if status == "FAIL"}
        self.assertEqual(set(rows), {"Wrapped bullets", "Lonely words"})
        self.assertIn("too long", rows["Wrapped bullets"])

    def test_numbers_that_are_part_of_a_name(self):
        numbers = (ROOT / "examples" / "john-smith" / "NUMBERS.md").read_text(encoding="utf-8")
        for line in ("Supported Microsoft 365, Windows 11 and AWS S3.", "Kept the kitchen to ISO 22000 standards.", "Gave Tier 2 support 24/7.", "Drove Class 1 vehicles."):
            self.assertEqual(build_resume.check_numbers([line], numbers), [], line)
        for line in ("Administered 401(k) plans.", "Checked 1099 forms.", "Passed the 2025 safety audit."):
            self.assertEqual(build_resume.check_numbers([line], numbers), [], line)
        for line in ("Managed 37 people.", "Cut Costs by 35%.", "Ran 7 sites.", "Packed 1099 orders."):
            self.assertEqual(len(build_resume.check_numbers([line], numbers)), 1, line)

    def test_the_example_is_strong_and_a_thin_resume_is_not(self):
        strong = build_resume.parse(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual((build_resume.weak_spots(strong), build_resume.short_lines(strong), build_resume.long_lines(strong), build_resume.lonely_words(strong)), ([], [], [], []))
        self.assertTrue(any(pages == 1 and 0.85 <= fill <= 0.96 for pages, fill in (build_resume.estimate(strong, tier) for tier in build_resume.TIERS)))
        thin = build_resume.parse("# Ana Lopez\nBristol | ana@example.com\n\n## Experience\n### Cashier | 2019 to Present\n**Corner Shop** | Bristol\n"
                                  "- Helped customers\n- Cleaned the shop\n- Served about 300 customers a shift on the till and settled refunds and complaints without calling a manager\n")
        found = dict(build_resume.weak_spots(thin))
        self.assertEqual(set(found), {"Weak verbs", "Newest job", "Scope line", "Proof"})
        self.assertEqual(build_resume.short_lines(thin), [])          # two short ones are fine, a third is not
        thin["sections"][0]["items"].append(("bullet", "Locked up", ""))
        self.assertEqual([x.split(" fills")[0] for x in build_resume.short_lines(thin)], ["'Helped customers'", "'Cleaned the shop'", "'Locked up'"])
        self.assertLess(max(fill for pages, fill in (build_resume.estimate(thin, tier) for tier in build_resume.TIERS)), 0.85)      # no layout hides it

    def test_one_long_line_does_not_shrink_the_page(self):
        lines = "".join(f"- Served about {n}00 customers a shift on the till and settled refunds and complaints without a manager\n" for n in range(1, 6))
        doc = build_resume.parse("# Ana Lopez\nBristol\n\n## Experience\n### Cashier | 2019 to Present\n" + lines + "- Served about 300 customers a shift on the till and settled every single refund and every complaint without the shop manager\n")
        self.assertTrue(build_resume.long_lines(doc, "roomy") and not build_resume.long_lines(doc, "compact"))
        best = max(build_resume.TIERS, key=lambda t: build_resume.worth(doc, *build_resume.estimate(doc, t), t))
        self.assertEqual(best, "roomy")

    def test_a_result_in_bold(self):
        doc = build_resume.parse("# Ana Lopez\nBristol | ana@example.com\n\n## Experience\n### Clerk | 2019 to Present\n**Corner Shop** | Bristol\n"
                                 "- Cut denials from **11% to 4%** in a year\n- **Orders:** packed **90 a day**, alone\n- Left a ** star in\n")
        self.assertEqual([(k, a, b) for k, a, b in doc["sections"][0]["items"][2:]],
                         [("bullet", "Cut denials from 11% to 4% in a year", ""), ("labelled", "Orders:", "packed 90 a day, alone"), ("bullet", "Left a  star in", "")])
        self.assertEqual(doc["bold"], {"Cut denials from 11% to 4% in a year": ["Cut denials from ", "11% to 4%", " in a year"], "packed 90 a day, alone": ["packed ", "90 a day", ", alone"]})
        try:
            import docx
        except ImportError:
            self.skipTest("python-docx not installed")
        with tempfile.TemporaryDirectory() as t:
            build_resume.build_docx(doc, Path(t) / "x.docx")
            bold = [r.text for p in docx.Document(str(Path(t) / "x.docx")).paragraphs if p.style.name == "List Bullet" for r in p.runs if r.bold]
        self.assertEqual(bold, ["11% to 4%", "Orders: ", "90 a day"])
        plain = build_resume.parse(SAMPLE.read_text(encoding="utf-8").replace("**", ""))
        self.assertIn("Nothing stands out", dict(build_resume.weak_spots(plain)))

    def test_air_is_not_text_and_a_white_strip_fails(self):
        """31 lines spread over a page, or lines that stop early, once passed as a full page."""
        for tier in build_resume.TIERS.values():
            self.assertLess(tier["body"] * 1.2207 * tier["line"] + tier["after"], 15.1)           # from one line to the next, in points
        strong = SAMPLE.read_text(encoding="utf-8")
        check = lambda text, fill=0.94: {name: status for name, status, _ in build_resume.gate(build_resume.parse(text), build_resume.read_profile(None), {"pages": 1, "wraps": []}, None, fill, 1, tier="snug")}
        self.assertEqual(check(strong)["Right edge"], "PASS")
        cut = "\n".join(x[:88].rstrip() if x.startswith("- ") and not x.startswith("- **") else x for x in strong.splitlines())
        self.assertEqual(check(cut)["Right edge"], "FAIL")
        lines = strong.splitlines()
        few = build_resume.parse("\n".join(x for n, x in enumerate(lines) if not (x.startswith("- ") and sum(y.startswith("- ") for y in lines[:n]) > 9)))
        self.assertLess(max(fill for _, fill in (build_resume.estimate(few, tier) for tier in build_resume.TIERS)), 0.85)

    def test_the_width_of_a_line(self):         # measured with the real font: 6.272 inches at 11 pt
        text = "Moved the weekly schedule of 38 staff from paper to Excel, which saves 6.5 planning hours per week."
        self.assertAlmostEqual(build_resume.inches(text, 11), 6.272, delta=0.05)
        self.assertEqual(build_resume.broken("one two three four", build_resume.inches("one two three")), ["one two three", "four"])

    def test_a_letter_in_the_look_of_the_resume(self):
        try:
            import docx
        except ImportError:
            self.skipTest("python-docx not installed")
        with tempfile.TemporaryDirectory() as t:
            text, resume = Path(t) / "cover-letters" / "northwind.md", Path(t) / "resume" / "resume.md"
            text.parent.mkdir()
            resume.parent.mkdir()
            resume.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            text.write_text("Dear Hiring Manager,\n\nI plan the week for 14 people.\nI am passionate about [company].\n\nKind regards,\n\nJohn Smith\n", encoding="utf-8")
            with mock.patch.object(build_resume, "make_pdf", lambda docx, pdf: {"ok": True, "pages": 1}), mock.patch.object(build_resume, "render_pages", lambda *a: []), \
                    mock.patch("builtins.print") as said:
                build_resume.letter(text)
            page = [p.text for p in docx.Document(str(text.parent / "John_Smith_Cover_Letter_northwind.docx")).paragraphs]
            self.assertEqual((page[0], page[2], page[-1]), ("John Smith", "Dear Hiring Manager,", "John Smith"))
            self.assertIn("@", page[1])
            self.assertIn("To take out: passionate, [company]", str(said.call_args_list))

    def test_a_plain_year_is_not_a_figure(self):
        numbers = (ROOT / "examples" / "john-smith" / "NUMBERS.md").read_text(encoding="utf-8")
        for line in ("Built a schedule for the clinics (2025).", "Safety course, 2023.", "Renewed March 2025.", "Led it in summer 2024.", "Led it from 2019 to 2022.", "Had no team before 2022.",
                     "Left no shift open in all of 2026.", "Moved it at the end of 2024.", "Kept it up throughout 2025."):
            self.assertEqual(build_resume.check_numbers([line], numbers), [], line)
        for line in ("Served 2025 people.", "Fed all of 2025 people."):
            self.assertTrue(build_resume.check_numbers([line], numbers), line)

    def test_dates(self):
        for good in ("Mar 2023 to present", "Paused", "Expected May 2027", "March 2023 to Present", "Sep 2019 to Aug 2021", "2013 to 2016", "2020"):
            self.assertRegex(good, build_resume.DATE_RE)
        self.assertNotRegex("a while ago", build_resume.DATE_RE)

    def test_a_number_used_for_something_else(self):
        numbers = (ROOT / "examples" / "john-smith" / "NUMBERS.md").read_text(encoding="utf-8")
        odd = "; ".join(build_resume.number_meanings(["Managed 38 clinics.", "Saved 38% on supplies.", "A weekly schedule for 38 staff."], numbers))
        self.assertIn("38 in 'Managed 38 clinics", odd)
        self.assertIn("38% in 'Saved", odd)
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
