import hashlib
import sys
import tempfile
import tracemalloc
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_resume  # noqa: E402

JOHN = ROOT / "examples" / "john-smith"


def row(figure, confirmed="2027-01-17", status="measured", meaning="what it counts"):
    return f"| {figure} | {meaning} | {status} | notes | {confirmed} | 2027-01-20 |"


def check(line, *rows, head="| Figure | Meaning | Status | Source | Confirmed by user | Locked on |"):
    return build_resume.check_numbers([line], "\n".join([head, "|---|---|---|---|---|---|", *rows]))


class Confirmed(unittest.TestCase):
    def test_only_a_yes_confirms_a_figure(self):
        for said in ("no, checked 2026-12-15", "No", "not yet", "not yet (asked 2026-12-15)", "open", "open since 2026-12-15", "?", "", "yes?", "2026-12-15?",
                     "not confirmed", "unconfirmed", "asked 2026-12-15", "pending 2026-12-15", "2026-12-15: wrong", "2026-12-15, rejected", "not ok", "to be confirmed",
                     "yes, but not this one", "he doesn't know", "incorrect", "2026-12-15: to confirm", "2026-12-15, change to 25",
                     "2027-01-17: incorrect", "2027-01-17: false", "2027-01-17: disputed", "2027-01-17: declined", "2027-01-17: withdrawn",
                     "\u274c 2027-01-17", "\u2717 2027-01-17", "\u2718 2027-01-17", "haven\u2019t checked", "haven't checked", "n/a", "confirmed by nobody", "2026-02-30"):
            with self.subTest(said):
                self.assertIn("not confirmed", "; ".join(check("Raised sales by 30%.", row("30%", said))))
        for said in ("yes", "Yes", "**yes**", "ok", "OK, 2027-01-17", "okay", "confirmed", "Confirmed by John 2027-01-17", "2027-01-17", "2027-01-17 (by phone)",
                     "yes (2027-01-17)", "approved", "correct", "right", "Yes, confirmed by user", "yes, 2026-12-15 (in person)", "\u2713", "\u2705 2027-01-17"):
            with self.subTest(said):
                self.assertEqual(check("Raised sales by 30%.", row("30%", said)), [])

    def test_without_the_column_nothing_is_confirmed(self):
        old = "| Figure | Meaning | Status | Source | Locked on |"
        self.assertIn("not confirmed", check("Led 30 people.", "| 30 | people | measured | notes | 2027-01-20 |", head=old)[0])
        self.assertIn("Confirmed by user", check("Led 30 people.", "| 30 | people | measured | notes | 2027-01-20 |", head=old)[0])
        self.assertEqual(check("Led 30 people.", "| 30 | yes |", head="| Figure | Confirmed |"), [])


class Units(unittest.TestCase):
    def test_a_percentage_needs_a_percentage(self):
        for line in ("Raised sales by 30%.", "Raised sales by 30 percent.", "Raised sales by 30 per cent."):
            with self.subTest(line):
                self.assertIn("percentage", "; ".join(check(line, row("30 tickets a week"))))
                self.assertIn("not confirmed", "; ".join(check(line, row("30 tickets a week"), row("30%", "no"))))
                self.assertEqual(check(line, row("30%")), [])

    def test_money_needs_money(self):
        for line, figure in (("Saved $30 a week.", "$30"), ("Saved \u20ac30 a week.", "30 EUR"), ("Ran a budget of \u00a330k.", "\u00a330k a year"), ("Saved $30 a week.", "30 dollars")):
            with self.subTest(line):
                self.assertIn("money", "; ".join(check(line, row("30 items"))))
                self.assertIn("money", "; ".join(check(line, row("30 per day"))))
                self.assertEqual(check(line, row(figure)), [])

    def test_an_honest_line_passes_however_it_is_written(self):
        for line, *figures in (("Cut denials from 11 to 4%.", "11% to 4%"), ("Cut denials from 11% to 4%.", "11 to 4 percent"), ("Grew orders 30-40%.", "30 to 40%"),
                               ("Cut unpaid claims from $52,000 to 17,000.", "$52,000 to $17,000"), ("Saved \u20ac15 a day, up from 10.", "10 to 15 EUR"),
                               ("Gave $5,000 to 3 charities.", "$5,000", "3 charities"), ("Trained 12 to 100% pass rate.", "12 people", "100%"),
                               ("Saved 30 CHF a week.", "CHF 30"), ("Allocated 30 per centre across the region.", "30 kits"), ("Lifted 50 pounds all day.", "50 pounds"), ("Handled 1,100 calls a day.", "1,100 calls")):
            with self.subTest(line):
                self.assertEqual(check(line, *map(row, figures)), [])

    def test_found_money_was_never_saved(self):
        found = row("$50,000", status="identified (not realized)")
        for line in ("Delivered savings of about $50,000.", "Saved an estimated $50,000.", "Cut costs by up to $50,000."):
            with self.subTest(line):
                self.assertIn("identified or potential", "; ".join(check(line, found)))
        for line in ("Identified $50,000 in potential savings.", "Found about $50,000 in possible double charges.", "Proposed a change that could save $50,000.",
                     "Delivered an audit that identified $50,000 in savings.", "Recommended changes worth about $50,000."):
            with self.subTest(line):
                self.assertEqual(check(line, found), [])
        self.assertEqual(check("Saving about 4 hours a week.", row("4 hours", status="estimated")), [])
        self.assertIn("is an estimate", check("Saving 4 hours a week.", row("4 hours", status="estimated"))[0])


