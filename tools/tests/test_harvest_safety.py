"""The odd cases of tools/harvest.py: links, files that are only in the cloud, big or broken files, long names."""
import json
import os
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
import unittest.mock
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import harvest  # noqa: E402


def link_folder(target, link):
    """A junction on Windows (it needs no special rights), a symlink elsewhere."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(str(target), str(link), target_is_directory=True)


def write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.src = self.tmp / "docs"
        self.src.mkdir()
        self.dest = self.tmp / "out"
        env = unittest.mock.patch.dict(os.environ, {"JOBHUNT_DATA_DIR": str(self.tmp / "data")})
        env.start()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(env.stop)

    def names(self, result):
        return sorted(Path(c["path"]).name for c in result["candidates"])

    def scan(self, *roots):
        return harvest.scan(roots or [self.src], quiet=True)


class LinkTests(Base):
    def setUp(self):
        super().setUp()
        self.work = self.tmp / "OneDrive - Acme"
        write(self.work / "Documents" / "resume work.txt")
        self.elsewhere = self.tmp / "elsewhere"
        write(self.elsewhere / "resume elsewhere.txt", "two")

    def test_a_linked_folder_that_leads_out_is_not_followed(self):
        link_folder(self.work, self.src / "work")
        link_folder(self.elsewhere, self.src / "other")
        res = self.scan()
        self.assertEqual(self.names(res), [])
        text = harvest.write_listing(res, self.dest)
        self.assertIn("2 links that lead somewhere else were not followed", text)
        self.assertIn(str(self.src / "work"), text)

    def test_the_cloud_folder_of_a_mac_can_be_a_link_that_leads_out(self):
        (self.src / "Library").mkdir()
        link_folder(self.elsewhere, self.src / "Library" / "CloudStorage")
        self.assertEqual(self.names(self.scan()), [])

    def test_a_linked_file_that_leads_out_is_not_followed(self):
        try:
            os.symlink(str(self.work / "Documents" / "resume work.txt"), str(self.src / "resume.txt"))
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted on this machine")
        self.assertEqual(self.names(self.scan()), [])

    def test_links_between_searched_folders_still_work(self):
        link_folder(self.elsewhere, self.src / "other")
        self.assertEqual(self.names(self.scan(self.src, self.elsewhere)), ["resume elsewhere.txt"])

    def test_a_link_into_work_storage_inside_a_searched_folder(self):
        link_folder(self.work, self.src / "shortcut")
        res = self.scan(self.tmp)
        self.assertNotIn(str(self.src / "shortcut" / "Documents" / "resume work.txt"), [c["path"] for c in res["candidates"]])
        self.assertIn(str(self.src / "shortcut"), res["links"])

    def test_a_folder_the_user_chose_may_be_a_link_or_work_storage(self):
        link_folder(self.work, self.src / "shortcut")
        self.assertEqual(self.names(self.scan(self.src / "shortcut")), ["resume work.txt"])
        self.assertEqual(self.names(self.scan(self.work)), ["resume work.txt"])

    def test_a_default_folder_that_is_a_link_into_work_storage(self):
        home = self.tmp / "home"
        home.mkdir()
        link_folder(self.work / "Documents", home / "Documents")
        with unittest.mock.patch.object(harvest, "HOME", home), unittest.mock.patch.object(harvest, "windows_known_folders", lambda: []), \
                unittest.mock.patch.dict(os.environ, {"OneDrive": "", "OneDriveConsumer": ""}):
            self.assertNotIn(home / "Documents", [p for p, _ in harvest.discover_roots()])
            self.assertIn(home / "Documents", [p for p, _ in harvest.discover_roots([str(home / "Documents")])])

    def test_a_default_folder_that_cannot_be_reached_is_left_out(self):
        home = self.tmp / "home"
        (home / "Documents").mkdir(parents=True)
        (home / "Downloads").mkdir()
        real = os.path.realpath

        def realpath(path, **kw):
            if str(path).endswith("Documents"):
                raise OSError("the network cannot be reached")
            return real(path, **kw)

        with unittest.mock.patch.object(harvest, "HOME", home), unittest.mock.patch.object(harvest, "windows_known_folders", lambda: []), \
                unittest.mock.patch.dict(os.environ, {"OneDrive": "", "OneDriveConsumer": ""}), \
                unittest.mock.patch.object(harvest.os.path, "realpath", realpath):
            self.assertEqual([p for p, _ in harvest.discover_roots()], [home / "Downloads"])

    def test_a_pages_folder_with_a_link_in_it_is_not_taken(self):
        bundle = self.src / "Old Resume.pages"
        write(bundle / "Data" / "index.xml")
        link_folder(self.elsewhere, bundle / "Data" / "more")          # on Windows a junction, which is not a "link" to islink
        with unittest.mock.patch.object(harvest, "sha_of", lambda p: self.fail(f"opened {p}")):
            res = self.scan()
        self.assertEqual(self.names(res), [])
        self.assertIn(f"{bundle} (a link inside)", harvest.write_listing(res, self.dest))

    def test_a_link_put_into_a_pages_folder_after_the_list_is_not_followed(self):
        bundle = self.src / "Old Resume.pages"
        write(bundle / "index.xml")
        harvest.write_listing(self.scan(), self.dest)
        link_folder(self.elsewhere, bundle / "more")
        copied, skipped = harvest.copy_from_manifest(self.dest, copy_all=True)
        self.assertEqual((copied, len(skipped)), ([], 1))
        self.assertIn("link inside", skipped[0][1])
        self.assertEqual(list(self.dest.glob("2*")), [])


class OwnFolderTests(Base):
    def test_a_persons_own_copies_are_still_searched(self):
        names = ("Old Dropbox", "From Dropbox", "Backup of Dropbox", "My Dropbox", "OneDrive - Copy", "OneDrive - Backup 2019", "OneDrive - Personal")
        for n, name in enumerate(names):
            write(self.src / name / f"resume {n}.txt", f"page {n}")
        self.assertEqual(sorted(Path(c["path"]).name for c in self.scan()["candidates"]), [f"resume {n}.txt" for n in range(len(names))])
        for name in ("Acme Dropbox", "OneDrive - Copyright Partners", "OneDrive - Oldham Council", "Shared drives", "Dropbox (Acme)"):
            self.assertTrue(harvest.is_work_storage(self.src / name), name)


class WorkFolderTests(Base):
    """An employer's folder stays closed at every depth, unless the person named it."""
    def setUp(self):
        super().setUp()
        self.one = self.src / "OneDrive - Acme"
        write(self.one / "resume one.txt", "one")
        self.box = self.src / "old" / "Dropbox (Acme)"
        write(self.box / "deep" / "resume box.txt", "two")
        write(self.src / "old" / "Shared drives" / "resume shared.txt", "three")
        write(self.src / "old" / "OneDrive - Personal" / "resume mine.txt", "four")

    def test_it_is_left_out_at_every_depth_and_named(self):
        res = self.scan()
        self.assertEqual(self.names(res), ["resume mine.txt"])
        text = harvest.write_listing(res, self.dest)
        self.assertIn("3 folders that look like an employer's, or a copy of one, were left out", text)
        self.assertIn(str(self.box), text)

    def test_the_old_personal_folder_of_dropbox_is_searched(self):
        write(self.src / "old" / "My Dropbox" / "resume early.txt", "five")
        self.assertEqual(self.names(self.scan()), ["resume early.txt", "resume mine.txt"])

    def test_a_proof_document_in_it_is_not_listed(self):
        write(self.one / "Diploma.pdf", "five")
        self.assertEqual(self.names(harvest.scan([self.src], quiet=True, evidence=True)), [])

    def test_the_one_the_user_named_is_searched(self):
        res = self.scan(self.src, self.one, self.box)
        self.assertEqual(self.names(res), ["resume box.txt", "resume mine.txt", "resume one.txt"])
        text = harvest.write_listing(res, self.dest)
        self.assertIn("1 folders that look like an employer's, or a copy of one, were left out", text)
        self.assertNotIn(f"- {self.box}", text)


