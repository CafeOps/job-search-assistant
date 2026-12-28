"""The odd cases of tools/harvest.py: links, files that are only in the cloud, big or broken files, long names."""
import os
import subprocess
import sys
import tempfile
import tracemalloc
import unittest
import unittest.mock
import zipfile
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
        fake = write(self.tmp / "fake.py", "import sys\nif sys.argv[-3] == '--':\n"
                                           "    sys.stdout.buffer.write('\\u0141\\u00f3d\\u017a Experience Education'.encode('utf-8'))\n")
        pdf = write(self.src / "a.pdf", "%PDF")
        real = subprocess.run
        with unittest.mock.patch.object(harvest.shutil, "which", lambda name: name), \
                unittest.mock.patch.object(harvest.subprocess, "run", lambda cmd, **kw: real([sys.executable, str(fake), *cmd[1:]], **kw)):
            self.assertEqual(harvest.read_content(pdf), "\u0141\u00f3d\u017a Experience Education")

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


if __name__ == "__main__":
    unittest.main()