class TheExample(unittest.TestCase):
    def test_every_figure_of_the_example_still_passes(self):
        numbers = (JOHN / "NUMBERS.md").read_text(encoding="utf-8")
        for figures, cells in build_resume.locked_figures(numbers):
            if "interview only" not in " ".join(cells.values()).lower():
                line = "About " + cells["figure"].partition(": ")[2] + "."
                with self.subTest(line):
                    self.assertEqual(build_resume.check_numbers([line], numbers), [])
        doc = build_resume.parse((JOHN / "resume.md").read_text(encoding="utf-8"))
        lines = [f"{a} {b}" for s in doc["sections"] for _, a, b in s["items"] if s["title"] != "Education" and not s["title"].startswith("Cert")]
        self.assertEqual(build_resume.check_numbers(lines, numbers), [])
        letter = (JOHN / "cover-letter.md").read_text(encoding="utf-8").split("Dear", 1)[1]
        self.assertEqual(build_resume.check_numbers([x for x in letter.splitlines() if "(req " not in x], numbers), [])       # the ad's number is no figure


def word_file(path, body, **parts):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")
        for name, text in parts.items():
            z.writestr(name.replace("__", "/") + ("" if name.endswith("bin") else ".xml"), text.replace("<w:comments>", f"<w:comments {w}>"))


def run(text):
    return f"<w:r><w:t>{text}</w:t></w:r>"


