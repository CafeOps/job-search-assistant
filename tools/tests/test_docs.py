"""The guides must not promise what the code doesn't do."""
import inspect
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scanner"), str(ROOT / "tools")]
import jobscan  # noqa: E402
import linkedin_jobs  # noqa: E402
from engine import store  # noqa: E402
from engine.settings import KNOWN, Settings  # noqa: E402

GUIDES = [p for p in ROOT.rglob("*.md") if not {"profile", ".git"} & set(p.relative_to(ROOT).parts)]
TEXT = {p: p.read_text(encoding="utf-8") for p in GUIDES}


class Guides(unittest.TestCase):
    def test_files_they_name_exist(self):
        named = re.compile(r"(?<![\w/<])((?:docs|tools|scanner|templates|examples)[/\\\\][\w./\\\\-]+\.(?:md|py|sh|ps1|json|txt|docx))")
        missing = [f"{p.name}: {m}" for p, text in TEXT.items() if p.name != "CHANGELOG.md" for m in named.findall(text)
                   if not (ROOT / m.replace("\\", "/")).exists()]
        self.assertEqual(missing, [])

    def test_commands_they_give_exist(self):
        parsers = {"jobscan.py": jobscan.build_parser(), "linkedin_jobs.py": linkedin_jobs.build_parser()}
        wrong = []
        for p, text in TEXT.items():
            for script, parser in parsers.items():
                known = {o for a in parser._actions for o in a.option_strings}
                for line in re.findall(rf"{re.escape(script)}([^`\n]*)", text):
                    wrong += [f"{p.name}: {script} {flag}" for flag in re.findall(r"(?<![\w-])--[a-z-]+", line) if flag not in known]
        self.assertEqual(wrong, [])

    def test_every_setting_is_explained(self):
        guide = TEXT[ROOT / "docs" / "06-daily-scan.md"] + (ROOT / "scanner" / "config.example.json").read_text(encoding="utf-8")
        rarely_needed = {"exclude_levels", "require_pay", "accept_language", "workday_cap", "outbox_max_days", "log_days", "connections_file"}
        self.assertEqual([k for k in sorted(KNOWN - rarely_needed) if k not in guide], [])

    def test_the_first_file_stays_short(self):
        self.assertLess(len(TEXT[ROOT / "AGENTS.md"]), 16000)       # every session reads it, and it costs the user's plan

    def test_every_download_is_a_release(self):
        """The checksum on a release's page is worth nothing when the links lead to the newest state of main."""
        files = {**TEXT, **{p: p.read_text(encoding="utf-8") for p in (ROOT / "tools").glob("*.py")}}
        got = {(p.name, url) for p, text in files.items() for url in re.findall(r"https://[^\s)\"'`]*CafeOps/job-search-assistant/[^\s)\"'`]*", text)}
        self.assertEqual([x for x in got if re.search(r"/archive/|/zipball|/tarball|githubusercontent\.com/CafeOps/job-search-assistant/main/", x[1])], [])
        names = {url.rsplit("/", 1)[1] for _, url in got if "/releases/latest/download/" in url}
        self.assertEqual(names, {"job-search-assistant.zip"})
        self.assertIn('ZIP="job-search-assistant.zip"', (ROOT / "tools" / "make_release.sh").read_text(encoding="utf-8"))
        number = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        single = {url.split("/")[5] for _, url in got if "raw.githubusercontent.com" in url}
        self.assertEqual(single, {f"v{number}"})
        self.assertTrue(TEXT[ROOT / "CHANGELOG.md"].split("\n## ")[1].startswith(number))

    def test_how_long_things_are_kept(self):
        """The table in SECURITY.md against the numbers in the code."""
        part = TEXT[ROOT / "SECURITY.md"].split("## How long it keeps things")[1].split("\n## ")[0]
        said = {what: days for what, days in re.findall(r"^\| (.+?) \| (?:about )?(\d+ \w+)", part, re.M)}
        number = lambda start: next(v for k, v in said.items() if k.startswith(start))
        s = Settings({})
        self.assertEqual(number("The full text of ads"), f"{store.POSTING_DAYS} days")
        self.assertEqual(store.READ_DAYS, store.POSTING_DAYS)
        self.assertEqual(number("The log"), f"{round(s.log_days / 30)} months")
        self.assertEqual(number("Jobs that wait"), f"{s.outbox_days} days")
        self.assertEqual(number("Ads that it could not open"), f"{inspect.signature(store.Store.save_unread).parameters['days'].default} days")

    def test_the_parts_that_github_builds_with_are_exact(self):
        """A name like v4 can be moved to other code at any time, a commit can't."""
        used = [line.strip() for p in (ROOT / ".github" / "workflows").glob("*.yml") for line in p.read_text(encoding="utf-8").split("\n") if "uses:" in line]
        self.assertGreater(len(used), 5)
        self.assertEqual([x for x in used if not re.search(r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$", x)], [])

    def test_no_real_job_numbers(self):
        """Made-up LinkedIn numbers start with 40000. A real one can point at the person who copied it from their own mail."""
        real = re.compile(r"(?<!\d)4[4-9]\d{8}(?!\d)")
        files = [p for p in ROOT.rglob("*") if p.suffix in (".md", ".py", ".json", ".txt") and not {".git", "profile"} & set(p.relative_to(ROOT).parts)]
        self.assertEqual([p.name for p in files if real.search(p.read_text(encoding="utf-8", errors="replace"))], [])

    def test_plain_dashes_only(self):
        files = [p for p in ROOT.rglob("*") if p.suffix in (".md", ".py", ".json", ".yml", ".ps1", ".sh") and ".git" not in p.parts]
        self.assertEqual([p.name for p in files if chr(0x2014) in p.read_text(encoding="utf-8", errors="replace")], [])


if __name__ == "__main__":
    unittest.main()
