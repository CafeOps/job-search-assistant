"""Tests for tools/compare.py and the example resumes it uses. No Word, no picture and no network needed."""
import datetime as dt
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_resume as builder  # noqa: E402
import compare  # noqa: E402

class Examples(unittest.TestCase):
    def test_the_index_and_the_files(self):
        index = (ROOT / "examples" / "benchmarks" / "README.md").read_text(encoding="utf-8")
        for name, folder in compare.FOLDERS.items():
            self.assertIn(f"| [{name}](", index)
            self.assertIn(compare.WHEN[name], index)
            self.assertTrue((folder / "resume.md").is_file() and (folder / "preview" / "page-1.png").is_file(), name)
        for name in ("office", "new-field"):
            self.assertTrue((compare.FOLDERS[name] / "cover-letter.md").is_file() and (compare.FOLDERS[name] / "preview" / "letter.png").is_file(), name)

    def test_every_example_is_as_good_as_the_rules_ask(self):
        for name, folder in compare.FOLDERS.items():
            with self.subTest(name):
                doc, paper = builder.parse((folder / "resume.md").read_text(encoding="utf-8")), "a4" if name == "hands-on" else "letter"
                good = [t for t in builder.TIERS if not builder.long_lines(doc, t, paper) + builder.lonely_words(doc, t, paper) + builder.short_lines(doc, t, paper)]
                self.assertTrue(any(pages == 1 and builder.FULL <= fill <= builder.TOO_FULL for pages, fill in (builder.estimate(doc, t, paper) for t in good)))
                self.assertEqual(builder.weak_spots(doc), [])

    def test_a_sentence_from_an_example_is_noticed(self):
        line = "Closed alone three evenings a week in 2026: counted the cash, cleaned the fryer, set the alarm, locked up"
        self.assertEqual(len(builder.copied([line, "Served about 90 orders on game days and counted the cash alone"], Path("resume.md"))), 1)
        self.assertEqual(builder.copied([line], compare.FOLDERS["first-job"] / "resume.md"), [])


    @unittest.skipUnless(builder.has_pillow(), "Pillow not installed")
    def test_names_and_contact_lines_are_covered(self):
        from PIL import Image
        gray, letter_file = (225, 225, 225), compare.FOLDERS["office"] / "preview" / "letter.png"
        for name, folder in compare.FOLDERS.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as t:
                doc, page, out = builder.parse((folder / "resume.md").read_text(encoding="utf-8")), folder / "preview" / "page-1.png", Path(t) / "one.png"
                rows = compare.text_rows(Image.open(page).convert("RGB"))
                compare.covered(page, out, doc)
                seen = [Image.open(out).getpixel((120, (top + bottom) // 2)) == gray for top, bottom in rows[:4]]
                self.assertEqual(seen, [True, False, True, False])          # name, headline, contact, the first heading
                compare.covered(page, out, {**doc, "contact": doc["contact"] * 6})          # it doesn't add up, so everything up there goes
                self.assertEqual([Image.open(out).getpixel((120, (top + bottom) // 2)) == gray for top, bottom in rows[:4]], [True, True, True, False])
        with tempfile.TemporaryDirectory() as t:
            rows = compare.text_rows(Image.open(letter_file).convert("RGB"))
            compare.covered(letter_file, Path(t) / "one.png", builder.parse((compare.FOLDERS["office"] / "resume.md").read_text(encoding="utf-8")), letter=True)
            seen = Image.open(Path(t) / "one.png")
            self.assertEqual([seen.getpixel((120, (top + bottom) // 2)) == gray for top, bottom in (rows[0], rows[1], rows[2], rows[-1])], [True, True, False, True])


class Verdict(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        self.folder = self.data / "resume"
        self.folder.mkdir()
        self.resume = self.data / "resume" / "resume.md"
        self.resume.write_text("# Ana Lopez\n" + "".join(f"- Cut and coloured hair for {n} clients on a normal day\n" for n in range(10)), encoding="utf-8")
        patch = mock.patch.dict("os.environ", {"JOBHUNT_DATA_DIR": str(self.data)})
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_letter_does_not_touch_the_result_of_the_resume(self):
        self.scores("one 4 4 4 4 4, two 4 4 4 4 4")
        self.folder = self.data / "cover-letters"
        self.folder.mkdir()
        code, said = self.scores("one 5 5 5 5 5, two 2 2 2 4 4", letter="acme.md")
        self.assertEqual((code, "DECISIONS.md" in said), (1, False))
        self.assertEqual(self.still_open(), (None, False))

    def still_open(self, name="Ana_Lopez_Resume"):
        return compare.still_open(self.data / "resume", self.resume, name)

    def scores(self, text, mine="two", letter="", round_=1):
        (self.folder / "comparison.json").write_text(json.dumps({"mine": mine, "with": "hands-on", "file": "Ana_Lopez_Resume", "letter": letter, "round": round_, "lines": compare.wording(self.resume)}), encoding="utf-8")
        with mock.patch("builtins.print") as said:
            try:
                compare.verdict(text, letter)
                code = 0
            except SystemExit as e:
                code = e.code
        return code, " ".join(str(c.args[0]) for c in said.call_args_list if c.args)

    def test_a_gap_sends_the_ai_back_to_the_user(self):
        code, said = self.scores("one 5 5 5 5 5, two 4 4 2 5 5")
        self.assertEqual(code, 1)
        self.assertRegex(said, r"proof +2  example 5 +GAP")
        self.assertIn("word for word", said)
        self.assertNotIn("Your own work", said)
        self.assertNotRegex(said, r"craft +4 +example 5 +GAP")          # one point less is a comparable bar
        self.assertIn("finished as it is", said)
        self.assertEqual(self.still_open()[1], True)          # the user's word can excuse it
        self.assertIn('"that is all"', said)
        said = self.scores("one 5 5 5 5 5, two 3 5 5 3 5")[1]
        self.assertIn("without the user", said)               # wording and order need no new facts
        self.assertNotIn("word for word", said)

    def test_a_page_that_holds_up_can_be_published(self):
        code, said = self.scores("One: craft 4, specific 5, proof 4, order 4, look 5. Two: craft 5, specific 5, proof 4, order 5, look 4", mine="one")
        self.assertEqual((code, "It holds up" in said, "word for word" in said), (0, True, False))
        self.assertEqual(self.still_open(), (None, False))
        self.assertIn("not compared", self.still_open("Ana_Lopez_Resume_Salon")[0])          # another version of the resume
        text = self.resume.read_text(encoding="utf-8")
        self.resume.write_text(text.replace("for 3 clients", "for about 3 clients"), encoding="utf-8")          # a correction by the user
        self.assertEqual(self.still_open(), (None, False))
        for other in (re.sub("Cut and coloured", "Washed, cut and coloured", text), "\n".join(text.splitlines()[:5])):       # another page, half a page
            self.resume.write_text(other, encoding="utf-8")
            self.assertIn("not compared", self.still_open()[0])

    def test_nobody_asks_again_when_the_user_is_done(self):
        (self.data / "DECISIONS.md").write_text(f'{dt.date.today()} | finished as it is, nothing more to add after the tick list: "thats all" | revisit when: a new job', encoding="utf-8")
        self.assertEqual(self.scores("one 5 5 5 5 5, two 4 3 2 4 4")[0], 0)            # only facts are missing
        code, said = self.scores("one 5 5 5 5 5, two 3 3 2 4 4")
        self.assertEqual((code, "Your own work" in said, "word for word" in said), (1, True, False))

    def test_scores_for_another_letter(self):
        self.folder = self.data / "cover-letters"
        self.folder.mkdir()
        self.scores("one 5 5 5 5 5, two 5 5 5 5 5", letter="b.md")
        with mock.patch("builtins.print") as said, self.assertRaises(SystemExit):
            compare.verdict("one 5 5 5 5 5, two 5 5 5 5 5", "a.md")
        self.assertIn("not compared yet", str(said.call_args))
        with mock.patch.object(sys, "argv", ["x", "--scores", "one 5 5 5 5 5, two 5 5 5 5 5", "--letter"]), mock.patch("builtins.print"), self.assertRaises(SystemExit):
            compare.main()          # without a file it must not count for the resume

    def test_a_letter_without_a_built_resume(self):          # they apply with their own resume, so the letter carries its own name
        self.resume.unlink()
        letter = self.data / "cover-letters" / "nestl\u00e9-44.md"
        letter.parent.mkdir()
        letter.write_text("# Ana L\u00f3pez\nBristol | ana@example.com\n\nDear Hiring Manager,\n\nYou need a stylist.\n", encoding="utf-8")
        fakes = mock.patch.multiple(builder, has_pillow=lambda: True, render_pages=lambda *a: ["page"]), mock.patch.object(compare, "one_picture", lambda pages: "picture")
        with fakes[0], fakes[1], mock.patch.object(compare, "covered") as covered, mock.patch("builtins.print") as said:
            with self.assertRaises(SystemExit):
                compare.compare("office", letter)
            self.assertIn("Build it first", str(said.call_args))
            (letter.parent / "Ana_Lopez_Cover_Letter_nestle_44.pdf").write_bytes(b"pdf")          # the name that the builder gives it
            compare.compare("office", letter)
        self.assertEqual(covered.call_args_list[0].args[2]["name"], "Ana L\u00f3pez")

    def test_a_second_resume_has_its_own_text(self):
        draft, other = self.folder / "draft", self.folder / "resume-salon.md"
        draft.mkdir()
        other.write_text("# Ana Lopez\n" + "".join(f"- Trained {n} new stylists in the salon every single year\n" for n in range(10)), encoding="utf-8")
        pdf = draft / "Ana_Lopez_Resume_Salon.pdf"
        pdf.write_bytes(b"pdf")
        pdf.with_suffix(".check").write_text(json.dumps({"text": str(other), "passed": True}), encoding="utf-8")
        with mock.patch.multiple(builder, has_pillow=lambda: True, render_pages=lambda *a: ["page"]), mock.patch.object(compare, "one_picture", lambda pages: "picture"), \
                mock.patch.object(compare, "covered"), mock.patch("builtins.print"):
            compare.compare("hands-on")
            compare.verdict("one 5 5 5 5 5, two 5 5 5 5 5")
        self.assertEqual(compare.still_open(self.folder, other, "Ana_Lopez_Resume_Salon"), (None, False))

    def test_scores_that_were_forgotten(self):
        self.scores("no scores in here")
        self.assertIn("never entered", self.still_open()[0])

    def test_what_counts_as_a_gap(self):
        self.assertEqual(self.scores("one 3 4 4 4 4, two 3 4 4 4 3")[0], 0)        # a strict critic
        self.assertEqual(self.scores("one 4 4 4 4 5, two 4 4 4 4 3")[0], 1)
        self.assertEqual(self.scores("one 2 2 2 2 2, two 2 2 2 2 2")[0], 1)        # two weak pages are not a pass

    def test_scores_that_can_not_be_read(self):
        self.assertEqual(self.scores("one 4/5, 4/5, 4/5, 5/5, 5/5, two 5/5, 5/5, 5/5, 5/5, 5/5", mine="one")[0], 0)
        self.assertEqual(compare.scores("Page one (1-5): 4 3 4 5 5. Page two (1 to 5): 5 5 5 4 4."), [[4, 3, 4, 5, 5], [5, 5, 5, 4, 4]])
        for text in ("the first one is better", "one 5 5 5, two 4 4 4", "one 9 9 9 9 9, two 8 8 8 8 8"):
            self.assertEqual((self.scores(text)[0], compare.scores(text)), (1, None), text)

    def test_the_brief_does_not_say_whose_page_it_is(self):
        words = (compare.BRIEF + str(compare.LETTER) + str(compare.POINTS)).lower()
        self.assertFalse([x for x in ("example", "draft", "benchmark", "user") if x in words])


if __name__ == "__main__":
    unittest.main()
