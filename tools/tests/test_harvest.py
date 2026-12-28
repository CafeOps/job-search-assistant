import json
import os
import sys
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import harvest  # noqa: E402


def make_docx(path, text):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:t>{text}</w:t></w:p></w:body></w:document>")


class HarvestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.src = self.tmp / "docs"
        self.src.mkdir()
        self.dest = self.tmp / "out" / "harvest"

    def tearDown(self):
        self._tmp.cleanup()

    def list_(self):
        res = harvest.scan([self.src], quiet=True)
        harvest.write_listing(res, self.dest)
        return res

    def test_name_match(self):
        (self.src / "My Resume 2019.txt").write_text("hello")
        (self.src / "holiday.txt").write_text("beach")
        res = self.list_()
        self.assertEqual([Path(c["path"]).name for c in res["candidates"]], ["My Resume 2019.txt"])
        self.assertEqual(res["candidates"][0]["reason"], "name")

    def test_content_match_docx(self):
        make_docx(self.src / "untitled.docx", "Experience at Acme. Education and Skills listed here.")
        make_docx(self.src / "recipe.docx", "Flour and eggs")
        res = self.list_()
        self.assertEqual([Path(c["path"]).name for c in res["candidates"]], ["untitled.docx"])
        self.assertEqual(res["candidates"][0]["reason"], "content")

    def test_duplicate_names_get_distinct_copies(self):
        for sub, body in (("a", "one"), ("b", "two")):
            (self.src / sub).mkdir()
            f = self.src / sub / "resume.txt"
            f.write_text(body)
            os.utime(f, (1_600_000_000, 1_600_000_000))  # same date
        self.list_()
        copied, skipped = harvest.copy_from_manifest(self.dest, copy_all=True)
        self.assertEqual((len(copied), len(skipped)), (2, 0))
        self.assertEqual(len({n for _, n in copied}), 2)
        index = (self.dest / "INDEX.md").read_text(encoding="utf-8")
        self.assertEqual(index.count("resume_"), 2)

    def test_index_appends(self):
        (self.src / "resume.txt").write_text("one")
        self.list_()
        harvest.copy_from_manifest(self.dest, copy_all=True)
        (self.src / "cv.txt").write_text("two")
        self.list_()
        harvest.copy_from_manifest(self.dest, copy_all=True)
        index = (self.dest / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("resume_", index)
        self.assertIn("cv_", index)

    def test_empty_or_bad_pick_errors_and_copies_nothing(self):
        (self.src / "resume.txt").write_text("one")
        self.list_()
        for bad in ("", " , ", "zzzz", None):
            with self.assertRaises(harvest.PickError):
                harvest.copy_from_manifest(self.dest, pick=bad)
        self.assertEqual([p.name for p in self.dest.iterdir() if p.name not in ("manifest.json", "candidates.md")], [])

    def test_pick_by_id_and_row(self):
        (self.src / "resume.txt").write_text("one")
        (self.src / "cv.txt").write_text("two")
        res = self.list_()
        c1, c2 = res["candidates"]
        copied, _ = harvest.copy_from_manifest(self.dest, pick=f"{c1['id']},{c2['n']}")
        self.assertEqual(len(copied), 2)

    def test_manifest_ids_stable(self):
        (self.src / "resume.txt").write_text("one")
        (self.src / "cv.txt").write_text("two")
        first = {c["path"]: c["id"] for c in self.list_()["candidates"]}
        second = {c["path"]: c["id"] for c in self.list_()["candidates"]}
        self.assertEqual(first, second)
        m = json.loads((self.dest / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual({c["path"]: c["id"] for c in m["candidates"]}, first)
        self.assertTrue(all(len(c["sha256"]) == 64 and c["sha256"].startswith(c["id"]) for c in m["candidates"]))

    def test_changed_or_missing_source_is_skipped(self):
        a, b = self.src / "resume.txt", self.src / "cv.txt"
        a.write_text("one")
        b.write_text("two")
        self.list_()
        a.write_text("changed after listing")
        b.unlink()
        copied, skipped = harvest.copy_from_manifest(self.dest, copy_all=True)
        self.assertEqual((len(copied), len(skipped)), (0, 2))

    def test_symlink_loop_does_not_hang(self):
        (self.src / "resume.txt").write_text("one")
        sub = self.src / "sub"
        sub.mkdir()
        try:
            os.symlink(str(self.src), str(sub / "loop"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted on this machine")
        res = self.list_()
        self.assertEqual(len(res["candidates"]), 1)

    def test_pages_bundle_is_a_document_not_searched(self):
        bundle = self.src / "Old Resume.pages"
        bundle.mkdir()
        (bundle / "index.xml").write_text("inside")
        (bundle / "resume-inner.txt").write_text("should not be listed separately")
        res = self.list_()
        self.assertEqual([Path(c["path"]).name for c in res["candidates"]], ["Old Resume.pages"])
        copied, _ = harvest.copy_from_manifest(self.dest, copy_all=True)
        self.assertTrue((self.dest / copied[0][1]).is_dir())

    def test_unreadable_names_reported(self):
        d = self.src / "locked"
        d.mkdir()
        res = harvest.scan([self.src], quiet=True)
        res["skipped"] = [("C:/x", "PermissionError")] * 12
        text = harvest.write_listing(res, self.dest)
        self.assertIn("12 folders could not be read", text)
        self.assertEqual(text.count("- C:/x"), 10)

    def test_discover_roots_skips_kit_and_dedupes(self):
        roots = harvest.discover_roots([str(self.src), str(self.src)])
        self.assertEqual(sum(1 for p, _ in roots if Path(p) == self.src), 1)
        self.assertFalse(any(harvest._inside_kit(p) for p, _ in roots))


    def test_only_searches_just_that_folder(self):
        other = self.tmp / "other"
        other.mkdir()
        (self.src / "resume.txt").write_text("one")
        (other / "cv.txt").write_text("two")
        roots = harvest.discover_roots(only=[str(self.src)])
        self.assertEqual([str(p) for p, _ in roots], [str(self.src)])
        self.assertEqual(harvest.discover_roots(only=[str(self.tmp / "missing")]), [])
        old_dest = harvest.DEST
        harvest.DEST = self.dest
        try:
            harvest.main(["--only", str(self.src)])
        finally:
            harvest.DEST = old_dest
        names = [Path(c["path"]).name for c in json.loads((self.dest / "manifest.json").read_text(encoding="utf-8"))["candidates"]]
        self.assertEqual(names, ["resume.txt"])

    def test_evidence_lists_proof_documents_by_name(self):
        wanted = {"PL-300 Certificate.pdf": "certificate", "Offer Letter 2023.docx": "offer or contract",
                  "Year-End Review 2024.pdf": "review", "Profile.pdf": "linkedin",
                  "Basic_LinkedInDataExport_01-02-2027.zip": "linkedin", "Unofficial Transcript.pdf": "transcript",
                  "Reference letter - manager.pdf": "reference", "award photo.jpg": "award",
                  "NursingLicense.pdf": "certificate", "Profile (1).pdf": "linkedin",
                  "Perf_Review_2025.pdf": "review", "JD_Senior_Analyst.pdf": "offer or contract",
                  "Capstone_Slides.pptx": "portfolio", "Degree_Audit.pdf": "transcript",
                  "2025_Degree.pdf": "certificate", "Bio_2025.pdf": "bio"}
        ignored = ["My Resume 2019.txt", "LICENSE.txt", "holiday.jpg", "Certificate of Insurance.pdf",
                   "backup.zip", "Portfolio statement Q3.pdf", "notes.txt", "IRS_tax_transcript_2025.pdf",
                   "zoom_meeting_transcript.docx", "home_appraisal_2024.pdf", "certificate_of_birth.pdf",
                   "fishing_license.pdf", "401k_portfolio.pdf", "revenue_recognition_policy.pdf",
                   "360_degree_photo.jpg", "bio_101_notes.pdf", "movie_recommendations.txt"]
        for name in list(wanted) + ignored:
            (self.src / name).write_bytes(name.encode())
        res = harvest.scan([self.src], quiet=True, evidence=True)
        self.assertEqual({Path(c["path"]).name: c["reason"] for c in res["candidates"]}, wanted)
        text = harvest.write_listing(res, self.dest)
        self.assertIn("# Evidence candidates", text)
        self.assertIn("--evidence --copy --pick", text)
        self.assertNotIn("--copy --all", text)
        picks = ",".join(str(c["n"]) for c in res["candidates"])
        copied, skipped = harvest.copy_from_manifest(self.dest, pick=picks)
        self.assertEqual((len(copied), len(skipped)), (len(wanted), 0))

    def test_evidence_opens_nothing_before_the_user_picks(self):
        (self.src / "Offer Letter.pdf").write_bytes(b"private")
        original, harvest.sha_of = harvest.sha_of, lambda p: self.fail(f"opened {p}")
        try:
            res = harvest.scan([self.src], quiet=True, evidence=True)
            harvest.write_listing(res, self.dest)
        finally:
            harvest.sha_of = original
        copied, _ = harvest.copy_from_manifest(self.dest, pick="1")
        self.assertEqual(len(copied), 1)
        (self.src / "Offer Letter.pdf").write_bytes(b"something else")
        self.assertIn("changed", harvest.copy_from_manifest(self.dest, pick="1")[1][0][1])

    def test_work_storage_is_left_alone(self):
        self.assertTrue(harvest.is_work_storage("C:/Users/x/OneDrive - Acme Corp/Documents"))
        self.assertFalse(harvest.is_work_storage("C:/Users/x/OneDrive/Documents"))
        self.assertFalse(harvest.is_work_storage("C:/Users/x/OneDrive - Personal"))
        for folder in ("Dropbox (Acme)", "Acme Dropbox", "Google Drive/Shared drives/HR"):
            self.assertTrue(harvest.is_work_storage(f"C:/Users/x/{folder}"), folder)
        for folder in ("Dropbox", "Dropbox (Personal)/CV", "Google Drive/My Drive"):
            self.assertFalse(harvest.is_work_storage(f"C:/Users/x/{folder}"), folder)
        work = self.tmp / "OneDrive - Acme"
        work.mkdir()
        with unittest.mock.patch.object(harvest, "HOME", self.tmp), unittest.mock.patch.object(harvest, "windows_known_folders", lambda: [work]):
            self.assertNotIn(work, [p for p, _ in harvest.discover_roots()])
            self.assertIn(work, [p for p, _ in harvest.discover_roots([str(work)])])

    def test_private_papers_and_resumes_however_the_file_is_called(self):
        private = lambda name: bool(harvest.PRIVATE_NAME.search(harvest.plain_name(name)))
        for name in ("2025_W-2", "W2_Acme", "2025_T4", "Tax_Return_2025", "1099-2025", "PayStub_March", "Last_Will"):
            self.assertTrue(private(name), name)
        self.assertFalse(private("Will_Jones_2025"))
        for name in ("JohnCV", "MyCV2024", "Resume_final", "cover_letter"):
            self.assertTrue(harvest.NAME_HINT.search(harvest.plain_name(name)), name)

    def test_default_scan_ignores_evidence_only_files(self):
        (self.src / "PL-300 Certificate.png").write_bytes(b"x")
        (self.src / "Offer Letter.txt").write_text("hello")
        (self.src / "resume.txt").write_text("one")
        res = self.list_()
        self.assertEqual([Path(c["path"]).name for c in res["candidates"]], ["resume.txt"])
        self.assertIn("# Harvest candidates", (self.dest / "candidates.md").read_text(encoding="utf-8"))

    def test_evidence_cli_uses_its_own_folder(self):
        (self.src / "Diploma.pdf").write_bytes(b"x")
        (self.src / "resume.txt").write_text("one")
        ev = self.tmp / "out" / "evidence"
        old = harvest.DEST, harvest.EVIDENCE_DEST
        harvest.DEST, harvest.EVIDENCE_DEST = self.dest, ev
        try:
            self.assertEqual(harvest.main(["--only", str(self.src), "--evidence"]), 0)
            self.assertEqual(harvest.main(["--evidence", "--copy", "--all"]), 2)
            self.assertEqual(harvest.main(["--evidence", "--copy", "--pick", "1"]), 0)
        finally:
            harvest.DEST, harvest.EVIDENCE_DEST = old
        self.assertFalse(self.dest.exists())
        self.assertEqual(len([f for f in ev.iterdir() if f.name.endswith("_Diploma_" + f.name[-12:])]), 1)


if __name__ == "__main__":
    unittest.main()