class CloudTests(Base):
    def only_in_the_cloud(self, *files):
        """Windows lets a test set the real mark. Elsewhere the check is replaced."""
        if os.name == "nt":
            import ctypes
            for f in files:
                self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(str(f), 0x1000))
        else:
            sizes = {f.stat().st_size for f in files}
            p = unittest.mock.patch.object(harvest, "cloud_only", lambda st: st.st_size in sizes)
            p.start()
            self.addCleanup(p.stop)

    def test_the_marks_of_a_cloud_file(self):
        st = unittest.mock.Mock
        for mark in (0x400000, 0x40000, 0x1000):
            self.assertTrue(harvest.cloud_only(st(st_file_attributes=mark, st_flags=0)), mark)
        self.assertTrue(harvest.cloud_only(st(st_file_attributes=0, st_flags=0x40000000)))     # a Mac
        self.assertFalse(harvest.cloud_only(st(st_file_attributes=0x20, st_flags=0)))
        self.assertFalse(harvest.cloud_only((self.src).stat()))

    def test_listing_opens_no_cloud_file_and_copying_a_picked_one_works(self):
        named = write(self.src / "resume.txt", "one")
        unclear = write(self.src / "untitled.rtf", "Experience and Education, a longer text")
        bundle = self.src / "CV.pages"
        inner = write(bundle / "index.xml", "the pages inside a bundle, longer than the rest of them all")
        self.only_in_the_cloud(named, unclear, inner)
        no = lambda p: self.fail(f"opened {p}")
        with unittest.mock.patch.object(harvest, "sha_of", no), unittest.mock.patch.object(harvest, "read_content", no):
            res = self.scan()
        self.assertEqual(self.names(res), ["CV.pages", "resume.txt"])
        text = harvest.write_listing(res, self.dest)
        self.assertIn("3 files are only in the cloud", text)
        self.assertIn("Always keep on this device", text)
        copied, skipped = harvest.copy_from_manifest(self.dest, copy_all=True)
        self.assertEqual((len(copied), len(skipped)), (2, 0))
        self.assertTrue(all(len(c["sha256"]) == 64 for c, _ in copied))


