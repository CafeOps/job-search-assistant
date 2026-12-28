import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import paths  # noqa: E402


class PathsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        env = {"APPDATA": str(self.tmp / "appdata"), "XDG_CONFIG_HOME": str(self.tmp / "config"), "HOME": str(self.tmp / "home"),
               "USERPROFILE": str(self.tmp / "home")}
        self._patch = mock.patch.dict(os.environ, env)
        self._patch.start()
        os.environ.pop(paths.ENV_VAR, None)
        self._home = mock.patch.object(Path, "home", return_value=self.tmp / "home")
        self._home.start()

    def tearDown(self):
        self._home.stop()
        self._patch.stop()
        self._tmp.cleanup()

    def test_a_python_that_refuses_packages(self):          # Homebrew's on a Mac, and the one that belongs to Linux
        with mock.patch.object(paths, "TRIED", (3, 0)), mock.patch.object(paths.sysconfig, "get_path", lambda name: str(self.tmp)), mock.patch.multiple(paths.sys, prefix="/usr", base_prefix="/usr"):
            self.assertEqual(paths.pip_install("pillow")[1:], ["-m", "pip", "install", "pillow"])
            (self.tmp / "EXTERNALLY-MANAGED").write_text("")
            self.assertEqual(paths.pip_install("pillow")[1:], ["-m", "pip", "install", "--user", "--break-system-packages", "pillow"])
            for python, line in (("/opt/python3", "/opt/python3 -m pip install"), ("/My Apps/python3", ("& " if os.name == "nt" else "") + '"/My Apps/python3" -m pip install')):
                with mock.patch.object(paths.sys, "executable", python):
                    self.assertEqual(paths.pip_line("pillow", "pypdf"), line + " --user --break-system-packages pillow pypdf")
            with mock.patch.object(paths.sys, "prefix", "/my/venv"):
                self.assertEqual(paths.pip_install("pillow")[1:], ["-m", "pip", "install", "pillow"])

    def test_the_add_ons_come_in_exact_versions(self):
        with mock.patch.object(paths, "VERSIONS", Path("/My Kit/tools/constraints.txt")), mock.patch.object(paths.sys, "prefix", "/my/venv"), mock.patch.object(paths.sys, "executable", "python3"):
            with mock.patch.object(paths, "TRIED", sys.version_info[:2]):
                self.assertEqual(paths.pip_install("pillow")[3:], ["install", "-c", str(paths.VERSIONS), "pillow"])
                self.assertEqual(paths.pip_line("pillow"), f'python3 -m pip install -c "{paths.VERSIONS}" pillow')
            with mock.patch.object(paths, "TRIED", (3, 0)):         # a Python that is newer than the list: the listed ones may not exist for it
                self.assertEqual(paths.pip_install("pillow")[3:], ["install", "pillow"])

    def test_every_add_on_has_its_version(self):
        listed = {re.split("==", line)[0] for line in paths.VERSIONS.read_text(encoding="utf-8").split("\n") if line and not line.startswith("#")}
        code = "\n".join(p.read_text(encoding="utf-8") for p in paths.VERSIONS.parent.glob("*.py"))
        wanted = {name for names in re.findall(r"pip_(?:line|install)\(((?:'[\w-]+'|\"[\w-]+\")(?:, (?:'[\w-]+'|\"[\w-]+\"))*)\)", code) for name in re.findall(r"[\w-]+", names)}
        self.assertEqual(wanted, {"python-docx", "pypdf", "pypdfium2", "pillow", "keyring"})
        self.assertLessEqual(wanted, listed)

    def test_libre_office_in_its_usual_folder(self):          # its installer for Windows doesn't put it on the PATH
        program = self.tmp / "LibreOffice" / "program" / "soffice.exe"
        with mock.patch.object(paths.shutil, "which", lambda name: None), mock.patch.dict(os.environ, {"ProgramFiles": str(self.tmp), "ProgramFiles(x86)": ""}):
            self.assertNotEqual(paths.libre_office(), str(program))
            program.parent.mkdir(parents=True)
            program.write_bytes(b"")
            self.assertEqual(paths.libre_office(), str(program))
        with mock.patch.object(paths.shutil, "which", lambda name: "/usr/bin/soffice"):
            self.assertEqual(paths.libre_office(), "/usr/bin/soffice")

    def test_legacy_fallback(self):
        self.assertEqual(paths.data_dir(), paths.kit_root() / "profile")
        self.assertFalse(paths.is_chosen())

    def test_config_file_second(self):
        chosen = self.tmp / "My Job Hunt"
        paths.set_data_dir(chosen)
        self.assertTrue(chosen.is_dir())
        self.assertEqual(paths.data_dir(), chosen.resolve())
        self.assertEqual(json.loads(paths.config_path().read_text(encoding="utf-8"))["data_dir"], str(chosen.resolve()))
        self.assertTrue(paths.is_chosen())

    def test_env_wins(self):
        paths.set_data_dir(self.tmp / "fromconfig")
        os.environ[paths.ENV_VAR] = str(self.tmp / "fromenv")
        self.assertEqual(paths.data_dir(), self.tmp / "fromenv")

    def test_broken_config_falls_back(self):
        cfg = paths.config_path()
        cfg.parent.mkdir(parents=True)
        cfg.write_text("{not json", encoding="utf-8")
        self.assertEqual(paths.data_dir(), paths.kit_root() / "profile")

    def test_cloud_sync_detection(self):
        self.assertTrue(paths.in_cloud_sync(Path("C:/Users/x/OneDrive/Documents/Job Hunt")))
        self.assertTrue(paths.in_cloud_sync(Path("/Users/x/Library/Mobile Documents/com~apple~CloudDocs/a")))
        self.assertTrue(paths.in_cloud_sync(Path("/Users/x/Dropbox/a")))
        self.assertFalse(paths.in_cloud_sync(self.tmp / "Job Hunt"))


if __name__ == "__main__":
    unittest.main()
