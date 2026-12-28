"""Tests for tools/compare.py and the example resumes it uses. No Word, no picture and no network needed."""
import datetime as dt
import io
import json
import os
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_resume as builder  # noqa: E402
import compare  # noqa: E402

BENCHMARKS = {name: folder for name, folder in compare.FOLDERS.items() if folder.parent.name == "benchmarks"}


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
        line = "Closed alone three evenings a week in 2026: fryer drained, cash counted, alarm set and the keys handed back"
        self.assertEqual(len(builder.copied([line, "Served about 90 orders on game days and counted the cash alone"], Path("resume.md"))), 1)
        self.assertEqual(builder.copied([line], compare.FOLDERS["first-job"] / "resume.md"), [])

    def test_every_figure_of_the_benchmarks_is_confirmed(self):
        """The same check as for a user: the headline, summary, scope lines, bullets and the letter, against the NUMBERS.md beside them."""
        for name, folder in BENCHMARKS.items():
            numbers, doc = (folder / "NUMBERS.md").read_text(encoding="utf-8"), builder.parse((folder / "resume.md").read_text(encoding="utf-8"))
            said = [doc["headline"], *(a for s in doc["sections"] for k, a, _ in s["items"] if k == "text"), *builder.rows_of(doc)[0]]
            letter = folder / "cover-letter.md"
            with self.subTest(name):
                self.assertEqual(builder.check_numbers(said, numbers, doc), [])
                if letter.exists():
                    body = re.split(r"\n\n|(?<=[.!?])\s", letter.read_text(encoding="utf-8").split("\n\n", 1)[1])
                    self.assertEqual(builder.check_numbers(body, numbers, doc, ("", "")), [])

    def test_the_benchmarks_are_different_people(self):
        """Every AI compares its draft with these pages, so a phrase or a pattern that they share ends up on everybody's resume."""
        orders, runs = [], {}
        for name, folder in BENCHMARKS.items():
            doc = builder.parse((folder / "resume.md").read_text(encoding="utf-8"))
            bullets, scope = builder.rows_of(doc)[0], [a for s in doc["sections"] if s["title"] != "Summary" for k, a, _ in s["items"] if k == "text"]
            summary = [a for s in doc["sections"] if s["title"] == "Summary" for k, a, _ in s["items"]]
            orders.append([s["title"] for s in doc["sections"]])
            words = [re.findall(r"[\w']+", x.lower()) for x in [doc["headline"], *summary, *bullets, *scope]]
            runs[name] = {" ".join(w[i:i + 4]) for w in words for i in range(len(w) - 3)}
            with self.subTest(name):
                self.assertEqual([x for x in [*bullets, *scope] if re.search(r"\b(?:I(?!-9)|my|me|we|our)\b", x)], [])
                self.assertEqual([x for x in scope if re.match(r"One of \d|.*\bReport(?:ed)? to\b", x)], [])
                self.assertEqual([x for x in bullets if re.search(r"\bchecklist", x, re.I)], [])
                measured = sum(bool(re.search(r"\d", builder.as_digits(x))) for x in bullets) / len(bullets)
                self.assertTrue(0.55 <= measured <= 0.8, f"{measured:.0%} of the lines have a figure. Real people measure some things and just do others")
        self.assertEqual(len({tuple(o) for o in orders}), len(orders))
        for a, b in (("first-job", "hands-on"), ("first-job", "new-field"), ("hands-on", "new-field")):
            self.assertEqual(runs[a] & runs[b], set(), f"{a} and {b}")

    def test_the_two_letters_are_different_people(self):
        """Only the greeting may be the same. A shared thank-you or closing sentence ends up in everybody's letter."""
        runs = []
        for name in ("office", "new-field"):
            body = (compare.FOLDERS[name] / "cover-letter.md").read_text(encoding="utf-8").split("\n\n", 1)[1]
            words = [re.findall(r"[\w']+", x.lower()) for x in re.split(r"\n\n|(?<=[.!?])\s", body)]
            runs.append({" ".join(w[i:i + 5]) for w in words for i in range(len(w) - 4)})
        self.assertEqual(runs[0] & runs[1], set())

    def test_no_source_is_left_over(self):
        """A row in NUMBERS.md whose figure is no longer on the page means that one of the two is out of date."""
        words = {"one": "1", "twice": "2"} | {w: str(n) for n, w in enumerate("two three four five six seven eight nine ten".split(), 2)}
        for name, folder in BENCHMARKS.items():
            text = re.sub(r"[a-z]+", lambda m: words.get(m[0], m[0]), "\n".join((folder / f).read_text(encoding="utf-8") for f in ("resume.md", "cover-letter.md") if (folder / f).exists()))
            said = set(re.findall(r"\d+(?:[.,]\d+)*", text))
            for row in re.findall(r"^\| ([^|]*\d[^|]*) \|", (folder / "NUMBERS.md").read_text(encoding="utf-8"), re.M):
                with self.subTest(name, row=row):
                    self.assertEqual([n for n in re.findall(r"\d+(?:[.,]\d+)*", row) if n not in said], [])

    def test_the_benchmarks_speak_like_their_country(self):
        british = r"\b(?:till|CV|rota|fortnight\w*|redundan\w+|stand-ins?|paid days off|kind regards|whilst|holiday pay|leavers?|head office|programmes?|organis\w+)\b"
        spelling = {"first-job": r"\b(?:neighborhood|honor|check|center|color)\b", "new-field": r"\b(?:neighbour\w*|honour\w*|cheque|centre|colour|labour)\b",
                    "hands-on": r"\b(?:neighborhood|honor|center|color|driver's license|license|resume|vacation|schedules?|associates?)\b"}
        for name, folder in BENCHMARKS.items():
            text = "\n".join(f.read_text(encoding="utf-8") for f in folder.glob("*.md") if f.name != "NUMBERS.md")
            with self.subTest(name):
                self.assertEqual(re.findall(spelling[name] + ("" if name == "hands-on" else "|" + british), text, re.I), [])

    def gray_rows(self, width, tops, doc, letter=False, sign=()):
        """A drawn page with a line of text at every top. -> which of them got covered"""
        from PIL import Image, ImageDraw
        page = Image.new("RGB", (width, 1300), "white")
        for top in tops:
            ImageDraw.Draw(page).rectangle((100, top, 500, top + 12), fill="black")
        with tempfile.TemporaryDirectory() as t:
            compare.covered(page, Path(t) / "one.png", doc, letter, sign)
            seen = Image.open(Path(t) / "one.png").convert("RGB")
            return [seen.getpixel((120, top + 6)) == (225, 225, 225) for top in tops]

    @unittest.skipUnless(builder.has_pillow(), "Pillow not installed")
    def test_a4_paper_keeps_the_headline(self):
        contact = "Leeds | 07700 900123 | ana.lopez@example.com"
        while builder.inches(contact, 10) < 7.16:          # one line on Letter paper, two on A4
            contact += "p"
        doc = {"contact": contact, "headline": "Stylist"}
        self.assertEqual(self.gray_rows(910, [50, 90, 110, 126, 190, 210], doc), [True, False, True, True, False, False])

    @unittest.skipUnless(builder.has_pillow(), "Pillow not installed")
    def test_a_long_signature_is_covered(self):
        doc = {"contact": "Bristol | ana@example.com", "headline": ""}
        sign = ["Ana Lopez", "07700 900123", "ana@example.com"]          # below "Kind regards,"
        tops = [50, 90, 150, 200, 250, 270, 290, 310]
        self.assertEqual(self.gray_rows(935, tops, doc, True, sign), [True, True, False, False, False, True, True, True])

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

    def scores(self, text, mine="two", letter="", round_=1, last=" Nothing gave it away"):
        (self.folder / "comparison.json").write_text(json.dumps({"mine": mine, "with": "hands-on", "file": "Ana_Lopez_Resume", "letter": letter, "round": round_, "lines": compare.wording(self.resume)}), encoding="utf-8")
        with mock.patch("builtins.print") as said:
            try:
                compare.verdict(text + last, letter)
                code = 0
            except SystemExit as e:
                code = e.code
        return code, " ".join(str(c.args[0]) for c in said.call_args_list if c.args)

    def built(self, name="Ana_Lopez_Resume", text=None, **note):
        """A draft as the builder leaves it: the PDF and the note of which text it came from."""
        pdf, text = self.folder / "draft" / f"{name}.pdf", text or self.resume
        pdf.parent.mkdir(exist_ok=True)
        pdf.write_bytes(b"pdf")
        pdf.with_suffix(".check").write_text(json.dumps({"text": str(text), "source": builder.fingerprint(text), "passed": True, **note}), encoding="utf-8")
        return pdf

    def run_compare(self, *args, pictures=True, pages=("page",)):
        """main() with pretended pictures. -> what it printed"""
        fakes = dict(has_pillow=lambda: pictures, render_pages=lambda *a: list(pages))
        with mock.patch.multiple(builder, **fakes), mock.patch.object(compare, "one_picture", lambda pages: "picture"), mock.patch.object(compare, "covered") as self.covered, \
                mock.patch.object(sys, "argv", ["x", *args]), mock.patch("builtins.print") as said:
            try:
                compare.main()
            except SystemExit:
                pass
        return " ".join(str(c.args[0]) for c in said.call_args_list if c.args)

    def a_letter(self, sign="Kind regards,\n\nAna Lopez\n"):
        letter = self.data / "cover-letters" / "acme.md"
        letter.parent.mkdir(exist_ok=True)
        letter.write_text(f"# Ana Lopez\nBristol | ana@example.com\n\nDear Hiring Manager,\n\nYou need a stylist who can start in May.\n\n{sign}", encoding="utf-8")
        (letter.parent / "Ana_Lopez_Cover_Letter_acme.pdf").write_bytes(b"pdf")
        return letter

    def test_a_letter_is_not_judged_by_how_full_the_page_is(self):
        said = self.run_compare("--with", "office", "--letter", str(self.a_letter()))
        self.assertIn("White space under a letter is normal", said)
        self.assertNotIn("down to the bottom", said)
        self.built()
        self.assertIn("down to the bottom", self.run_compare("--with", "office"))

    def test_another_resume_than_the_last_one_built(self):
        other = self.folder / "resume-salon.md"
        other.write_text(self.resume.read_text(encoding="utf-8").replace("Cut and", "Washed, cut and"), encoding="utf-8")
        os.utime(self.built("Ana_Lopez_Resume_Salon", other), (1, 1))          # built first
        self.built()
        self.run_compare("--with", "office", "--file", str(other))
        self.assertEqual(compare.load(self.folder / "comparison.json")["file"], "Ana_Lopez_Resume_Salon")
        self.run_compare("--with", "office")          # without it: the one built last
        self.assertEqual(compare.load(self.folder / "comparison.json")["file"], "Ana_Lopez_Resume")
        self.assertIn(f'--file "{other}"', compare.still_open(self.folder, other, "Ana_Lopez_Resume_Salon")[0])
        never = self.folder / "resume-shop.md"
        never.write_text("# Ana Lopez\n", encoding="utf-8")
        self.assertIn(f"build_resume.py {never.resolve()}", self.run_compare("--with", "office", "--file", str(never)))
        self.assertIn("--file needs", self.run_compare("--with", "office", "--file"))

    def test_the_text_says_what_is_newest_not_the_clock(self):
        self.built()
        os.utime(self.resume, (2e9, 2e9))          # saved again, or touched by a cloud folder: the same words
        self.assertIn("Give this brief", self.run_compare("--with", "office"))
        self.resume.write_text(self.resume.read_text(encoding="utf-8") + "- One more line that is not in the PDF at all\n", encoding="utf-8")
        os.utime(self.resume, (1, 1))          # an older file copied back
        self.assertIn("Build it first", self.run_compare("--with", "office"))

    def test_without_pictures_the_words_are_compared(self):
        self.resume.write_text("# Ana Lopez\nBristol | ana@example.com\nHeadline: Stylist\n\n## Experience\n- Cut and coloured hair for 12 clients on a normal day\n", encoding="utf-8")
        self.built()
        said = self.run_compare("--with", "office", pictures=False)
        self.assertIn("two text files", said)
        self.assertIn("pip install", said)
        self.assertNotIn("down to the bottom", said)
        key = compare.load(self.folder / "comparison.json")
        mine = (self.folder / "compare" / f"{key['mine']}.txt").read_text(encoding="utf-8")
        theirs = (self.folder / "compare" / f"{'two' if key['mine'] == 'one' else 'one'}.txt").read_text(encoding="utf-8")
        self.assertEqual(mine.split(), "Stylist ## Experience - Cut and coloured hair for 12 clients on a normal day".split())
        self.assertIn("## EXPERIENCE", theirs.upper())
        for gone in ("John Smith", "312-555", "example.com"):
            self.assertNotIn(gone, theirs)
        self.run_compare("--scores", "one 4 4 4 4 4, two 4 4 4 4 4 Nothing gave it away")
        self.assertEqual(self.still_open(), (None, False))
        self.assertIn("two text files", self.run_compare("--with", "office", pages=()))          # Pillow is there, but nothing that draws a PDF

    def test_without_pictures_a_letter_loses_its_signature(self):
        letter = self.a_letter("Kind regards,\nAna Lopez\n07700 900123\nana@example.com\n")
        self.run_compare("--with", "office", "--letter", str(letter), pictures=False)
        both = [(letter.parent / "compare" / f"{n}.txt").read_text(encoding="utf-8") for n in ("one", "two")]
        for text in both:
            self.assertRegex(text, r"Dear (?:Hiring Manager|\[employer\] Hiring Team),")
            self.assertRegex(text, r"(?m)^(?:Kind regards|Thank you),")
            for gone in ("Ana", "900123", "@", "John Smith"):
                self.assertNotIn(gone, text)

    def test_the_whole_signature_is_handed_to_the_cover(self):
        self.run_compare("--with", "office", "--letter", str(self.a_letter("Kind regards,\nAna Lopez\n07700 900123\n")))
        self.assertEqual(self.covered.call_args_list[0].args[4], ["Ana Lopez", "07700 900123"])

    def test_a_link_address_does_not_give_the_name_away(self):
        link = "[the booking page](https://ana-lopez.example/book)"
        self.resume.write_text(f"# Ana Lopez\nBristol\n\n## Projects\n- Built {link} for a salon of 6 chairs\n", encoding="utf-8")
        letter = self.a_letter(f"I built {link}.\n\nKind regards,\nAna Lopez\n")
        for file, is_letter in ((self.resume, False), (letter, True)):
            text = compare.words_only(file, {"name": "Ana Lopez", "headline": ""}, is_letter)
            self.assertIn("the booking page", text)
            self.assertNotIn("ana-lopez", text)

    def test_a_sentence_is_not_the_signature(self):
        for name, said in (("Ana Lopez", "I can start on 01.03.2027."), ("Ana Lopez", "I ran the salon floor in 2019-2024."),
                           ("Will Turner", "I will bring my portfolio to an interview."), ("May Chen", "I can start in May.")):
            self.assertEqual(compare.signature([said, "", "Thank you for reading.", "Kind regards,", name], name), 4, said)

    def test_where_a_signature_starts(self):
        body = ["You need a stylist. I am one, and I can start two weeks after a written offer.", "", "Kind regards,", ""]
        for sign in (["Ana Lopez"], ["Ana Lopez", "07700 900123", "Senior Stylist"], ["07700 900123", "Ana Lopez"], ["ana@example.com"], ["A.L."]):
            self.assertEqual(compare.signature(body + sign, "Ana Lopez"), 4, sign)

    def test_scores_next_to_the_words_one_and_two(self):
        for text in ("Page one has two weak lines. one 4 3 4 5 5, two 5 5 4 5 5",
                     "one: craft 4 (two small gaps), specific 3, proof 4, order 5, look 5. two: craft 5, specific 5 (one gap), proof 4, order 5, look 5",
                     "one 4 3 4 5 5 is the better of the two. two 5 5 4 5 5"):
            found = compare.scores(text)
            self.assertIsNotNone(found, text)
            self.assertEqual((found[0][0], found[0][3], found[1]), (4, 5, [5, 5, 4, 5, 5]), text)

    def test_a_gap_sends_the_ai_back_to_the_user(self):
        code, said = self.scores("one 5 5 4 5 5, two 4 5 3 5 5")
        self.assertEqual(code, 1)
        self.assertRegex(said, r"proof +3  example 4 +GAP")
        self.assertIn("word for word", said)
        self.assertNotIn("Your own work", said)
        self.assertNotRegex(said, r"craft +4 +example 5 +GAP")          # one point less on one or two points is a comparable bar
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
        self.assertEqual(self.scores("one 5 5 5 5 5, two 4 3 2 4 2")[0], 0)            # and so the page is short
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
            compare.verdict("one 5 5 5 5 5, two 5 5 5 5 5 Nothing gave it away")
        self.assertEqual(compare.still_open(self.folder, other, "Ana_Lopez_Resume_Salon"), (None, False))

    def test_scores_that_were_forgotten(self):
        self.scores("no scores in here")
        self.assertIn("never entered", self.still_open()[0])

    def test_what_counts_as_a_gap(self):
        self.assertEqual(self.scores("one 3 4 4 4 4, two 3 4 4 4 3")[0], 0)        # a strict critic
        self.assertEqual(self.scores("one 4 4 4 4 5, two 4 4 4 4 3")[0], 1)
        self.assertEqual(self.scores("one 2 2 2 2 2, two 2 2 2 2 2")[0], 1)        # two weak pages are not a pass

    def test_a_little_behind_on_everything_is_a_gap(self):
        code, said = self.scores("one 5 5 5 5 5, two 4 4 4 4 4")
        self.assertEqual(code, 1)
        for point in ("craft", "specific", "proof", "order"):          # the look is the builder's work, so there one point stays fine
            self.assertRegex(said, rf"{point} +4 +example 5 +GAP")
        self.assertIn("word for word", said)
        self.assertEqual(self.still_open()[1], True)
        self.assertEqual(self.scores("one 5 5 5 5 5, two 4 4 4 5 5")[0], 1)          # three points behind in all
        self.assertEqual(self.scores("one 5 5 5 5 5, two 4 4 5 5 4")[0], 0)          # two, and the look is the builder's

    def test_the_critic_has_to_say_that_nothing_gave_it_away(self):
        for last in ("", " Nothing.", " I recognised one of the towns.", " Nothing gave it away except the employer on page two.", " Nothing gave it away, but I know that school."):
            with self.subTest(last):
                code, said = self.scores("one 5 5 5 5 5, two 5 5 5 5 5", last=last)
                self.assertEqual(code, 1)
                self.assertIn("Nothing gave it away", said)
                self.assertIn("never entered", self.still_open()[0])
        self.assertEqual(self.scores("one 5 5 5 5 5, two 5 5 5 5 5", last="\nNothing gave it away.")[0], 0)
        self.built()
        said = self.run_compare("--with", "office")
        self.assertIn("write exactly this line: Nothing gave it away", said)
        self.assertIn("<its first line> <its last line>", said)
        self.assertIn("employers, schools and towns can still be read", said)          # what a picture still shows

    def test_without_pictures_nothing_says_who_is_who(self):
        self.resume.write_text("# Ana Lopez\nBristol, England | 07700 900123 | ana@example.com\nHeadline: Stylist at Fernhollow Salons\n\n## Summary\nAna has cut hair in Bristol and Bath.\n\n"
                               "## Experience\n### Stylist | 2019 to Present\n**Fernhollow Salons** | Bath, England\n- Trained 3 juniors for the Fernhollow group, two of them from Ashgrove College\n"
                               "### Junior, Willow Rooms, Wells | 2017 to 2019\n- Washed hair at Willow Rooms\n\n## Education\n### Diploma | 2017\n**Marlbrook Institute** | Wells\n\n"
                               "## Certifications\n### Colour Certificate | 2018\n**Goldwell**\n", encoding="utf-8")
        self.built()
        self.run_compare("--with", "office", pictures=False)
        key = compare.load(self.folder / "comparison.json")
        mine, theirs = ((self.folder / "compare" / f"{side}.txt").read_text(encoding="utf-8") for side in (key["mine"], "two" if key["mine"] == "one" else "one"))
        for gone in ("Ana", "Lopez", "Bristol", "Bath", "Wells", "England", "Fernhollow", "Willow", "Marlbrook", "Ashgrove"):
            self.assertNotIn(gone, mine)
        for kept in ("[name] has cut hair in [town]", "Stylist at [employer]", "**", "[school]", "Goldwell", "Trained 3 juniors"):
            if kept != "**":
                self.assertIn(kept, mine)
        for gone in ("John Smith", "Lakeshore", "Westbrook", "Bramblewood", "Chicago"):          # the other side too
            self.assertNotIn(gone, theirs)
        self.assertIn("[employer]", theirs)
        self.assertIn("[school]", theirs)

    def test_without_pictures_a_letter_does_not_name_the_employers(self):
        self.resume.write_text("# Ana Lopez\nBristol\n\n## Experience\n### Stylist | 2019 to Present\n**Fernhollow Salons** | Bath\n- Cut hair\n", encoding="utf-8")
        letter = self.a_letter("I run the floor at Fernhollow in Bath and I live in Clifton Down. Acme needs that.\n\nKind regards,\nAna Lopez\n")
        self.run_compare("--with", "office", "--letter", str(letter), pictures=False)
        both = " ".join((letter.parent / "compare" / f"{n}.txt").read_text(encoding="utf-8") for n in ("one", "two"))
        for gone in ("Fernhollow", "Bath", "Clifton", "Acme", "Northwind", "Chicago", "Logan Square"):
            self.assertNotIn(gone, both)
        self.assertIn("I run the floor at [employer] in [town]", both)

    def test_scores_that_can_not_be_read(self):
        self.assertEqual(self.scores("one 4/5, 4/5, 5/5, 5/5, 5/5, two 5/5, 5/5, 5/5, 5/5, 5/5", mine="one")[0], 0)
        self.assertEqual(compare.scores("Page one (1-5): 4 3 4 5 5. Page two (1 to 5): 5 5 5 4 4."), [[4, 3, 4, 5, 5], [5, 5, 5, 4, 4]])
        for text in ("the first one is better", "one 5 5 5, two 4 4 4", "one 9 9 9 9 9, two 8 8 8 8 8"):
            self.assertEqual((self.scores(text)[0], compare.scores(text)), (1, None), text)

    def test_an_option_that_is_not_known_says_so(self):
        """A typo in --letter used to compare the resume instead, without a word."""
        self.built()
        with mock.patch.object(sys, "stderr", io.StringIO()) as errors:
            said = self.run_compare("--with", "office", "--leter", "acme.md")
        self.assertNotIn("Give this brief", said)
        self.assertIn("--leter", errors.getvalue())
        self.assertIn("Two times five scores", self.scores_typed("--scores"))
        self.assertIn("python tools/compare.py --with office", self.run_compare("--help"))

    def scores_typed(self, *args):
        (self.folder / "comparison.json").write_text(json.dumps({"mine": "one", "with": "office", "letter": "", "round": 1}), encoding="utf-8")
        return self.run_compare(*args)

    def test_the_commands_of_the_guides_are_understood(self):
        """Every command of the two tools that a guide shows, word for word, with something typed for each <placeholder>."""
        parsers = {"build_resume.py": builder.build_parser(), "compare.py": compare.build_parser()}
        found = []
        for file in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "examples").rglob("*.md")]:
            for code in re.findall(r"`([^`\n]+)`", file.read_text(encoding="utf-8")):
                for script, rest in re.findall(r"tools/(build_resume\.py|compare\.py)(.*)", code):
                    with self.subTest(f"{file.name}: {code}"):
                        parsers[script].parse_args(shlex.split(re.sub(r"<[^>]*>", "x", rest)))
                    found.append(script)
        self.assertTrue(found.count("build_resume.py") > 5 and found.count("compare.py") > 1, found)

    def test_the_brief_does_not_say_whose_page_it_is(self):
        words = (compare.BRIEF + str(compare.LETTER) + str(compare.POINTS) + str(compare.SHOWN) + str(compare.WORDS)).lower()
        self.assertFalse([x for x in ("example", "draft", "benchmark", "user") if x in words])


if __name__ == "__main__":
    unittest.main()