class ReadingTests(Base):
    def test_pdftotext_gets_utf8_and_a_file_name_that_is_not_an_option(self):
        code = ("import sys\nif sys.argv[-3] == '--':\n"
                "    sys.stdout.buffer.write('\\u0141\\u00f3d\\u017a Experience Education'.encode('utf-8'))\n")
        self.assertEqual(self.run_as_pdftotext(code), "\u0141\u00f3d\u017a Experience Education")

    def run_as_pdftotext(self, code):
        """read_content on a PDF, with a Python script in the place of pdftotext."""
        fake = write(self.tmp / "fake.py", code)
        pdf = write(self.src / "a.pdf", "%PDF")
        real = subprocess.Popen
        with unittest.mock.patch.object(harvest.shutil, "which", lambda name: name), \
                unittest.mock.patch.object(harvest.subprocess, "Popen", lambda cmd, **kw: real([sys.executable, str(fake), *cmd[1:]], **kw)):
            return harvest.read_content(pdf)

    def test_only_the_start_of_what_pdftotext_prints_is_kept(self):
        code = "import sys\nfor n in range(64):\n    sys.stdout.buffer.write(b'Experience Education ' * 50000)\n"
        tracemalloc.start()
        try:
            text = self.run_as_pdftotext(code)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual((len(text), text[:20]), (6000, "Experience Education"))
        self.assertLess(peak, 5 << 20)

    def test_a_pdftotext_that_hangs_is_stopped(self):
        start = time.monotonic()
        with unittest.mock.patch.object(harvest, "PDFTOTEXT_SECONDS", 1):
            self.assertIsNone(self.run_as_pdftotext("import time\ntime.sleep(60)\n"))
        self.assertLess(time.monotonic() - start, 30)

    def test_a_docx_that_unpacks_to_a_lot_is_read_only_in_part(self):
        f = self.src / "big.docx"
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", "<w:t>Experience Education</w:t>" + "<" * (64 << 20))
        tracemalloc.start()
        try:
            text = harvest.read_content(f)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertIn("Experience Education", text)
        self.assertLess(peak, 40 << 20)

    def test_a_docx_packed_in_a_way_word_does_not_use_is_not_unpacked(self):
        f = self.src / "odd.docx"
        with zipfile.ZipFile(f, "w", zipfile.ZIP_BZIP2) as z:
            z.writestr("word/document.xml", "<w:t>Experience Education</w:t>")
        self.assertEqual(harvest.read_content(f), "")

    def test_an_rtf_with_text_before_the_first_paragraph_mark(self):
        write(self.src / "untitled.rtf", "{\\rtf1\\ansi{\\fonttbl{\\f0 Arial;}}\\f0 Work Experience\\par Baker, 2019\\par "
                                         "Education\\par \\pard\\qr page 1\\par}")
        self.assertEqual(self.names(self.scan()), ["untitled.rtf"])

    def test_an_rtf_with_a_long_header_and_a_picture(self):
        fonts = "{\\fonttbl" + "{\\f0\\froman\\fcharset0 Times New Roman;}" * 1000 + "}"
        picture = "{\\pict\\pngblip\n" + ("89ab" * 32 + "\n") * 2000 + "}"
        write(self.src / "untitled.rtf", "{\\rtf1\\ansi" + fonts + "\\pard " + picture + "\\par Work Experience\\par Education\\par}")
        self.assertEqual(self.names(self.scan()), ["untitled.rtf"])

    def test_skipped_folders_however_they_are_written(self):
        write(self.src / "$Recycle.Bin" / "resume deleted.txt", "one")
        write(self.src / "Node_Modules" / "resume package.txt", "two")
        write(self.src / "library" / "resume mine.txt", "three")
        self.assertEqual(self.names(self.scan()), ["resume mine.txt"])


