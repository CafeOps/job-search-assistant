"""The command line and the run scripts, started the way the schedule starts them. No network: LinkedIn is off."""
import json
import os
import plistlib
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

    @unittest.skipIf(sys.platform == "win32", "that is run.sh")
    def test_run_script_with_a_missing_value_or_a_python_that_is_gone(self):
        env = {**self.env, "MAIL": "none", "HOME": str(self.folder), "XDG_CONFIG_HOME": str(self.folder)}           # never the folder of the person who runs this
        r = subprocess.run(["bash", str(SCANNER / "run.sh"), "--data-dir"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (2, "--data-dir needs a value.\n"))
        r = subprocess.run(["bash", str(SCANNER / "run.sh"), "--python", "/gone/python3", "--data-dir", str(self.folder)], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("another Python has to do", next((self.folder / "scan" / "out").glob("*.log")).read_text())

    def test_run_script_remembers_why_the_email_failed(self):
        r = self.run_script("smtp")         # there are no email settings, so it has to fail
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Email is not set up", self.run_it("--status").stdout)


@unittest.skipIf(sys.platform == "win32", "Windows has its own schedule script")
class MacSchedule(Case):
    """install-launchagent.sh in a made-up home folder, with a launchctl that only remembers. The real one: .github/workflows/tests-mac.yml"""

    def setUp(self):
        super().setUp()
        self.home, stand_ins = self.folder / "home", self.folder / "bin"
        stand_ins.mkdir()
        launchctl = ('#!/bin/sh\necho "$1" >> "$HOME/asked"\ncase "$1" in\n  bootstrap) [ -e "$HOME/busy" ] && rm "$HOME/busy" && exit 5; [ -e "$HOME/refuse" ] && exit 5; touch "$HOME/loaded" ;;\n'
                     '  bootout) rm -f "$HOME/loaded" ;;\n  print) [ -e "$HOME/loaded" ] ;;\nesac\n')
        for name, text in (("launchctl", launchctl), ("plutil", "#!/bin/sh\n")):
            if name == "launchctl" or not shutil.which(name):           # a Mac checks the job file with its own plutil
                (stand_ins / name).write_text(text)
                (stand_ins / name).chmod(0o755)
        self.home.mkdir()
        self.env = {**os.environ, "HOME": str(self.home), "PATH": f"{stand_ins}{os.pathsep}{os.environ['PATH']}", "PYTHON": sys.executable}

    def install(self, kit, data="Job Hunt"):
        script = self.home / kit / "scanner" / "install-launchagent.sh"
        script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(SCANNER / script.name, script)
        env = {**self.env, "DATA_DIR": str(self.home / data)}
        r = subprocess.run(["/bin/bash", str(script), "07:00"], capture_output=True, text=True, env=env, timeout=60)     # on a Mac that is bash 3.2
        plist = self.home / "Library" / "LaunchAgents" / "com.jobsearchassistant.scan.plist"
        return r, plist.read_text(encoding="utf-8") if plist.exists() else ""

    def paste(self, line):
        self.assertEqual(subprocess.run(["/bin/bash", "-c", line], env=self.env, timeout=60).returncode, 0, line)

    def test_a_kit_in_downloads_is_refused_and_the_lines_it_gives_work(self):
        r, plist = self.install("Downloads/job-search-assistant-main 2")        # Finder's name for a second download
        self.assertEqual((r.returncode, r.stdout, plist), (1, "", ""), r.stderr)
        self.assertIn("Not scheduled: macOS blocks daily programs in Downloads", r.stderr)
        move, begin = [line.strip() for line in r.stderr.splitlines() if line.startswith("  ")]
        self.paste(move)
        self.paste(begin.replace("python3 scanner/start.py", "test -f scanner/install-launchagent.sh"))
        r, plist = self.install("job-search-assistant-main 2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"<string>{self.home}/job-search-assistant-main 2/scanner/run.sh</string>", plist)

    def test_a_job_hunt_folder_on_the_desktop_is_refused_too(self):
        r, plist = self.install("kit", "Desktop/Job Hunt")
        self.assertEqual((r.returncode, r.stdout, plist), (1, "", ""), r.stderr)
        self.assertIn(f"  mv ~/Desktop/Job\\ Hunt ~/ && python3 {self.home}/kit/tools/setup_check.py --data-dir ~/Job\\ Hunt\n", r.stderr)

    def test_an_older_copy_in_the_home_folder_makes_room(self):
        (self.home / "my kit" / "scanner").mkdir(parents=True)
        (self.home / "my kit" / "old.txt").write_text("the user's own")
        r, _ = self.install("Downloads/my kit")
        move, begin = [line.strip() for line in r.stderr.splitlines() if line.startswith("  ")]
        self.paste(move)
        self.assertTrue((self.home / "my kit" / "scanner" / "install-launchagent.sh").exists())
        self.assertEqual([f.read_text() for f in self.home.glob("my kit (old, *)/old.txt")], ["the user's own"])
        (self.home / "Job Hunt" / "scan").mkdir(parents=True)          # a job-hunt folder is never put aside, and one that has moved away isn't made again
        r, _ = self.install("my kit", "Desktop/Job Hunt")
        self.assertIn("  mv ~/Desktop/Job\\ Hunt ~/ && ", r.stderr)
        self.assertFalse((self.home / "Desktop").exists())

    def test_the_job_file_with_any_folder_name(self):
        r, plist = self.install("Kit & <Co>'s", "Job Hunt & 'more'")
        self.assertEqual(r.returncode, 0, r.stderr)
        job = plistlib.loads(plist.encode("utf-8"))
        self.assertEqual((job["ProgramArguments"][1], job["ProgramArguments"][-1]), (f"{self.home}/Kit & <Co>'s/scanner/run.sh", f"{self.home}/Job Hunt & 'more'"))
        self.assertIn("leave it on", r.stdout)

    def test_a_mac_that_is_slow_and_one_that_says_no(self):
        (self.home / "busy").write_text("")
        r, plist = self.install("kit")
        self.assertEqual((r.returncode, bool(plist), (self.home / "loaded").exists()), (0, True, True), r.stderr)
        (self.home / "refuse").write_text("")
        r, plist = self.install("kit")
        self.assertEqual((r.returncode, plist), (1, ""))         # no job file is left that looks like a schedule
        self.assertIn("Login Items", r.stderr)
        r = subprocess.run(["/bin/bash", str(self.home / "kit" / "scanner" / "install-launchagent.sh"), "--run-now"], capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual((r.returncode, r.stdout), (1, ""), "it says Started, and nothing runs")

    def test_switching_off_needs_nothing_else(self):
        self.install("kit")
        r = subprocess.run(["/bin/bash", str(self.home / "kit" / "scanner" / "install-launchagent.sh"), "--uninstall"], capture_output=True, text=True,
                           env={**self.env, "DATA_DIR": str(self.home / "gone" / "for good")}, timeout=60)
        self.assertEqual((r.returncode, (self.home / "loaded").exists(), (self.home / "gone").exists()), (0, False, False), r.stderr)
        self.assertEqual(list((self.home / "Library" / "LaunchAgents").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
