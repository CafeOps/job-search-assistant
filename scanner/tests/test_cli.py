"""The command line and the run scripts, started the way the schedule starts them. No network: LinkedIn is off."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import HERE, Case

SCANNER = HERE.parent
QUIET = {"keywords": [], "linkedin": {"enabled": False}, "watchlist": [], "check_updates": False}


class Commands(Case):
    def setUp(self):
        super().setUp()
        self.env = {**os.environ, "JOBHUNT_DATA_DIR": str(self.folder), "PYTHONIOENCODING": "utf-8"}
        self.config(QUIET)

    def config(self, cfg):
        (self.folder / "scanner-config.json").write_text(json.dumps(cfg), encoding="utf-8")

    def run_it(self, *argv):
        return subprocess.run([sys.executable, str(SCANNER / "jobscan.py"), *argv], capture_output=True, text=True,
                              encoding="utf-8", env=self.env, timeout=60)

    def test_scan_then_confirm(self):
        r = self.run_it()
        self.assertEqual(r.returncode, 0, r.stderr)
        word, batch, path = r.stdout.splitlines()[-1].split(" ", 2)
        self.assertEqual((word, Path(path).exists()), ("BATCH", True))
        self.assertEqual(self.run_it("--mark-sent", batch).returncode, 0)
        self.assertEqual(self.run_it("--mark-sent", "20000101-000000").returncode, 2)
        self.assertIn(f"batch {batch}", self.run_it("--status").stdout)

    def test_dry_run_prints_no_batch_line(self):
        r = self.run_it("--dry", "--quick")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PREVIEW ", r.stdout)
        self.assertNotIn("\nBATCH ", r.stdout)

    def test_works_without_a_config(self):
        (self.folder / "scanner-config.json").unlink()
        for argv in (["-h"], ["--status"]):
            self.assertEqual(self.run_it(*argv).returncode, 0, argv)
        r = self.run_it("--dry")
        self.assertEqual(r.returncode, 1)
        self.assertIn("No config at", r.stderr)

    def test_the_example_settings_are_valid_apart_from_the_example_values(self):
        shutil.copy(SCANNER / "config.example.json", self.folder / "scanner-config.json")
        out = self.run_it("--check-config").stdout.strip().splitlines()
        self.assertEqual(len(out), 1, out)
        self.assertIn("Example values are still in", out[0])

    def test_helpers_answer(self):
        self.run_it()
        self.assertIn("HOW YOUR JOB SEARCH IS DOING", self.run_it("--insights").stdout)
        self.assertIn("Nothing was changed", self.run_it("--try", "pay_floor=1").stdout)
        self.assertEqual(len(json.loads(self.run_it("--bug-report").stdout)["last runs"]), 1)
        self.assertIn("I can't read", self.run_it("--answer", "nice ones").stderr)

    def test_a_crash_leaves_a_trace(self):
        (self.folder / "scan").mkdir()
        (self.folder / "scan" / "out").write_text("a file where a folder belongs")
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("the scan crashed", self.run_it("--status").stdout)

    def scripts(self):
        """The run script for this computer, as a command."""
        if sys.platform == "win32":
            shell = shutil.which("powershell")
            return [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCANNER / "run.ps1"), "-Python", sys.executable,
                    "-DataDir", str(self.folder)] if shell else None
        return ["bash", str(SCANNER / "run.sh"), "--python", sys.executable, "--data-dir", str(self.folder)]

    def run_script(self, mode, path=None):
        command = self.scripts()
        if not command:
            self.skipTest("no shell")
        env = {**self.env, "MAIL": mode, **({"PATH": path} if path else {})}
        if sys.platform == "win32":
            command += ["-Mail", mode]
        return subprocess.run(command, capture_output=True, text=True, env=env, timeout=120)

    def test_run_script_without_email_confirms_nothing(self):
        r = self.run_script("none")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("DIGEST ", r.stdout)
        self.assertEqual(len(json.loads((self.folder / "scan" / "outbox.json").read_text())["batches"]), 1)
        self.assertNotIn("last_delivery", json.loads((self.folder / "scan" / "status.json").read_text()))

    def test_run_script_remembers_why_the_email_failed(self):
        r = self.run_script("smtp")         # there are no email settings, so it has to fail
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Email is not set up", self.run_it("--status").stdout)


if __name__ == "__main__":
    unittest.main()