class NameAndCopyTests(Base):
    def test_root_with_a_tilde(self):
        (self.tmp / "home" / "old").mkdir(parents=True)
        with unittest.mock.patch.dict(os.environ, {"HOME": str(self.tmp / "home"), "USERPROFILE": str(self.tmp / "home")}):
            roots = [p for p, _ in harvest.discover_roots(["~/old"])]
        self.assertIn(self.tmp / "home" / "old", roots)

    def test_a_long_name_is_cut(self):
        name = harvest.dest_name({"path": "x/" + "resume " * 30 + ".docx", "mtime": 0, "sha256": "a" * 64})
        self.assertLessEqual(len(name), 110)
        self.assertTrue(name.endswith("_aaaaaaaa.docx"), name)

    def test_a_copy_that_fails_is_reported_and_the_rest_go_on(self):
        write(self.src / "resume.txt", "one")
        write(self.src / "cv.txt", "two")
        bundle = self.src / "Old Resume.pages"
        write(bundle / "index.xml", "three")
        harvest.write_listing(self.scan(), self.dest)
        real = harvest.shutil.copy2

        def copy2(src, dst, **kw):
            if Path(src).name == "cv.txt":
                Path(dst).write_bytes(b"half")
                raise OSError("disk full")
            return real(src, dst, **kw)

        def copytree(src, dst, **kw):
            write(Path(dst) / "half.xml")
            raise harvest.shutil.Error("disk full")

        with unittest.mock.patch.object(harvest.shutil, "copy2", copy2), unittest.mock.patch.object(harvest.shutil, "copytree", copytree):
            copied, skipped = harvest.copy_from_manifest(self.dest, copy_all=True)
        self.assertEqual(([Path(c["path"]).name for c, _ in copied], len(skipped)), (["resume.txt"], 2))
        self.assertEqual(sorted(p.name[11:-13] for p in self.dest.glob("2*")), ["resume"])      # no half copies left
        self.assertIn("resume_", (self.dest / "INDEX.md").read_text(encoding="utf-8"))


