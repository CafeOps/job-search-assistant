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
import setup_check  # noqa: E402


class SetupCheckTests(unittest.TestCase):
    def test_check_mode_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "not" / "yet"
            with mock.patch.dict(os.environ, {paths.ENV_VAR: str(data)}), \
                    mock.patch.object(setup_check, "net_ok", lambda *a: False):
                setup_check.main(["--check"])
            self.assertFalse(data.exists())
            self.assertFalse((Path(d) / "not").exists())

    def test_report_has_abilities_section(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "job"
            with mock.patch.dict(os.environ, {paths.ENV_VAR: str(data)}), \
                    mock.patch.object(setup_check, "net_ok", lambda: True):
                setup_check.main([])
            text = (data / "SETUP.md").read_text(encoding="utf-8")
        self.assertIn("## Abilities", text)
        for item in ("Network", "Secure credential store", "Scheduler", "Browser control", "File uploads"):
            self.assertIn(item, text)
        self.assertIn("Python command to use for every kit command", text)

    def test_one_run_makes_the_folder_ready(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "Job Hunt"
            env = {**{k: v for k, v in os.environ.items() if k != paths.ENV_VAR}, "APPDATA": d, "XDG_CONFIG_HOME": d}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(setup_check, "net_ok", lambda: True), mock.patch("builtins.print") as said:
                setup_check.main(["--data-dir", str(data)])
                self.assertIn("four choices", str(said.call_args))
                self.assertRegex((data / "PROGRESS.md").read_text(encoding="utf-8"), r"(?m)^- setup: done \d{4}-\d\d-\d\d$")
                self.assertIn(str(paths.kit_root()), (data / "AGENTS.md").read_text(encoding="utf-8"))      # who opens this folder finds the kit
                self.assertEqual([(data / x).read_text(encoding="utf-8") for x in ("CLAUDE.md", "GEMINI.md")], ["@AGENTS.md\n"] * 2)
                (data / "CLAUDE.md").write_text("mine", encoding="utf-8")
                (data / "PROGRESS.md").write_text("- setup: done 2020-01-01\n", encoding="utf-8")
                setup_check.main([])
            self.assertEqual((data / "CLAUDE.md").read_text(encoding="utf-8"), "mine")
            self.assertEqual((data / "PROGRESS.md").read_text(encoding="utf-8"), "- setup: done 2020-01-01\n")

    def test_a_setup_file_of_the_user_stays(self):
        with tempfile.TemporaryDirectory() as d:
            mine = Path(d) / "SETUP.md"
            with mock.patch.dict(os.environ, {paths.ENV_VAR: d}), mock.patch.object(setup_check, "net_ok", lambda: True), mock.patch("builtins.print"):
                for before, stays in (("my own notes", True), ("# Setup check (2026-01-01 10:00)\n\nold", False)):
                    mine.write_text(before, encoding="utf-8")
                    setup_check.main([])
                    self.assertEqual(mine.read_text(encoding="utf-8") == before, stays, before)
            self.assertIn("## Abilities", mine.read_text(encoding="utf-8"))

    def on_a_mac(self):
        return mock.patch.multiple(setup_check.platform, system=lambda: "Darwin", release=lambda: "24.1.0", mac_ver=lambda: ("15.1", ("", "", ""), "arm64"))

    def test_a_mac_is_called_macos(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "Job Hunt"
            data.mkdir()
            (data / "PROGRESS.md").write_text("- AI tool and OS:\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {paths.ENV_VAR: str(data)}), self.on_a_mac(), \
                    mock.patch.object(setup_check, "net_ok", lambda: True), mock.patch("builtins.print"):
                setup_check.main([])
            self.assertEqual((data / "PROGRESS.md").read_text(encoding="utf-8"), "- AI tool and OS: macOS 15.1\n")
            text = (data / "SETUP.md").read_text(encoding="utf-8")
        self.assertIn("| Operating system | OK | macOS 15.1 |", text)
        self.assertNotIn("Darwin", text)

    def test_a_mac_folder_the_daily_search_cannot_use(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            def said(data, kit, chosen=True):
                with self.on_a_mac(), mock.patch.object(setup_check.Path, "home", lambda: home), mock.patch.object(setup_check, "ROOT", kit), \
                        mock.patch.object(paths, "is_chosen", lambda: chosen):
                    _, rows, fixes = setup_check.check(data, write=False)
                return [x for x in fixes if "daily programs" in x]
            fine = home / "Job Hunt", home / "kit"
            self.assertEqual(said(*fine), [])
            for folder in ("Downloads/kit", "Desktop/Job Hunt", "documents/Job Hunt", "Library/Mobile Documents/x"):
                self.assertIn("now: the job-hunt folder.", said(home / folder, fine[1])[0], folder)
                self.assertIn("now: the kit.", said(fine[0], home / folder)[0], folder)
            kit = home / "Downloads" / "kit"
            self.assertIn("now: the kit.", said(kit / "profile", kit, chosen=False)[0])           # first run: no folder of theirs yet
            (kit / "profile").mkdir(parents=True)
            self.assertIn("now: the kit and the job-hunt folder.", said(kit / "profile", kit, chosen=False)[0])     # an old install keeps its files there
            with mock.patch.object(setup_check.platform, "system", lambda: "Windows"), mock.patch.object(setup_check.Path, "home", lambda: home), \
                    mock.patch.object(setup_check, "word_installed", lambda name: None):
                self.assertEqual([x for x in setup_check.check(home / "Documents", write=False)[2] if "daily programs" in x], [])

    def test_linkedin_is_not_asked_with_check_or_when_it_is_off(self):
        asked = []

        def no_internet(request, timeout):
            asked.append(request.full_url)
            raise OSError("no internet in a test")

        cases = (({}, [], True), ({}, ["--check"], False), ({"linkedin": {"enabled": False}}, [], False),
                 ({"linkedin": {"enabled": "no"}}, [], False), ({"linkedin": {"enabled": True}}, [], True), ({"linkedin": None}, [], True))
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {paths.ENV_VAR: d}), \
                mock.patch("urllib.request.urlopen", no_internet), mock.patch("builtins.print") as said:
            for settings, words, linkedin in cases:
                with self.subTest(settings=settings, words=words):
                    (Path(d) / "scanner-config.json").write_text(json.dumps(settings), encoding="utf-8-sig")
                    asked.clear()
                    setup_check.main(words)
                    self.assertEqual(any("linkedin.com" in url for url in asked), linkedin, asked)
                    self.assertIn("https://www.example.com", asked)
                    report = "\n".join(str(c.args[0]) for c in said.call_args_list if c.args)
                    self.assertEqual("LinkedIn, Greenhouse and example.com did not answer" in report, linkedin)
                    said.reset_mock()

    def test_check_with_data_dir_refused(self):
        with self.assertRaises(SystemExit):
            setup_check.main(["--check", "--data-dir", "x"])


    def test_nothing_is_written_before_a_folder_is_chosen(self):
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if k != paths.ENV_VAR}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(setup_check, "net_ok", lambda: False), \
                    mock.patch.object(paths, "_from_config", lambda: None), mock.patch.object(paths, "legacy_dir", lambda: Path(d) / "profile"):
                setup_check.main([])
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_an_existing_file_survives_the_write_check(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".write-test").write_text("mine")
            setup_check.check(Path(d))
            self.assertEqual((Path(d) / ".write-test").read_text(), "mine")


class ShareTests(unittest.TestCase):
    def test_only_files_on_the_list_are_shared(self):
        import zipfile
        import share_kit
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "kit"
            for name in ("README.md", "docs/a.md", "docs/my-salary.txt", "templates/My_Real_Resume.docx", "tools/kit_files.txt"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x")
            (root / "tools/kit_files.txt").write_text("README.md\ndocs/a.md\ntools/kit_files.txt\n")
            with mock.patch.object(share_kit, "ROOT", root), mock.patch.object(share_kit, "LIST", root / "tools/kit_files.txt"), \
                    mock.patch.object(share_kit, "data_folder_problem", lambda: None), mock.patch("builtins.print") as said, \
                    mock.patch.object(share_kit, "unchanged", lambda listed: True):
                share_kit.main()
            names = zipfile.ZipFile(Path(d) / "job-search-assistant-share.zip").namelist()
            self.assertEqual(sorted(names), ["kit/README.md", "kit/docs/a.md", "kit/tools/kit_files.txt"])
            self.assertIn("docs/my-salary.txt", str(said.call_args_list))

    def test_the_list_matches_the_repository(self):
        import share_kit
        import subprocess
        if not (share_kit.ROOT / ".git").exists():
            self.skipTest("not a git checkout")
        r = subprocess.run(["git", "-C", str(share_kit.ROOT), "ls-files"], capture_output=True, text=True)
        self.assertEqual(sorted(share_kit.kit_files()), sorted(r.stdout.split("\n")[:-1]), "run: git ls-files > tools/kit_files.txt")


class WorkflowTests(unittest.TestCase):
    """What GitHub runs for the kit."""
    WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"

    def test_no_checkout_leaves_the_key_behind(self):
        for file in sorted(self.WORKFLOWS.glob("*.yml")):
            text = file.read_text(encoding="utf-8")
            kept_off = re.findall(r"uses: actions/checkout@.*\n +with:\n +persist-credentials: false\n", text)
            self.assertEqual(len(kept_off), text.count("uses: actions/checkout@"), file.name)

    def test_a_release_waits_for_the_tests_with_the_add_ons(self):
        jobs = (self.WORKFLOWS / "release.yml").read_text(encoding="utf-8").split("\njobs:\n")[1]
        jobs = dict(zip(re.findall(r"^  (\w+):", jobs, re.M), re.split(r"^  \w+:.*\n", jobs, flags=re.M)[1:]))
        needs = re.search(r"needs: \[?([\w, ]+)\]?", jobs["publish"]).group(1)
        self.assertIn("addons", [name.strip() for name in needs.split(",")])
        job = jobs["addons"]                    # this one job: the words of another one must not count for it
        tests = re.search(r"^ +run: python -m unittest discover -s tools/tests$", job, re.M)
        self.assertTrue(tests, "the job with the add-ons runs no tests")
        for part in ("python-docx", "pypdf", "pypdfium2", "pillow"):
            self.assertIn(f"'{part}'", job[:tests.start()])
        self.assertIn("'keyring'", job)
        for name, job in jobs.items():          # the job that makes the ZIP installs nothing from outside
            if "make_release.sh" in job:
                self.assertNotIn("pip_install", job, name)

    def test_a_release_waits_for_the_tests_on_windows(self):
        jobs = (self.WORKFLOWS / "release.yml").read_text(encoding="utf-8").split("\njobs:\n")[1]
        jobs = dict(zip(re.findall(r"^  (\w+):", jobs, re.M), re.split(r"^  \w+:.*\n", jobs, flags=re.M)[1:]))
        needs = re.search(r"needs: \[?([\w, ]+)\]?", jobs["publish"]).group(1)
        self.assertIn("windows", [name.strip() for name in needs.split(",")])
        job = jobs["windows"]
        self.assertIn("runs-on: windows-latest\n", job)
        self.assertNotIn("write", job)          # it runs the code, so it may only read
        for suite in ("scanner", "tools"):      # a step each: PowerShell only reports the last command of a step
            self.assertRegex(job, rf"(?m)^ +run: python -m unittest discover -s {suite}/tests$")
        self.assertNotIn("mac", needs)          # GitHub may have no Mac for hours: the rehearsal waits for one, the release of the same commit doesn't
        self.assertIn("    if: github.ref_type == 'branch'\n    uses: ./.github/workflows/tests-mac.yml\n", jobs["mac"])
        self.assertIn("\n  workflow_call:\n", (self.WORKFLOWS / "tests-mac.yml").read_text(encoding="utf-8"))

    def test_the_page_is_tested_in_a_real_browser(self):
        job = (self.WORKFLOWS / "page.yml").read_text(encoding="utf-8")
        self.assertIn('BROWSER_TEST: "1"\n', job)          # without it all of its tests are skipped, and that looks green
        self.assertIn('-p "test_page_in_browser.py"', job)
        self.assertRegex(job, r"\n    timeout-minutes: \d\n")


if __name__ == "__main__":
    unittest.main()
