"""The user's folder never swallows other things, and the share ZIP never holds a file somebody filled in."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / "scanner")]
import paths  # noqa: E402
import setup_check  # noqa: E402
import share_kit  # noqa: E402
import start  # noqa: E402


class Temporary(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name).resolve()


class OwnFolderTests(Temporary):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.home.mkdir()
        env = mock.patch.dict(os.environ, {"APPDATA": str(self.tmp / "appdata"), "XDG_CONFIG_HOME": str(self.tmp / "config")})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(paths.ENV_VAR, None)
        for patch in (mock.patch.object(Path, "home", return_value=self.home), mock.patch.object(paths, "legacy_dir", lambda: self.tmp / "no profile"),
                      mock.patch.object(setup_check, "net_ok", lambda: False)):
            patch.start()
            self.addCleanup(patch.stop)
        printed = mock.patch("builtins.print")
        self.printed = printed.start()
        self.addCleanup(printed.stop)

    def folder(self, name, *files):
        folder = self.tmp / name
        folder.mkdir(parents=True, exist_ok=True)
        for f in files:
            (folder / f).write_text("mine", encoding="utf-8")
        return folder

    def typed(self, folder):
        """-> (the folder that start.py takes, what it said)"""
        said = []
        with mock.patch.object(start.paths, "is_chosen", lambda: False):
            return start.data_folder(lambda prompt: str(folder), said.append), "\n".join(said)

    def test_a_folder_with_other_things_gets_a_folder_inside(self):
        documents = self.folder("Documents", "taxes.xlsx", "PROGRESS.md")        # a PROGRESS.md of their own doesn't make it ours
        (documents / "Scan").mkdir()
        data, said = self.typed(documents)
        self.assertEqual(data, documents / "Job Hunt")
        self.assertIn(str(data), said)
        self.assertEqual(paths.data_dir(), data)
        self.assertEqual(self.typed(documents)[0], data)                          # the same one the next time
        self.assertEqual(sorted(f.name for f in documents.iterdir()), ["Job Hunt", "PROGRESS.md", "Scan", "taxes.xlsx"])

    def test_the_setup_check_does_the_same(self):
        documents = self.folder("Documents", "taxes.xlsx")
        setup_check.main(["--data-dir", str(documents)])
        self.assertEqual(paths.data_dir(), documents / "Job Hunt")
        self.assertTrue((documents / "Job Hunt" / "PROGRESS.md").exists())
        self.assertEqual(sorted(f.name for f in documents.iterdir()), ["Job Hunt", "taxes.xlsx"])
        said = "\n".join(str(c.args[0]) for c in self.printed.call_args_list if c.args)
        self.assertIn(f"{documents} holds other things, so the files go in {documents / 'Job Hunt'}.", said)
        setup_check.main(["--data-dir", str(documents)])
        self.assertEqual(paths.data_dir(), documents / "Job Hunt")

    def test_a_folder_made_for_this_with_an_old_resume_in_it(self):
        mine = self.folder("Job Hunt", "old resume.docx", "certificate.pdf")        # the user opened it in their AI app, and put these in
        self.assertEqual(self.typed(mine)[0], mine)
        full = self.folder("Work", *(f"{n}.docx" for n in range(6)))
        self.assertEqual(self.typed(full)[0], full / "Job Hunt")
        other = self.folder("Projects", "SETUP.md")                                  # the setup would write over it
        self.assertEqual(self.typed(other)[0], other / "Job Hunt")
        with_folders = self.folder("Family")
        (with_folders / "Photos").mkdir()
        self.assertEqual(self.typed(with_folders)[0], with_folders / "Job Hunt")

    def test_new_empty_and_earlier_folders_are_taken_as_they_are(self):
        for folder in (self.tmp / "new", self.folder("empty"), self.folder("only hidden", ".DS_Store", "desktop.ini", "Thumbs.db"),
                       self.folder("from the menu", "scanner-config.json", "resume.docx")):
            data, said = self.typed(folder)
            self.assertEqual(data, folder)
            self.assertNotIn("other things", said)
        earlier = self.folder("from the setup")
        setup_check.main(["--data-dir", str(earlier)])
        (earlier / "old resume.docx").write_text("mine", encoding="utf-8")
        setup_check.main(["--data-dir", str(earlier)])
        self.assertEqual(paths.data_dir(), earlier)

    def test_the_home_folder_is_never_taken(self):          # even one that only holds hidden files
        (self.home / ".profile").write_text("")
        self.assertEqual(self.typed(self.home)[0], self.home / "Job Hunt")

    def test_a_file_is_not_taken_for_a_folder(self):
        documents = self.folder("Documents", "taxes.xlsx", "Job Hunt")
        with self.assertRaises(SystemExit) as stop:
            setup_check.main(["--data-dir", str(documents)])
        self.assertIn("is a file, not a folder", str(stop.exception))
        answers, said = [str(documents), str(self.tmp / "other")], []
        with mock.patch.object(start.paths, "is_chosen", lambda: False):
            self.assertEqual(start.data_folder(lambda prompt: answers.pop(0), said.append), self.tmp / "other")
        self.assertIn(f"{documents / 'Job Hunt'} is a file, not a folder.", "\n".join(said))

    def test_a_folder_that_lands_in_the_kit_is_refused(self):
        kit = self.folder("around/Job Hunt", "README.md")
        with mock.patch.object(paths, "kit_root", lambda: kit), mock.patch.object(setup_check, "ROOT", kit), self.assertRaises(SystemExit):
            setup_check.main(["--data-dir", str(kit.parent)])


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class ShareTests(Temporary):
    TEMPLATE = "templates/Resume-Template.md"

    def setUp(self):
        super().setUp()
        self.kit, self.zip = self.tmp / "kit", self.tmp / "job-search-assistant-share.zip"
        self.listed = ["README.md", self.TEMPLATE, "tools/kit_files.txt"]
        for name, text in zip(self.listed, ("kit", "Your Name", "\n".join(self.listed))):
            self.write(name, text)
        for patch in (mock.patch.object(share_kit, "ROOT", self.kit), mock.patch.object(share_kit, "LIST", self.kit / "tools/kit_files.txt"),
                      mock.patch.object(share_kit, "data_folder_problem", lambda: None), mock.patch("builtins.print")):
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, name, text):
        (self.kit / name).parent.mkdir(parents=True, exist_ok=True)
        (self.kit / name).write_text(text, encoding="utf-8")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.kit), "-c", "user.name=Sam", "-c", "user.email=sam@example.com", "-c", "commit.gpgsign=false", *args],
                       check=True, capture_output=True)

    def commit(self):
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "kit")

    def refused(self):
        with self.assertRaises(SystemExit) as stop:
            share_kit.main()
        self.assertFalse(self.zip.exists())
        self.assertIn("https://github.com/CafeOps/job-search-assistant", str(stop.exception))

    def test_a_clean_checkout_is_packed(self):
        self.commit()
        self.write("notes.txt", "not part of the kit")
        share_kit.main()
        with zipfile.ZipFile(self.zip) as z:
            self.assertEqual(sorted(z.namelist()), sorted("kit/" + x for x in self.listed))

    def test_a_filled_in_template_is_not_packed(self):
        self.commit()
        self.write(self.TEMPLATE, "Sam Example, 12 Made-up Street")
        self.refused()
        self.git("add", ".")            # staged is changed too
        self.refused()

    def test_a_listed_file_that_git_does_not_hold_is_not_packed(self):
        self.commit()
        self.git("config", "status.showUntrackedFiles", "no")
        self.git("rm", "-q", "--cached", self.TEMPLATE)
        self.git("commit", "-q", "-m", "gone")
        self.refused()
        self.write(".gitignore", "templates/\n")
        self.refused()

    def test_a_download_without_git_gets_the_link(self):
        self.refused()


if __name__ == "__main__":
    unittest.main()