class PrivateNameTests(Base):
    """A name that says something private is never opened. Evidence names that are set aside are not proof, but they are still private."""
    PRIVATE = ["drivers_license", "DriversLicense", "Driver's Licence", "birth_certificate", "marriage_certificate",
               "citizenship_certificate", "vaccination_certificate", "Certificate of Naturalization", "fishing licenses",
               "401k_portfolio", "ira_portfolio", "stock_portfolio", "brokerage 2025", "Investments 2025", "investment summary",
               "401K", "RRSP 2025", "zoom_transcript", "interview_transcript", "MeetingTranscripts", "home_appraisal_2024",
               "drivers_license2024", "DriversLicense2025", "drivers_licence2", "fishing_licence2023", "zoom_transcript2024",
               "interview_transcript2", "MeetingTranscript1", "401k2024", "RRSP2025", "TFSA2024", "2025rrsp", "investments2025",
               "investment_2025", "Investment",
               "T42025", "T4A2025", "w22025", "10992025", "10402025", "P602025", "P452025", "Acme T42024"]
    RESUMES = ["Bank Teller Resume.pdf", "Medical Assistant CV.docx", "Insurance Clerk cover letter.pdf", "resume 401k analyst.docx",
               "CV Licence Examiner.docx", "Certificate Officer resume.rtf", "PortfolioManagerResume.docx", "resume401k2024.docx",
               "CV2025 RRSP advisor.docx"]

    def test_private_names_are_not_opened(self):
        for name in self.PRIVATE:
            write(self.src / f"{name}.docx", name)
        opened = []
        with unittest.mock.patch.object(harvest, "read_content", lambda p: opened.append(p.stem) or "Experience and Education"):
            res = self.scan()
        self.assertEqual((sorted(opened), self.names(res)), ([], []))

    def test_resumes_with_such_words_are_still_found(self):
        for name in self.RESUMES:
            write(self.src / name, name)
        self.assertEqual(self.names(self.scan()), sorted(self.RESUMES))

    def test_job_titles_that_only_look_close_are_still_read(self):
        names = ["Licensed Practical Nurse.docx", "Medical Transcriptionist 2024.rtf", "End User Support.docx",
                 "Fraud Investigator.docx", "Investment Analyst.docx", "Office365 Administrator.docx", "B2B Sales 2.docx"]
        for name in names:
            write(self.src / name, name)
        opened = []
        with unittest.mock.patch.object(harvest, "read_content", lambda p: opened.append(p.name) or ""):
            self.scan()
        self.assertEqual(sorted(opened), sorted(n for n in names if not n.startswith("Medical")))   # "medical" was private before

    def test_the_evidence_list_is_as_before(self):
        listed = ["Teaching Certificate.pdf", "Nursing Licence.pdf", "Unofficial Transcript.pdf", "Case Study Portfolio.pdf",
                  "Performance Appraisal.pdf", "Offer Letter.pdf", "citizenship_certificate.pdf"]
        others = [f"{n}.pdf" for n in self.PRIVATE if n not in ("DriversLicense", "citizenship_certificate")]
        for name in listed + others:
            write(self.src / name, name)
        self.assertEqual(self.names(harvest.scan([self.src], quiet=True, evidence=True)), sorted(listed))


