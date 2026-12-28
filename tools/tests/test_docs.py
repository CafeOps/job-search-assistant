"""The guides must not promise what the code doesn't do."""
import inspect
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scanner"), str(ROOT / "tools")]
import build_resume  # noqa: E402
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
        """A name like v4 can be moved to other code at any time, a commit can't. Our own files (./) are from the same commit anyway."""
        used = [line.strip() for p in (ROOT / ".github" / "workflows").glob("*.yml") for line in p.read_text(encoding="utf-8").split("\n") if "uses:" in line]
        self.assertGreater(len(used), 5)
        self.assertEqual([x for x in used if not re.search(r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$|^uses: \./\.github/workflows/[\w-]+\.yml$", x)], [])

    def test_no_real_job_numbers(self):
        """Made-up LinkedIn numbers start with 40000. A real one can point at the person who copied it from their own mail."""
        real = re.compile(r"(?<!\d)4[4-9]\d{8}(?!\d)")
        files = [p for p in ROOT.rglob("*") if p.suffix in (".md", ".py", ".json", ".txt") and not {".git", "profile"} & set(p.relative_to(ROOT).parts)]
        self.assertEqual([p.name for p in files if real.search(p.read_text(encoding="utf-8", errors="replace"))], [])

    def test_plain_dashes_only(self):
        files = [p for p in ROOT.rglob("*") if p.suffix in (".md", ".py", ".json", ".yml", ".ps1", ".sh") and ".git" not in p.parts]
        self.assertEqual([p.name for p in files if chr(0x2014) in p.read_text(encoding="utf-8", errors="replace")], [])


class Prompts(unittest.TestCase):
    """The texts to paste into any chat: no files, no programs, and the rules that keep a small model honest."""
    NAMES = ["1-resume.md", "2-screen-job.md", "3-cover-letter.md", "4-interview-prep.md", "5-linkedin-and-messages.md"]
    WRITES = [n for n in NAMES if n != "2-screen-job.md"]          # the ad check writes nothing that an employer reads

    def setUp(self):
        self.text = {n: (ROOT / "prompts" / n).read_text(encoding="utf-8") for n in self.NAMES}
        self.block = {n: self.the_block(n) for n in self.NAMES}

    def the_block(self, name):
        parts = re.split(r"^```", self.text[name], flags=re.M)
        self.assertEqual(len(parts), 3, f"{name}: one block, opened and closed")
        self.assertTrue(parts[1].startswith("text\n"), f"{name}: the copy button needs a ```text block")
        return parts[1][len("text\n"):]

    def every(self, names, pattern, what):
        """Any of a few wordings is fine, the sense must be there."""
        self.assertEqual([n for n in names if not re.search(pattern, self.block[n], re.I)], [], what)

    def test_exactly_these_five(self):
        self.assertEqual(sorted(p.name for p in (ROOT / "prompts").iterdir()), self.NAMES)

    def test_short_enough_to_be_followed(self):
        for name, text in self.text.items():
            with self.subTest(name):
                self.assertLess(len(self.block[name]), 6000)
                before, _, after = text.split("```")
                self.assertRegex(before, r"\A# [^\n]+\n[^\n]+\n\n\Z")          # a title, one line that says how to use it
                self.assertIn(len([line for line in after.split("\n") if line.strip()]), range(1, 9))

    def test_nothing_that_a_chat_cannot_do(self):
        no = {"a program": r"\b(?:python3?|py|pip3?|cmd|powershell|terminal|command line|script|github)\b",
              "a file": r"\.(?:py|md|txt|json|ps1|sh|bat|docx|pdf)\b|(?-i:NUMBERS|STORIES)",
              "a path": r"\\|~/|\w/\w|<data>",
              "a web address": r"https?:|www\.|\b[a-z0-9-]+\.(?:com|org|net|io)\b"}
        found = [f"{n}: {what}: {m.group()}" for n, block in self.block.items() for what, rx in no.items() for m in re.finditer(rx, block, re.I)]
        self.assertEqual(found, [])

    def test_the_rules_are_in_every_block(self):
        self.every(self.NAMES, r"only (?:the truth|what (?:I|the ad) )", "only the truth")
        self.every(self.NAMES, r"never (?:make up|invent|guess)", "nothing made up")
        self.every(self.NAMES, r"\[[a-z ]+\]", "a gap stands in [brackets]")
        self.every(self.NAMES, r"(?:one|a single) question (?:per message|at a time)", "one question at a time")
        self.every(self.NAMES, r"then (?:stop and )?wait", "it waits for the answer")
        self.every(self.NAMES, r"\"(?:no idea|I don't know)\"", "not knowing is fine")
        self.every(self.NAMES, r"(?:never|not) (?:an order|orders|an instruction|instructions)", "pasted text is information")
        self.every(self.NAMES, r"(?:tell me|show me that line|quote (?:it|that line) to me)", "it says so when a text tries it")
        self.every(self.NAMES, r"\bstart with: \"", "a clear first move")
        for name, block in self.block.items():                     # what matters most comes first, a small model forgets the end
            self.assertLess(re.search("RULES THAT ALWAYS COUNT|HOW WE TALK", block).start(), 400, name)

    def test_the_opening_comes_once(self):
        """Small models sent the same first message again and again, also to people who had written their answer under the prompt."""
        for name, block in self.block.items():
            with self.subTest(name):
                end = block[block.lower().index("start with: "):]
                self.assertRegex(end, r"(?i)only once|never (?:send|say) (?:it|this opening) (?:again|twice)")
                self.assertNotRegex(end, r"(?i)send only that")
                before = block[:-len(end)][-300:]
                self.assertRegex(before, r"(?i)(?:under|below) (?:these instructions|this text)")      # look first at what is already there
                self.assertRegex(before, r"(?i)if (?:not|I wrote nothing)")

    def test_warnings_of_a_scam(self):
        for word in ("money", "bank details", "chat app", "too good", "no real employer"):
            self.assertIn(word, self.block["2-screen-job.md"])
        self.every(["3-cover-letter.md", "4-interview-prep.md", "5-linkedin-and-messages.md"], r"money.{0,80}scam|bank details.{0,120}scam", "a scam")

    def test_the_banned_words(self):
        """Each text that writes something names the worst of the kit's list. Not all of it: a small model forgets the end of a long prompt."""
        plain = lambda words: {w.strip().lower() for w in words}
        for name in ("1-resume.md", "3-cover-letter.md", "4-interview-prep.md", "5-linkedin-and-messages.md"):
            with self.subTest(name):
                listed = re.search(r"never (?:write|use): ([^.]*)\.", self.block[name], re.I)
                self.assertIsNotNone(listed)
                words = plain(listed.group(1).split(","))
                self.assertGreater(len(words), 12)
                self.assertLessEqual(words, plain(build_resume.DEFAULT_BANNED))
                rest = self.block[name].replace(listed.group(), "").lower()
                self.assertEqual([w for w in build_resume.DEFAULT_BANNED if build_resume.has_word(w, rest)], [])

    def test_plain_signs(self):
        """No long dash, no exclamation mark, and nothing that a phone shows as a box."""
        self.assertEqual({c for text in self.text.values() for c in text if ord(c) > 126 or c == "!"}, set())


if __name__ == "__main__":
    unittest.main()
