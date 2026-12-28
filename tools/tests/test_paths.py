import base64
import json
import os
import re
import shlex
import shutil
import subprocess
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


class PastedLineTests(unittest.TestCase):
    """A line that a person pastes into PowerShell on Windows, or into bash or zsh elsewhere."""

    def test_powershell_gets_single_quotes_where_double_ones_are_not_enough(self):
        with mock.patch.object(paths.os, "name", "nt"):
            self.assertEqual(paths.as_line(r"C:\Py\python.exe", "--remove"), r"C:\Py\python.exe --remove")
            wanted = r'& "C:\Jobs(1)\python.exe" "a;b&c" ' + '"O\'Brien"'
            self.assertEqual(paths.as_line(r"C:\Jobs(1)\python.exe", "a;b&c", "O'Brien"), wanted)
            self.assertEqual(paths.as_line("O'Brien $(calc) `n"), "& 'O''Brien $(calc) `n'")
            self.assertEqual(paths.as_line("x", "a\u201d b"), "x 'a\u201d b'")            # to PowerShell this one ends a string too
            self.assertEqual(paths.as_line("x", "O\u2019B$"), "x 'O\u2019\u2019B$'")        # and so does this one, between single quotes

    def test_bash_and_zsh_get_every_part_back(self):
        parts = ["/opt/python3", "/Jobs(1)/a;b", "/x&y/$(calc)", "/O'Brien/`id`", '/say "hi"', "/back\\slash", "/My Apps/x", "/hi!/x", ""]
        with mock.patch.object(paths.os, "name", "posix"):
            self.assertEqual(paths.as_line("/opt/python3", "--remove"), "/opt/python3 --remove")
            self.assertEqual(paths.as_line("/My Kit (1)/x"), '"/My Kit (1)/x"')
            self.assertEqual(paths.as_line("/$HOME/x y"), "'/$HOME/x y'")
            self.assertEqual(shlex.split(paths.as_line(*parts)), parts)

    def test_a_pasted_line_runs_with_any_folder_name(self):
        """In the real shells of this computer. A part that isn't quoted right breaks the line, or runs something else."""
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "Sam's $HOME (1) & co; `x \u2019y\u201d"
            folder.mkdir()
            script = folder / "say.py"
            script.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
            wanted = ["--remove", "a $(whoami) b", "c&d (1); e", "O'Brien & co", "x\u201d y"]
            line = paths.as_line(sys.executable, script, *wanted)
            if os.name == "nt":
                encoded = base64.b64encode(line.encode("utf-16-le")).decode()
                commands = [[x, "-NoProfile", "-EncodedCommand", encoded] for x in (shutil.which("powershell"), shutil.which("pwsh")) if x]
            else:
                commands = [[x, "-c", line] for x in (shutil.which("bash"), shutil.which("zsh")) if x]
            for command in commands:
                with self.subTest(Path(command[0]).stem):
                    r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=120)
                    self.assertEqual(r.returncode, 0, line + r.stderr)
                    self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), wanted, line)


if __name__ == "__main__":
    unittest.main()