def pdf(*streams, image=()):
    """A PDF as far as the stand-in reader looks: objects with packed streams."""
    out = b"%PDF-1.7\n"
    for n, (data, kind) in enumerate([(s, b"/Image") for s in image] + [(s, b"/Form") for s in streams], 1):
        out += b"%d 0 obj\n<< /Type /XObject /Subtype %s /Filter /FlateDecode >>\nstream\r\n" % (n, kind)
        out += zlib.compress(data) + b"\r\nendstream\nendobj\n"
    return out


RESUME_TEXT = b"BT (Work Experience) Tj (Baker at Example Bread) Tj [(Educa) -20 (tion \\(part time\\))] TJ ET"


class PdfReaderTests(Base):
    """The reader for computers without pdftotext."""
    def setUp(self):
        super().setUp()
        p = unittest.mock.patch.object(harvest.shutil, "which", lambda name: None)
        p.start()
        self.addCleanup(p.stop)

    def read(self, data):
        f = self.src / "a.pdf"
        f.write_bytes(data)
        return harvest.read_content(f)

    def test_a_packed_text_stream_is_read(self):
        text = self.read(pdf(RESUME_TEXT))
        self.assertIn("Work Experience", text)
        self.assertIn("tion (part time)", text)

    def test_the_pieces_of_one_word_stay_together(self):
        self.assertIn("Education (part time)", self.read(pdf(RESUME_TEXT)))
        self.assertEqual(self.names(self.scan()), ["a.pdf"])                  # its name says nothing: the text makes it a resume

    def test_a_big_step_between_two_pieces_is_a_space(self):
        line = b"[(Wo) 40 (rk) -250 (Exp) -110 (eri) -.5 (ence) -100 -80 (at) -180 (Example) 300 (Bread) -333.3 (Town) -200 (Hall)] TJ"
        self.assertEqual(self.read(pdf(line)), "Work Experience at ExampleBread Town Hall")
        tight = b"[(Work) -130 (Experience) -140 (Baker) -250 <0300 0120> (Bread) -125 (Company) -130 (Education) -130 (college)] TJ"      # and a piece in hex
        self.assertEqual(self.read(pdf(tight)), "Work Experience Baker Bread Company Education college")

    def test_the_example_resume_of_the_kit_is_recognised(self):
        example = Path(__file__).resolve().parents[2] / "examples" / "john-smith" / "John_Smith_Resume.pdf"
        text = harvest.read_content(example)
        self.assertRegex(text, r"SUMMARY\s+Office administrator")
        self.assertIn("EXPERIENCE", text)
        self.assertTrue(harvest.TEXT_HINT.search(text), text[:300])

    def test_many_small_streams_that_unpack_to_a_lot(self):
        data = pdf(*[b" " * 5_000_000] * 30)
        self.assertLess(len(data), 200_000)
        tracemalloc.start()
        try:
            self.read(data)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 40 << 20)

    def test_big_pictures_do_not_use_up_what_may_be_unpacked(self):
        self.assertIn("Work Experience", self.read(pdf(RESUME_TEXT, image=[b"\x7f" * 6_000_000] * 3)))

    def peak_of(self, data):
        tracemalloc.start()
        try:
            self.read(data)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    def test_one_very_long_string_does_not_fill_the_memory(self):
        for string in (b"a" * 9_000_000, b"\\a" * 2_400_000):      # the regex keeps a note for each escape
            self.assertLess(self.peak_of(pdf(b"(" + string + b") Tj")), 100 << 20, string[:4])

    def test_very_many_short_strings_do_not_fill_the_memory(self):
        for string in (b"(ab)'", b"()'"):
            self.assertLess(self.peak_of(pdf(string * 1_000_000)), 40 << 20, string)

    def test_a_crafted_file_does_not_hold_up_the_search(self):
        empty = pdf(*[b""] * 8_000) + b"() Tj " * 200_000
        for data in (b"stream\n" * 20_000, pdf(b"[" * 100_000), pdf(b"\\(" * 40_000), empty):
            start = time.monotonic()
            self.read(data)
            self.assertLess(time.monotonic() - start, 5, data[:20])


