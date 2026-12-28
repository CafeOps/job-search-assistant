import datetime as dt
import io
import json
import subprocess
import sys
import tempfile
import types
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
        unconfirmed = numbers.replace("| 2026-11-20 | 2026-11-23 |", "| no | |", 1)
        for state in ("no", "pending"):
            self.assertIn("not confirmed", build_resume.check_numbers(["Planning takes 1.5 hours a week."], unconfirmed.replace("| no | |", f"| {state} | |"))[0])

    def test_text_that_got_lost_in_the_pdf_is_noticed(self):
        doc = build_resume.parse(SAMPLE.read_text(encoding="utf-8"))
        everything = " ".join([doc["contact"], doc["headline"], *(f"{a} {b}" for s in doc["sections"] for _, a, b in s["items"])])
        self.assertEqual(build_resume.missing_text(doc, everything), [])
        self.assertEqual(len(build_resume.missing_text(doc, everything.replace("Entered 1,900 paper files", ""))), 1)
        phone = doc["contact"].split("|")[1].strip()
        self.assertEqual(build_resume.missing_text(doc, everything.replace(phone, "")), [phone])

    def run_builder(self, folder, *more, pages=1, code=0, source=SAMPLE, during=lambda: None):
        """main() with a pretended Word: the built files hold "new". during: what happens while Word works. -> what it printed"""
        def pretend_pdf(docx_path, pdf_path):
            during()
            pdf_path.write_bytes(b"new")
            return dict(ok=True, pages=pages, how="test", wraps=[])
        fakes = dict(build_docx=lambda doc, path, *a: Path(path).write_bytes(b"new"), make_pdf=pretend_pdf, pdf_text=lambda p: (None, None), render_pages=lambda *a, **k: [])
        with mock.patch.multiple(build_resume, **fakes), mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": str(folder)}), \
                mock.patch.object(sys, "argv", ["x", str(source), *more]), mock.patch("builtins.print") as said:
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

    def test_a_change_while_word_works_is_noticed(self):
        """The page has the old words then, so it must not go live as the newest."""
        with tempfile.TemporaryDirectory() as t, mock.patch.object(build_resume, "gate", lambda *a: [("Page count", "PASS", "1")]):
            source, rules = Path(t) / "resume" / "resume.md", ("--profile", str(SAMPLE.parent))
            source.parent.mkdir()
            source.write_bytes(SAMPLE.read_bytes())
            self.run_builder(t, *rules, source=source, during=lambda: source.write_bytes(SAMPLE.read_bytes() + b"\n"))
            self.assertIn("changed after the last build", self.run_builder(t, *rules, "--publish", source=source, code=1))

    def test_an_add_on_that_is_only_half_there_is_named(self):
        with mock.patch.dict(sys.modules, {"docx": types.ModuleType("docx"), "docx.shared": None}), mock.patch("builtins.print") as said, \
                self.assertRaises(SystemExit):
            build_resume.build_docx(build_resume.parse(SAMPLE.read_text(encoding="utf-8")), Path("never.docx"))
        self.assertIn("python-docx is not installed", " ".join(str(c.args[0]) for c in said.call_args_list if c.args))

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

    def test_an_old_letter_that_is_open_is_not_left_standing_without_a_word(self):
        try:
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("python-docx not installed")
        with tempfile.TemporaryDirectory() as t:
            text = Path(t) / "cover-letters" / "acme.md"
            text.parent.mkdir()
            text.write_text("# Ana Lopez\nBristol\n\nDear Hiring Manager,\n\nI plan the week.\n", encoding="utf-8")
            old = text.parent / "Ana_Lopez_Cover_Letter_acme.pdf"
            old.write_bytes(b"old letter")

            def locked(file, mode="r", *a, **k):
                if str(file).endswith(".pdf") and mode == "ab":
                    raise PermissionError(13, "in use", str(file))
                return open(file, mode, *a, **k)
            no_pdf = lambda *a: {"ok": False, "pages": None}          # what make_pdf says when it can't write over the old one
            with mock.patch.object(build_resume, "open", locked, create=True), mock.patch.object(build_resume, "make_pdf", no_pdf), \
                    mock.patch("builtins.print") as said, self.assertRaises(SystemExit):
                build_resume.letter(text)
            self.assertIn("Ana_Lopez_Cover_Letter_acme.pdf is open in another program", str(said.call_args_list))
            self.assertEqual(sorted(f.name for f in text.parent.iterdir()), ["Ana_Lopez_Cover_Letter_acme.pdf", "acme.md"])

    def test_an_honest_short_resume_needs_the_users_word(self):
        doc = build_resume.parse("# Ana Lopez\nBristol | ana@example.com\n\n## Experience\n### Stylist | 2013 to Present\n- Cut and colour\n- Swept the floor\n### Junior | 2010 to 2013\n- Washed hair\n")
        prof = build_resume.read_profile(None)
        text = "Ana Lopez Bristol ana@example.com Ten years of experience. EXPERIENCE Stylist 2013 to Present Cut and colour Swept the floor Junior 2010 to 2013 Washed hair"
        check = lambda fill, pages=1, **more: {name: status for name, status, _ in build_resume.gate(doc, prof, {"pages": pages, "wraps": []}, text, fill, 1, **more)}
        rows = check(0.58)
        self.assertEqual((rows["Page fill"], rows["One date format"], rows["ATS text order"]), ("FAIL", "PASS", "PASS"))
        self.assertEqual(rows["Thin lines"], "WEAK")          # short lines alone never fail
        self.assertEqual([check(x)["Page fill"] for x in (0.84, 0.85, 0.94)], ["FAIL", "PASS", "PASS"])
        rows = check(0.58, short_ok=True)
        self.assertEqual((rows["Page fill"], rows["Thin lines"], rows["Page count"]), ("SHORT", "WEAK", "PASS"))
        self.assertEqual(check(0.9, pages=2, short_ok=True)["Page count"], "FAIL")
        with tempfile.TemporaryDirectory() as t:
            agreed = lambda line, day=dt.date(2027, 2, 8): (Path(t) / "DECISIONS.md").write_text(line, encoding="utf-8") and build_resume.user_is_done([Path(t)], day)
            self.assertTrue(agreed('2027-02-01 | finished as it is, nothing more to add after the tick list: "that is all I did" | revisit when: a new job'))
            self.assertTrue(agreed('2027-02-01 | finished as it is, the user wants to stop: "ok enough" | revisit when: a new job'))
            for later in (dt.date(2027, 2, 9), dt.date(2028, 2, 9)):          # their yes has no end date
                self.assertTrue(agreed('2027-02-01 | finished as it is, the user wants to stop: "ok enough" | revisit when: a new job', later), later)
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

    def lines_of(self, bullet, summary="Stylist.", skills="Cut and colour", wraps=None):
        """The rows of the gate about lines, for one bullet -> {name: (status, note)}"""
        doc = build_resume.parse(f"# Ana Lopez\nBristol\n\n## Summary\n{summary}\n\n## Skills\n- **Hair:** {skills}\n\n## Experience\n### Stylist | 2013 to Present\n- {bullet}\n")
        rows = build_resume.gate(doc, build_resume.read_profile(None), {"pages": 1, "wraps": wraps}, None, 0.9, 1)
        return {name: (status, note) for name, status, note in rows}

    def as_long_as(self, lines, words=0):
        """A text that the page breaks into this many lines, with this many words on the last one (0: a full line)."""
        room, text = build_resume.line_room(), "Cut"
        while len(build_resume.broken(text, room)) < lines:
            text += " hair"
        for _ in range(words - 1 if words else 14):
            text += " hair"
        self.assertEqual(len(build_resume.broken(text, room)), lines)
        return text

    def failed(self, *args, **kwargs):
        return {name for name, (status, _) in self.lines_of(*args, **kwargs).items() if status == "FAIL"}

    def test_a_bullet_takes_one_line_or_two(self):
        self.assertEqual(self.failed("Cut and coloured hair"), set())          # far from the right edge: no filler needed
        self.assertEqual(self.failed(self.as_long_as(2)), set())
        self.assertEqual(self.failed(self.as_long_as(2, 3)), set())            # three words on the second line
        for words in (1, 2):
            self.assertEqual(self.failed(self.as_long_as(2, words)), {"Lonely words"}, words)
        self.assertEqual(self.failed(self.as_long_as(3)), {"Line count"})
        self.assertIn("takes 3 lines", self.lines_of(self.as_long_as(3))["Line count"][1])
        self.assertEqual(self.failed("x", summary=self.as_long_as(3)), set())          # the summary has two or three lines
        self.assertEqual(self.failed("x", summary=self.as_long_as(2, 1)), {"Lonely words"})
        self.assertEqual(self.failed("x", skills=self.as_long_as(2)), {"Line count"})          # a skills row takes one

    def test_word_says_where_the_lines_break(self):
        said = self.as_long_as(2)
        wraps = lambda count, tail, text=said: [[text[:70], count, tail]]
        self.assertEqual(self.failed(said, wraps=wraps(2, "hair and three more")), set())
        self.assertEqual(self.failed(said, wraps=wraps(2, "hair hair")), {"Lonely words"})
        self.assertEqual(self.failed(said, wraps=wraps(3, "hair and three more")), {"Line count"})
        self.assertEqual(self.failed("x", skills="Cut and colour", wraps=[["Hair:\tCut and colour", 2, "and colour and more"]]), {"Line count"})
        self.assertEqual(build_resume.wrapped("2\tand more \tHair:\tCut and colour"), ["Hair:\tCut and colour", 2, "and more"])
        self.assertEqual(build_resume.wrapped("M\u00fcller"), "M\u00fcller")

    def test_the_rules_say_what_the_gate_does(self):
        """docs/03 and the gate once disagreed: one-line bullets to the right edge in one place, one or two lines in another."""
        rules = (ROOT / "docs" / "03-resume-rules.md").read_text(encoding="utf-8")
        self.assertIn("one line or two", rules)
        self.assertIn("three words or more", rules)
        self.assertIn("till (UK) or register (US, Canada)", rules)          # an AI carries "till" to an American page
        self.assertNotIn("right edge", compare.POINTS["look"])          # the critic is not asked for it either
        for gone in ("right edge: 9", "One line per bullet", "Every bullet on one line", "93 to 99%", "Right edge\"", "Short bullets", "under 85% is refused"):
            self.assertNotIn(gone, rules)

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
        self.assertTrue(build_resume.lonely_words(doc, "roomy") and not build_resume.lonely_words(doc, "compact"))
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

    def test_air_is_not_text_and_a_white_strip_is_fine(self):
        """31 lines spread over a page once passed as a full page. Lines that stop early do not fail."""
        for tier in build_resume.TIERS.values():
            self.assertLess(tier["body"] * 1.2207 * tier["line"] + tier["after"], 15.1)           # from one line to the next, in points
        strong = SAMPLE.read_text(encoding="utf-8")
        check = lambda text, fill=0.94: {name: status for name, status, _ in build_resume.gate(build_resume.parse(text), build_resume.read_profile(None), {"pages": 1, "wraps": []}, None, fill, 1, tier="snug")}
        cut = "\n".join(x[:88].rstrip() if x.startswith("- ") and not x.startswith("- **") else x for x in strong.splitlines())
        self.assertNotIn("FAIL", check(cut).values())          # lines that stop early are fine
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
                    mock.patch("builtins.print") as said, self.assertRaises(SystemExit):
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
        for good in ("Mar 2023 to present", "Paused", "Expected May 2027", "March 2023 to Present", "Sep 2019 to Aug 2021", "2013 to 2016", "2020",
                     "May to Sep 2025", "May to Sep 2025, May to Sep 2026", "Jun 2024 to Aug 2024, Jun 2025 to Present", "Summers 2025 and 2026", "Summer 2025", "Summers 2023, 2024 and 2025"):
            self.assertRegex(good, build_resume.DATE_RE)
        for bad in ("a while ago", "May 2025 to Sep", "May to Sep", "May to Sep 2025,", "05/2025 to 09/2025", "Summers 25 and 26", "2025, 2026", "Summers"):
            self.assertNotRegex(bad, build_resume.DATE_RE)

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

    def test_a_folder_name_never_runs(self):
        """PowerShell ends a text at a curly quote too, so the name of a folder like Ana\u2019s could run as a command."""
        with tempfile.TemporaryDirectory() as t:
            word, pdf = Path(t) / "Ana\u2019;Remove-Item x;\u2019s" / "a.docx", Path(t) / "a.pdf"
            pdf.write_bytes(b"new")
            answer = subprocess.CompletedProcess([], 0, stdout="WRAP=M\u00fcller\nPAGES=1\n")
            with mock.patch.object(sys, "platform", "win32"), mock.patch.object(subprocess, "run", return_value=answer) as ran:
                res = build_resume.make_pdf(word, pdf)
        self.assertEqual((res["ok"], res["pages"], res["wraps"]), (True, 1, ["M\u00fcller"]))
        self.assertNotIn("Remove-Item", " ".join(ran.call_args[0][0]))
        self.assertEqual((ran.call_args[1]["env"]["JHA_DOCX"], ran.call_args[1]["env"]["JHA_PDF"], ran.call_args[1]["encoding"]), (str(word), str(pdf), "utf-8"))

    def test_a_full_disk_does_not_cost_the_live_resume(self):
        with tempfile.TemporaryDirectory() as t:
            live, history = Path(t) / "live", Path(t) / "history"
            live.mkdir()
            (live / "Sam_Resume.docx").write_bytes(b"approved")
            new = Path(t) / "Sam_Resume.docx"
            new.write_bytes(b"new")
            with mock.patch.object(build_resume.shutil, "copy", side_effect=OSError(28, "disk full")), self.assertRaises(OSError):
                build_resume.publish([new], live, "Sam_Resume")
            self.assertEqual((live / "Sam_Resume.docx").read_bytes(), b"approved")
            for old in ("07_2027-01-01", "100_2027-01-02", "notes"):
                (history / old).mkdir(parents=True)
            self.assertTrue(build_resume.publish([new], live, "Sam_Resume").name.startswith("101_"))
            self.assertEqual([(f.name, f.read_bytes()) for f in live.iterdir()], [("Sam_Resume.docx", b"new")])

    def test_numbers_in_the_name_of_a_form_or_a_norm(self):
        numbers = (ROOT / "examples" / "john-smith" / "NUMBERS.md").read_text(encoding="utf-8")
        for line in ("Checked the I-9 of each new hire.", "W-4 and W-2s filed on time.", "Sorted the H-1B and H-2A papers.", "Taught K-12 staff the COVID-19 rules.", "Coded in ICD-10.", "Kept to ISO-9001.", "Audited to ISO 9001:2015 and ISO/IEC 27001:2022."):
            self.assertEqual(build_resume.check_numbers([line], numbers), [], line)
        for line in ("Cut costs by USD-5,000.", "Saved GBP-250k.", "Grew sales by USD-27M.", "Led a team-27.", "Reached the TOP-27%."):
            self.assertEqual(len(build_resume.check_numbers([line], numbers)), 1, line)

    def test_only_the_whole_word_is_allowed_again(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "VOICE.md").write_text('## Added by the user\n- AI, flag\n\n## Allowed (don\'t re-flag)\n- Trained, dynamic, "team player"\n', encoding="utf-8")
            banned = build_resume.read_profile(Path(t))["banned"]
        self.assertLessEqual({"ai", "flag"}, set(banned))
        self.assertFalse({"dynamic", "team player"} & set(banned))

    def test_served_with_a_number_is_not_a_weak_verb(self):
        lazy = lambda line: bool(build_resume.LAZY.match(line))
        self.assertEqual([lazy(x) for x in ("Served about 300 customers a shift", "Serve up to 80 lunches a day", "Served customers at the till", "Helped 3 customers")], [False, False, True, True])

    def test_bold_results_count_in_every_kind_of_line(self):
        job = "# Ana Lopez\nBristol\n\n## Experience\n### Clerk | 2019 to Present\n"
        spots = lambda *lines: dict(build_resume.weak_spots(build_resume.parse(job + "\n".join(f"- {x}" for x in lines))))
        plain = ["Packed the orders of the day"] * 3
        self.assertNotIn("Nothing stands out", spots("**Orders:** packed **90 a day**", "**Denials fell to 4%** in a year", "Cut waste by **5%**", *plain))
        self.assertIn("Nothing stands out", spots("**Orders:** packed all day", "**Stock**: counted it", "**Till:** closed it", *plain))        # a label is not a result

    def test_what_is_refused_and_what_is_only_weak(self):
        doc = build_resume.parse("# Ana Lopez\nBristol\n\n## Experience\n### Clerk | 2019 to Present\n" + "- Packed the orders of the day\n" * 6)
        prof = {**build_resume.read_profile(None), "band": (107, 119)}
        check = lambda fill=0.9, allowed=1, **more: {name: status for name, status, _ in build_resume.gate(doc, prof, {"pages": allowed, "wraps": []}, None, fill, allowed, **more)}
        self.assertEqual(check()["Width band 107-119"], "LOOK")
        two = build_resume.parse("# Ana Lopez\nBristol\n\n## Experience\n### Clerk | 2019 to Present\n- " + "Packed the orders of the day " * 6 + "\n")
        self.assertEqual(dict((n, s) for n, s, _ in build_resume.gate(two, prof, {"pages": 1, "wraps": []}, None, 0.9, 1))["Width band 107-119"], "PASS")        # two lines
        self.assertEqual([check(fill, 2)["Page fill"] for fill in (0.45, 0.55, 0.9)], ["FAIL", "PASS", "PASS"])
        self.assertEqual(check(0.55)["Page fill"], "FAIL")

    def test_a_page_that_is_not_full_is_said_so(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "DECISIONS.md").write_text(f'{dt.date.today()} | finished as it is, the user wants to stop: "ok enough" | revisit when: a new job', encoding="utf-8")
            with mock.patch.object(build_resume, "gate", lambda *a: [("Page fill", "SHORT", "")]):
                self.assertIn("the page is not full", self.run_builder(t, "--allow-short"))

    def test_what_stops_a_letter(self):
        try:
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("python-docx not installed")
        with tempfile.TemporaryDirectory() as t:
            text, preview = Path(t) / "cover-letters" / "acme.md", Path(t) / "cover-letters" / "preview"
            preview.mkdir(parents=True)
            (preview / "page-1.png").write_bytes(b"the resume")
            for name in ("VOICE.md", "NUMBERS.md"):
                (Path(t) / name).write_text((SAMPLE.parent / name).read_text(encoding="utf-8"), encoding="utf-8")

            def build(body, pdf=True):
                text.write_text(f"# Ana Lopez\nBristol\n\nDear Hiring Manager,\n\n{body}\n", encoding="utf-8")
                with mock.patch.object(build_resume, "make_pdf", lambda docx, out: {"ok": pdf, "pages": 1 if pdf else None}), mock.patch("builtins.print") as said, \
                        mock.patch.object(sys, "argv", ["x", "--paper", "a4", "--letter", str(text)]):
                    try:
                        build_resume.main()
                        code = 0
                    except SystemExit as e:
                        code = e.code
                return code, str(said.call_args_list)
            code, said = build("My plan covers 38 staff. I lead 27 people.")
            self.assertEqual(code, 1)
            self.assertRegex(said, "27 in .{0,3}I lead")
            self.assertIn("take it out", said)
            self.assertNotIn("38 in", said)
            self.assertEqual(build("My plan covers 38 staff.")[0], 0)
            for body in ("I am passionate.", "I like [company].", "One word. " * 200, "I'm an office administrator for six dental clinics in Chicago."):
                self.assertEqual(build(body)[0], 1, body[:30])
            said = build("I plan the routes, and I like to keep a busy front desk calm. I'm an office administrator for six dental clinics in Chicago.")[1]
            self.assertIn("say it in the user's own way: 'I'm an office administrator", said)          # the sentence that was taken, not the start of its paragraph
            self.assertEqual(build("I plan the week.", pdf=False)[0], 0)
            code, said = build("I am passionate.", pdf=False)
            self.assertEqual((code, "To take out: passionate" in said), (1, True))
            self.assertEqual((preview / "page-1.png").read_bytes(), b"the resume")

    def test_a_letter_of_another_alphabet_does_not_stop_the_answer(self):
        """An AI assistant reads the output through a pipe, and on Windows that is cp1252."""
        def letter(*_):
            print("27 in '\u0141\u00f3d\u017a'")
        pipe = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        with mock.patch.object(build_resume, "letter", letter), mock.patch.object(sys, "stdout", pipe), mock.patch.object(sys, "argv", ["x", "--letter", str(SAMPLE)]):
            build_resume.main()
            pipe.flush()
        self.assertIn("\u0141\u00f3d\u017a", pipe.buffer.getvalue().decode("utf-8"))

    def test_the_user_can_publish_without_the_critic(self):
        with tempfile.TemporaryDirectory() as t:
            live = Path(t) / "resume" / "live" / "John_Smith_Resume.pdf"
            for flag in ("--skip-critic", "--user-approved"):
                with self.subTest(flag):
                    self.run_builder(t)
                    self.assertIn("--skip-critic", self.run_builder(t, "--publish", code=1))          # the refusal says how
                    with mock.patch.object(build_resume, "gate", lambda *a: [("Banned words", "FAIL", "synergy")]):
                        self.assertIn("synergy", self.run_builder(t, "--publish", flag, code=1))          # the other checks stay
                    said = self.run_builder(t, "--publish", flag)
                    self.assertIn("WARNING: this page was not compared", said)
                    self.assertEqual(live.read_bytes(), b"new")
            self.run_builder(t)
            self.compared(t, passed=False)
            self.assertIn("WARNING: the comparison found gaps", self.run_builder(t, "--publish", "--skip-critic"))
            self.run_builder(t)
            self.compared(t)
            self.assertNotIn("WARNING", self.run_builder(t, "--publish", "--skip-critic"))          # it was compared, so nothing to warn about

    def test_a_wrapped_line_with_a_tab_is_noticed(self):
        """Word hands back the tab between "Software:" and its tools, and resume.md has a space there."""
        doc = build_resume.parse("# Ana Lopez\nBristol\n\n## Skills\n- **Software:** Excel, the booking system and the till of the salon\n")
        word = {"pages": 1, "wraps": ["Software:\tExcel, the booking system and"]}
        rows = {name: status for name, status, _ in build_resume.gate(doc, build_resume.read_profile(None), word, None, 0.9, 1)}
        self.assertEqual(rows["Line count"], "FAIL")

    def test_libre_office_that_fails_does_not_stop_the_build(self):
        for error in (subprocess.TimeoutExpired("soffice", 240), PermissionError(13, "not allowed"), FileNotFoundError(2, "gone")):
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as t:
                with mock.patch.object(sys, "platform", "linux"), mock.patch.object(build_resume.paths, "libre_office", return_value="soffice"), \
                        mock.patch.object(subprocess, "run", side_effect=error):
                    res = build_resume.make_pdf(Path(t) / "a.docx", Path(t) / "a.pdf")
                self.assertEqual((res["ok"], res["pages"]), (False, None))

    def test_pages_that_can_not_be_counted_are_not_a_failure(self):
        """LibreOffice makes the PDF, and without pypdf, pypdfium2 or pdftoppm nothing here can open it."""
        with tempfile.TemporaryDirectory() as t:
            said = self.run_builder(t, pages=None)
            self.assertRegex(said, r"LOOK +Page count +not counted")
            self.compared(t)
            self.run_builder(t, "--publish")

    def test_pages_that_can_not_be_counted_fail_when_it_is_clearly_too_long(self):
        many = "- Cut and coloured hair for the regulars of the salon\n" * 80
        doc = build_resume.parse("# Ana Lopez\nBristol\n\n## Experience\n### Stylist | 2013 to Present\n" + many)
        pages = build_resume.estimate(doc, "normal")[0]
        self.assertGreater(pages, 1)
        status = lambda allowed: build_resume.gate(doc, build_resume.read_profile(None), {"pages": None, "wraps": None}, None, None, allowed)[0][:2]
        self.assertEqual(status(1), ("Page count", "FAIL"))
        self.assertEqual(status(pages), ("Page count", "LOOK"))

    def run_main(self, folder, *args):
        """main() with these words after the script's name -> (exit code, what it printed)"""
        with mock.patch.object(build_resume, "build_docx", lambda doc, path, *a: Path(path).write_bytes(b"new")), \
                mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": str(folder)}), mock.patch.object(sys, "argv", ["x", *args]), \
                mock.patch("builtins.print") as said, mock.patch.object(sys, "stderr", io.StringIO()) as errors:
            try:
                build_resume.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, " ".join(str(c.args[0]) for c in said.call_args_list if c.args) + errors.getvalue()

    def test_an_option_may_stand_in_front_of_the_file(self):
        with tempfile.TemporaryDirectory() as t:
            code, said = self.run_main(t, "--no-pdf", "--spacing", "snug", str(SAMPLE))
            self.assertEqual(code, 0, said)
            self.assertIn("Draft:", said)

    def test_an_option_without_its_value_says_so(self):
        with tempfile.TemporaryDirectory() as t:
            wrong = (["--pages"], ["--pages", "--publish"], ["--pages", "two"], ["--out"], ["--spacing", "huge"], ["--paper", "a5"], ["--publsh"])
            for more in wrong:
                with self.subTest(more):
                    code, said = self.run_main(t, str(SAMPLE), "--no-pdf", *more)
                    self.assertEqual(code, 2, said)
                    self.assertIn(more[0], said)
            self.assertEqual(list(Path(t).iterdir()), [])          # nothing was built from a command that was not understood
            missing = (["--letter"], "--letter needs"), (["--check-docx"], "--check-docx needs"), (["--publish"], "the resume's text file")
            for args, words in missing:
                code, said = self.run_main(t, *args)
                self.assertEqual(code, 1, said)
                self.assertIn(words, said)


if __name__ == "__main__":
    unittest.main()