class WordFile(unittest.TestCase):
    def looked(self, path, code):
        with mock.patch.object(sys, "argv", ["x", "--check-docx", str(path)]), mock.patch("builtins.print") as said:
            try:
                build_resume.main()
                got = 0
            except SystemExit as e:
                got = e.code
        text = "\n".join(str(c.args[0]) for c in said.call_args_list if c.args)
        self.assertEqual(got, code, text)
        return text

    def test_what_an_employer_could_find_is_named(self):
        body = ("<w:p>" + run("Ana Lopez")
                + '<w:del w:author="Boss"><w:r><w:delText>12 Home Road, wants 40,000</w:delText></w:r></w:del>'
                + f'<w:ins w:author="Boss">{run("Seeking work")}</w:ins>'
                + "<w:r><w:rPr><w:vanish/></w:rPr><w:t>let go in May</w:t></w:r>"
                + '<w:r><w:rPr><w:vanish w:val="0"/></w:rPr><w:t>shown</w:t></w:r></w:p>')
        core = ('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                "<dc:creator>Ana Lopez</dc:creator><cp:lastModifiedBy>Pat Boss</cp:lastModifiedBy></cp:coreProperties>")
        app = '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Company>Old Employer Ltd</Company></Properties>'
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            word_file(file, body, word__comments="<w:comments><w:comment><w:p>" + run("Why was she dismissed?") + "</w:p></w:comment></w:comments>",
                      word__embeddings__oleObject1__bin="x", docProps__core=core, docProps__app=app,
                      docProps__custom='<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"><property name="Label"/></Properties>')
            before = hashlib.sha256(file.read_bytes()).hexdigest()
            said = self.looked(file, 1)
            self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), before)
            self.assertEqual([f.name for f in Path(t).iterdir()], ["Ana_Resume.docx"])
        for words in ("1 comment", "Why was she dismissed?", "tracked change", "12 Home Road", "hidden text", "let go in May", "1 file packed inside", "Pat Boss", "Old Employer Ltd", "1 more that a program added"):
            self.assertIn(words, said)
        self.assertNotIn("shown", said)

    def test_text_hidden_by_the_documents_defaults_is_named(self):
        styles = ('<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:vanish/></w:rPr></w:rPrDefault>'
                  "</w:docDefaults></w:styles>")
        shown = '<w:r><w:rPr><w:vanish w:val="0"/></w:rPr><w:t>seen</w:t></w:r>'
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            word_file(file, "<w:p>" + shown + "</w:p><w:p>" + run("private note") + "</w:p>", word__styles=styles)
            said = self.looked(file, 1)
        self.assertIn("private note", said)
        self.assertNotIn("seen", said)

    def test_text_hidden_by_a_style_is_named(self):
        style = lambda name, rpr="", more="": f'<w:style w:type="character" w:styleId="{name}">{more}<w:rPr>{rpr}</w:rPr></w:style>'
        styles = ('<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' + style("Secret", "<w:vanish/>")
                  + style("Child", more='<w:basedOn w:val="Secret"/>') + style("Back", '<w:vanish w:val="0"/>', '<w:basedOn w:val="Secret"/>')
                  + style("Note", "<w:vanish/>") + style("Box", "<w:vanish/>") + style("Unused", "<w:vanish/>") + style("Plain") + "</w:styles>")
        styled = lambda name, text, more="": f'<w:r><w:rPr><w:rStyle w:val="{name}"/>{more}</w:rPr><w:t>{text}</w:t></w:r>'
        body = ("<w:p>" + styled("Secret", "wants 40,000") + styled("Plain", "seen one") + styled("Back", "seen two")
                + styled("Secret", "seen three", '<w:vanish w:val="0"/>') + "</w:p><w:p>" + styled("Child", "left in May") + "</w:p>"
                + '<w:p><w:pPr><w:pStyle w:val="Note"/></w:pPr>' + run("call my old boss") + "</w:p>"
                + '<w:tbl><w:tblPr><w:tblStyle w:val="Box"/></w:tblPr><w:tr><w:tc><w:p>' + run("home address") + "</w:p></w:tc></w:tr></w:tbl>")
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            word_file(file, body, word__styles=styles)
            found = "; ".join(build_resume.word_leftovers(file)[0])
            self.assertEqual(found, "hidden text, 'wants 40,000', 'left in May', 'call my old boss'")
            word_file(file, '<w:tbl><w:tblPr><w:tblStyle w:val="Box"/></w:tblPr><w:tr><w:tc><w:p>' + run("home address") + "</w:p></w:tc></w:tr></w:tbl>", word__styles=styles)
            self.assertIn("home address", self.looked(file, 1))
            word_file(file, "<w:p>" + run("Ana Lopez") + "</w:p>", word__styles=styles)
            self.looked(file, 0)

    def test_a_small_file_that_unpacks_to_a_huge_one_is_not_opened_up(self):
        w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        part = lambda tag, megabytes: f"<w:{tag} {w}>" + " " * (megabytes * 1024 * 1024) + f"</w:{tag}>"
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"

            def packed(**parts):
                with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr("word/document.xml", parts.pop("document", part("document", 0)))
                    for name, text in parts.items():
                        z.writestr(f"word/{name}.xml", text)
            packed(document=part("document", 11))
            self.assertLess(file.stat().st_size, 100_000)
            self.assertIn("more than 10 MB", self.looked(file, 1))
            packed(styles=part("styles", 11))
            self.assertIn("more than 10 MB", self.looked(file, 1))
            packed(**{f"header{n}": part("hdr", 9) for n in range(4)})          # each one is small enough, all of them are not
            self.assertIn("more than 10 MB", self.looked(file, 1))
            packed(document=part("document", 9))          # a very big file of an honest kind is still read
            self.looked(file, 0)
            with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z, z.open("word/document.xml", "w") as f:
                for _ in range(100):
                    f.write(b" " * (1024 * 1024))
            tracemalloc.start()
            try:
                self.looked(file, 1)
                self.assertLess(tracemalloc.get_traced_memory()[1], 60 * 1024 * 1024)          # not all 100 MB were unpacked
            finally:
                tracemalloc.stop()

    def test_a_part_that_is_packed_in_another_way_is_not_unpacked(self):
        """Python before 3.13 unpacks all of a bzip2 or LZMA part at once, however little is asked for. Word writes neither."""
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "Ana_Resume.docx"
            for method in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
                with self.subTest(method):
                    with zipfile.ZipFile(file, "w", method) as z:
                        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
                    self.assertIn("could not be looked into", self.looked(file, 1))
            with zipfile.ZipFile(file, "w", zipfile.ZIP_STORED) as z:
                z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
            self.looked(file, 0)

    def test_a_clean_file_and_a_file_that_is_no_word_file(self):
        for file in (JOHN / "John_Smith_Resume.docx", ROOT / "templates" / "resume" / "Resume-Template.docx"):
            self.assertIn("No comments, tracked changes, hidden text or files inside", self.looked(file, 0))
        with tempfile.TemporaryDirectory() as t:
            other = Path(t) / "old.doc"
            other.write_bytes(b"\xd0\xcf\x11\xe0 an old Word file")
            self.assertIn("could not be looked into", self.looked(other, 1))
            self.assertIn("--check-docx needs", self.looked(Path(t) / "gone.docx", 1))


if __name__ == "__main__":
    unittest.main()