class ChangedAfterTheListTests(Base):
    """Between the list and the copy, a path can come to lead somewhere else."""
    def setUp(self):
        super().setUp()
        self.elsewhere = self.tmp / "elsewhere"
        self.listed = write(self.src / "sub" / "resume.txt", "mine")

    def swap_the_folder(self, text):
        other = write(self.elsewhere / self.listed.name, text)
        st = self.listed.stat()
        os.utime(other, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.rename(self.listed.parent, self.tmp / "moved away")
        link_folder(self.elsewhere, self.listed.parent)

    def copy(self):
        return harvest.copy_from_manifest(self.dest, copy_all=True)

    def assert_nothing_copied(self, result, why):
        copied, skipped = result
        self.assertEqual((copied, len(skipped)), ([], 1))
        self.assertIn(why, skipped[0][1])
        self.assertEqual(list(self.dest.glob("2*")), [])

    def test_a_folder_that_became_a_link_out(self):
        harvest.write_listing(self.scan(), self.dest)
        self.swap_the_folder("mine")
        self.assert_nothing_copied(self.copy(), "leads somewhere else")

    def test_the_same_for_a_proof_document_with_the_same_size_and_date(self):
        self.listed = write(self.src / "sub2" / "Diploma.pdf", "mine")
        harvest.write_listing(harvest.scan([self.src], quiet=True, evidence=True), self.dest)
        self.swap_the_folder("else")
        self.assert_nothing_copied(self.copy(), "leads somewhere else")

    def test_a_list_from_an_older_version(self):
        harvest.write_listing(self.scan(), self.dest)
        manifest = json.loads((self.dest / "manifest.json").read_text(encoding="utf-8"))
        for c in manifest["candidates"]:
            c.pop("real", None)
        (self.dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(len(self.copy()[0]), 1)
        for f in self.dest.glob("2*"):
            f.unlink()
        self.swap_the_folder("mine")
        self.assert_nothing_copied(self.copy(), "leads somewhere else")

    def test_a_link_that_was_already_there_is_copied(self):
        write(self.elsewhere / "cv.txt", "two")
        link_folder(self.elsewhere, self.src / "other")
        harvest.write_listing(self.scan(self.src, self.elsewhere), self.dest)
        copied, skipped = self.copy()
        self.assertEqual((len(copied), skipped), (2, []))

    def test_a_file_that_changes_while_it_is_copied(self):
        harvest.write_listing(self.scan(), self.dest)
        real = harvest.dest_name            # called after the checks, just before the copy
        with unittest.mock.patch.object(harvest, "dest_name", lambda c: write(self.listed, "other") and real(c)):
            self.assert_nothing_copied(self.copy(), "while it was being copied")

    def change_it_and_copy(self, then):
        """Change the listed file just before it is copied, then do what `then` does with it."""
        harvest.write_listing(self.scan(), self.dest)
        real = harvest.dest_name
        with unittest.mock.patch.object(harvest, "dest_name", lambda c: then(write(self.listed, "other")) or real(c)):
            return self.copy()

    def test_a_read_only_file_that_changes_while_it_is_copied(self):
        self.addCleanup(lambda: [os.chmod(f, 0o600) for f in [self.listed, *self.dest.glob("2*")]])
        self.assert_nothing_copied(self.change_it_and_copy(lambda f: os.chmod(f, 0o400)), "while it was being copied")

    def test_a_bad_copy_that_cannot_be_removed_is_named_and_the_rest_go_on(self):
        other = write(self.src / "cv.txt", "two")
        os.utime(other, (1, 1))                  # the older one is listed last, so it is copied after the bad one
        real = Path.unlink

        def unlink(path, *a, **kw):
            if path.parent == self.dest and path.name.startswith("2"):
                raise PermissionError("another program has it open")
            return real(path, *a, **kw)

        with unittest.mock.patch.object(Path, "unlink", unlink):
            copied, skipped = self.change_it_and_copy(lambda f: None)
        self.assertEqual(([Path(c["path"]).name for c, _ in copied], len(skipped)), (["cv.txt"], 1))
        self.assertRegex(skipped[0][1], r"Delete 2\S+_resume_\S+\.txt ")
        self.assertIn("cv_", (self.dest / "INDEX.md").read_text(encoding="utf-8"))

    def test_a_pages_folder_is_copied_even_when_the_disk_adds_a_file_to_the_copy(self):
        self.listed.unlink()
        write(self.src / "Old Resume.pages" / "index.xml", "mine")
        harvest.write_listing(self.scan(), self.dest)
        real = harvest.shutil.copytree

        def copytree(src, dst, **kw):
            real(src, dst, **kw)
            write(Path(dst) / "._index.xml", "added by the disk")

        with unittest.mock.patch.object(harvest.shutil, "copytree", copytree):
            copied, skipped = self.copy()
        self.assertEqual((len(copied), skipped), (1, []))

    def test_a_pages_folder_whose_copy_lacks_or_changes_a_file_is_not_taken(self):
        self.listed.unlink()
        bundle = self.src / "Old Resume.pages"
        write(bundle / "index.xml", "mine")
        write(bundle / "Data" / "picture.jpg", "a picture")
        harvest.write_listing(self.scan(), self.dest)
        real = harvest.shutil.copytree
        for spoil in (os.unlink, lambda f: write(Path(f), "half")):

            def copytree(src, dst, **kw):
                with unittest.mock.patch.object(harvest.shutil, "copytree", real):      # it calls itself for each folder
                    real(src, dst, **kw)
                spoil(Path(dst) / "Data" / "picture.jpg")
                write(Path(dst) / "._index.xml", "added by the disk")

            with unittest.mock.patch.object(harvest.shutil, "copytree", copytree):
                self.assert_nothing_copied(self.copy(), "not the same as the original")

    def test_what_another_run_copied_meanwhile_is_left_alone(self):
        """Two copies at once: the other one makes the target just after this one looked."""
        write(self.src / "Old Resume.pages" / "index.xml", "a bundle")
        harvest.write_listing(self.scan(), self.dest)
        theirs, looked = [], set()
        named, exists = harvest.dest_name, Path.exists

        def dest_name(c):
            target = self.dest / named(c)
            theirs.append(write(target / "index.xml" if Path(c["path"]).is_dir() else target, "theirs"))
            return target.name

        def not_yet(path):
            if path.parent == self.dest and path.name.startswith("2") and path not in looked:
                looked.add(path)
                return False
            return exists(path)

        def fail(*a, **kw):
            raise OSError("disk full")

        for copy2, copytree in ((harvest.shutil.copy2, harvest.shutil.copytree), (fail, harvest.shutil.copytree)):
            looked.clear()
            with unittest.mock.patch.object(harvest, "dest_name", dest_name), unittest.mock.patch.object(Path, "exists", not_yet), \
                    unittest.mock.patch.object(harvest.shutil, "copy2", copy2), unittest.mock.patch.object(harvest.shutil, "copytree", copytree):
                copied, skipped = self.copy()
            self.assertEqual((copied, [why for _, why in skipped]), ([], ["already copied"] * 2))
            self.assertEqual([f.read_text(encoding="utf-8") for f in theirs], ["theirs"] * len(theirs))

    def test_a_proof_document_whose_folder_becomes_a_link_while_it_is_copied(self):
        self.listed = write(self.src / "sub2" / "Diploma.pdf", "mine")
        harvest.write_listing(harvest.scan([self.src], quiet=True, evidence=True), self.dest)
        real = harvest.dest_name
        with unittest.mock.patch.object(harvest, "dest_name", lambda c: self.swap_the_folder("mine") or real(c)):
            self.assert_nothing_copied(self.copy(), "while it was being copied")


if __name__ == "__main__":
    unittest.main()
