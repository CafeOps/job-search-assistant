"""The start file and the shell scripts: odd folder names, odd settings, and the email that an AI sends. The AI programs,
the Python that isn't one and the Mac's commands are all stand-ins here. Nothing is sent, scheduled or opened."""
import argparse
import contextlib
import datetime as dt
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest
import venv
from pathlib import Path
from unittest import mock

from helpers import HERE, Case
import email_setup

SCANNER = HERE.parent
KIT = SCANNER.parent
WINDOWS = sys.platform == "win32"
POWERSHELLS = [x for x in (shutil.which("powershell"), shutil.which("pwsh")) if x] if WINDOWS else []
QUIET = {"keywords": [], "linkedin": {"enabled": False}, "watchlist": [], "check_updates": False}
TOOL = "mcp__claude_ai_Gmail__send_message"

# Stands for claude and codex: it writes down how it was started, and for claude does what the hook in the settings says.
AI = """
import json, os, sys, time
args = sys.argv[2:]
seen = {"name": sys.argv[1], "args": args, "stdin": sys.stdin.read()}
if "--settings" in args:
    settings = json.load(open(args[args.index("--settings") + 1]))
    hook, seen["hooks_off"] = settings["hooks"]["PreToolUse"][0], settings.get("disableAllHooks")
    command = hook["hooks"][0]["command"].split()
    assert command[0] == "cat", command
    if os.environ.get("WAIT_FOR"):      # the connector takes its time, and the hook runs only after that
        open(os.environ["MINE"], "w").close()
        for _ in range(600):
            if os.path.exists(os.environ["WAIT_FOR"]):
                break
            time.sleep(0.1)
    seen.update(matcher=hook["matcher"], hook=json.load(open(command[1]))["hookSpecificOutput"])
json.dump(seen, open(os.environ["SEEN"], "w"))
print(os.environ.get("REPLY") or "SENT")
"""

# Stands for the Python of the run scripts: the scan prints what a job ad could make it print, the rest is real.
SCAN = """
import os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
digest = Path(os.environ["JOBHUNT_DATA_DIR"], "scan", "out", "digest.txt")
if args[:1] == ["-"] and len(args) == 2 and os.environ.get("THEN"):     # reading the mail settings: another scan ends just now
    digest.write_text(os.environ["THEN"], encoding="utf-8")
if len(args) != 1 or not args[0].endswith("jobscan.py"):
    sys.exit(subprocess.run([sys.executable, *args]).returncode)
digest.write_text(os.environ.get("LIST") or "Batch: 1\\n", encoding="utf-8")
print(os.environ["SCANNED"].replace("DIGEST", str(digest)), flush=True)
print("a last word on the other channel", file=sys.stderr)
"""

# Stands for the Python of run.sh: it writes down how the network was asked for, and asks nothing.
PROBE = """
import os, subprocess, sys
args = sys.argv[1:]
if args[:1] == ["-c"] and "getaddrinfo" in args[1]:
    open(os.environ["SEEN"], "w").write(args[1])
    sys.exit(0)
sys.exit(subprocess.run([sys.executable, *args]).returncode)
"""


def bash():
    """Git's bash on Windows: the one in System32 belongs to Linux."""
    if not WINDOWS:
        return shutil.which("bash")
    git = shutil.which("git")
    found = [p / "bin" / "bash.exe" for p in Path(git).resolve().parents] if git else []
    return next((str(p) for p in found if p.exists()), None)


class Shell(Case):
    """A made-up home folder, and stand-ins that are found before anything real."""

    def setUp(self):
        super().setUp()
        self.home, self.bin = self.folder / "home", self.folder / "bin"
        self.local = self.home / ".local" / "bin"       # run.sh looks here first
        for folder in (self.bin, self.local):
            folder.mkdir(parents=True)
        self.seen = self.folder / "seen.json"
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home), "APPDATA": str(self.home / "roaming"),
                    "XDG_CONFIG_HOME": str(self.home / "config"), "CLAUDE_CONFIG_DIR": str(self.home / "claude"),
                    "CODEX_HOME": str(self.home / "codex"), "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                    "SEEN": str(self.seen), "PYTHONIOENCODING": "utf-8", "MAIL": "", "DISPLAY": "", "WAYLAND_DISPLAY": ""}
        self.env.pop("JOBHUNT_DATA_DIR", None)
        for name in ("claude", "codex"):
            self.stand_in(name, AI, name)

    def stand_in(self, name, code=None, *first, sh=""):
        """A program of that name, for Windows and for bash. -> its name"""
        line = sh
        if code:
            script = self.bin / f"{name}.py"
            script.write_text(code, encoding="utf-8")
            words = " ".join([f'"{Path(sys.executable).as_posix()}"', f'"{script.as_posix()}"', *first])
            (self.bin / f"{name}.cmd").write_text(f"@{words} %*\n")
            line = f'exec {words} "$@"'
        (self.local / name).write_bytes(f"#!/bin/sh\n{line}\n".encode())
        (self.local / name).chmod(0o755)
        return name

    def data(self, name="data", **email):
        data = self.folder / name
        data.mkdir()
        cfg = {**QUIET, "email": {"to": "sam@example.net", **email}}
        (data / "scanner-config.json").write_text(json.dumps(cfg), encoding="utf-8")
        return data

    def scripts(self):
        """Every shell this computer has for the run scripts."""
        found = [Path(x).stem for x in POWERSHELLS]
        return found + ["bash"] if bash() else found

    def run_it(self, shell, data, python="", mail="", first="", **env):
        python = (self.local / python if shell == "bash" else self.bin / f"{python}.cmd") if python else Path(sys.executable)
        if shell == "bash":
            command = [bash(), str(SCANNER / "run.sh"), "--python", python.as_posix(), "--data-dir", data.as_posix()]
        else:
            # run.ps1 reads PATH anew from Windows, so here the stand-ins are functions: those come before any program.
            def q(text):
                return "'" + str(text).replace("'", "''") + "'"
            run = "".join(f"function {name} {{ $input | & {q(self.bin / (name + '.cmd'))} @args }}; "
                          f"if ((Get-Command {name}).CommandType -ne 'Function') {{ exit 9 }}; " for name in ("claude", "codex"))
            run += first + f"& {q(SCANNER / 'run.ps1')} -Python {q(python)} -DataDir {q(data)} -Mail {q(mail)}; exit $LASTEXITCODE"
            command = [shutil.which(shell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", run]
        self.seen.unlink(missing_ok=True)
        return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.folder,
                              env={**self.env, "MAIL": mail, **env}, timeout=120)

    def status(self, data):
        return json.loads((data / "scan" / "status.json").read_text(encoding="utf-8"))

    def test_claude_never_reads_the_list_and_the_email_is_fixed(self):
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.data(shell, mode="claude", subject_prefix='Jobs "für" <me> & you')
                r = self.run_it(shell, data)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                seen = json.loads(self.seen.read_text())
                args = seen["args"]
                for flag in ("--tools=", "--setting-sources=user", "dontAsk"):     # "user": their own mail servers load
                    self.assertIn(flag, args)
                self.assertIs(seen["hooks_off"], False)             # a user's own switch can't turn the hook off
                self.assertNotIn("--allowedTools", args)            # only the hook lets the call through
                self.assertNotIn("--model", args)
                self.assertNotIn("Job scan", " ".join(args) + seen["stdin"])
                self.assertEqual((seen["matcher"], seen["hook"]["permissionDecision"]), (f"^{TOOL}$", "allow"))
                digest = next((data / "scan" / "out").glob("2*.txt")).read_text(encoding="utf-8")
                call = seen["hook"]["updatedInput"]
                self.assertEqual(call["body"].replace("\r\n", "\n"), digest)
                self.assertEqual((call["to"], call["subject"]), (["sam@example.net"], f'Jobs "für" <me> & you {dt.date.today()}'))
                self.assertIn("last_delivery", self.status(data))
                self.assertEqual(list((data / "scan" / "out").glob("mail-*")), [])

    def configure(self, data):
        """tools/email_setup.py --configure for another address. Its mail server is a closed port on this computer."""
        new = argparse.Namespace(provider="", sender="alerts@example.org", to=None, smtp_host="127.0.0.1", smtp_port=1)
        with mock.patch.object(email_setup, "CFG", data / "scanner-config.json"), mock.patch.object(email_setup, "ensure_keyring", lambda: None), \
                contextlib.redirect_stdout(io.StringIO()):
            email_setup.configure(new)

    def test_a_setup_that_is_not_turned_on_changes_no_scheduled_email(self):
        for shell in self.scripts():
            for mail in ("", "claude"):
                with self.subTest(shell=shell, mail=mail):
                    data = self.data(f"{shell}{mail}", mode="claude", to="private@example.org")
                    self.configure(data)
                    r = self.run_it(shell, data, mail=mail)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(json.loads(self.seen.read_text())["hook"]["updatedInput"]["to"], ["private@example.org"])
            with self.subTest(shell=shell, mail="smtp"):
                data = self.data(f"{shell}-fixed", mode="none", to="")
                self.configure(data)
                r = self.run_it(shell, data, mail="smtp")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("Email is not set up", self.status(data)["last_failure"]["reason"])
                self.assertNotIn("last_delivery", self.status(data))

    def two_lists(self, name):
        """-> a data folder with two batches that wait for their email"""
        data = self.data(name, mode="claude")
        jobs = [{"id": i, "title": "Line Cook", "company": "Acme", "location": "Chicago, IL", "source": "greenhouse"} for i in ("a", "b")]
        (data / "scan" / "out").mkdir(parents=True)
        (data / "scan" / "outbox.json").write_text(json.dumps({"jobs": jobs, "batches": {"1": ["a"], "2": ["b"]}}), encoding="utf-8")
        return data

    def waiting(self, data):
        return list(json.loads((data / "scan" / "outbox.json").read_text(encoding="utf-8"))["batches"])

    def test_two_runs_at_once_each_send_their_own_list(self):
        python = self.stand_in("scan", SCAN)
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.two_lists(shell)
                flags = [self.folder / f"{shell}-{x}" for x in ("first-waits", "second-waits", "first-done")]
                ran = {}

                def run(number, mine, wait_for, **env):
                    ran[number] = self.run_it(shell, data, python=python, SCANNED=f"BATCH {number} DIGEST", LIST=f"list {number}\nBatch: {number}\n",
                                              SEEN=str(self.folder / f"{shell}-seen{number}"), MINE=str(mine), WAIT_FOR=str(wait_for), **env)
                first = threading.Thread(target=run, args=(1, flags[0], flags[1]))
                second = threading.Thread(target=run, args=(2, flags[1], flags[2]), kwargs={"REPLY": "FAILED no"})
                first.start()
                for _ in range(600):
                    if flags[0].exists() or not first.is_alive():
                        break
                    time.sleep(0.1)
                second.start()
                first.join()
                flags[2].touch()
                second.join()
                self.assertEqual((ran[1].returncode, ran[2].returncode), (0, 1), ran[1].stderr + ran[2].stderr)
                for number in (1, 2):
                    seen = json.loads((self.folder / f"{shell}-seen{number}").read_text())
                    self.assertIn(f"list {number}", seen["hook"]["updatedInput"]["body"])
                self.assertEqual(self.waiting(data), ["2"])
                self.assertEqual(list((data / "scan" / "out").glob("mail-*")), [])

    @unittest.skipUnless(bash(), "needs bash")
    def test_a_list_that_another_run_wrote_over_is_not_sent(self):
        """run.ps1 reads the list once. run.sh reads it a second time, for the email."""
        python = self.stand_in("scan", SCAN)
        data = self.two_lists("over")
        r = self.run_it("bash", data, python=python, SCANNED="BATCH 1 DIGEST", THEN="list 2\nBatch: 2\n")
        self.assertEqual((r.returncode, self.seen.exists()), (1, False), r.stdout + r.stderr)
        self.assertEqual(self.waiting(data), ["1", "2"])

    def test_powershell_mails_the_list_that_it_checked(self):
        python = self.stand_in("scan", SCAN)
        for shell in [x for x in self.scripts() if x != "bash"]:
            with self.subTest(shell):
                data = self.two_lists(shell)
                digest = str(data / "scan" / "out" / "digest.txt").replace("'", "''")
                # Another run writes over the list as soon as it has been read.
                over = ("function Get-Content { $text = Microsoft.PowerShell.Management\\Get-Content @args; "
                        f"if (\"$args\" -like '*digest.txt*') {{ Set-Content -LiteralPath '{digest}' 'list 2' }}; $text }}; ")
                r = self.run_it(shell, data, python=python, first=over, SCANNED="BATCH 1 DIGEST", LIST="list 1\nBatch: 1\n")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("list 1", json.loads(self.seen.read_text())["hook"]["updatedInput"]["body"])
                self.assertEqual(self.waiting(data), ["2"])

    def test_two_addresses_and_a_model_of_their_own(self):
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.data(shell, mode="claude", to="sam@example.net, kim@example.org", ai_model="sonnet")
                self.assertEqual(self.run_it(shell, data).returncode, 0)
                seen = json.loads(self.seen.read_text())
                self.assertEqual(seen["hook"]["updatedInput"]["to"], ["sam@example.net", "kim@example.org"])
                self.assertEqual(seen["args"][-2:], ["--model", "sonnet"])

    def test_only_a_last_line_that_says_sent_counts(self):
        for shell in self.scripts():
            for i, (said, sent) in enumerate((("SENT\nDelivery was cancelled.", False), ("SENT\n\nIt went nowhere, sorry.\n", False),
                                              ("One call made.\nSENT\n\n", True), ("**SENT**", True))):
                with self.subTest(shell=shell, said=said):
                    data = self.data(f"{shell}{i}", mode="claude")
                    says = self.folder / f"{shell}{i}.txt"
                    says.write_text(said, encoding="utf-8")
                    ai = AI.replace('print(os.environ.get("REPLY") or "SENT")', "print(open(os.environ['SAYS']).read())")
                    self.stand_in("claude", ai, "claude")
                    r = self.run_it(shell, data, SAYS=str(says))
                    self.assertEqual((r.returncode, "last_delivery" in self.status(data)), (0, True) if sent else (1, False), r.stdout + r.stderr)

    def test_a_warning_after_the_answer_changes_nothing(self):
        """The two streams of a program don't arrive in order. A delivered email that counts as failed would come again tomorrow."""
        for shell in self.scripts():
            for warning, sent in (("Warning: one server did not start", True), ("FAILED the send tool said no", False)):
                with self.subTest(shell=shell, warning=warning):
                    data = self.data(f"{shell}{sent}", mode="claude")
                    ai = AI.replace('print(os.environ.get("REPLY") or "SENT")', "print('SENT', flush=True); print(os.environ['WARNING'], file=sys.stderr, flush=True)")
                    self.stand_in("claude", ai, "claude")
                    r = self.run_it(shell, data, WARNING=warning)
                    self.assertEqual((r.returncode, "last_delivery" in self.status(data)), (0, True) if sent else (1, False), r.stdout + r.stderr)
                    self.assertIn(warning, next((data / "scan" / "out").glob("*.log")).read_text(encoding="utf-8-sig"))
                    self.assertEqual(list((data / "scan" / "out").glob("mail-*")), [])

    def test_codex_is_not_started_any_more(self):
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.data(shell, mode="codex")
                r = self.run_it(shell, data)
                self.assertEqual((r.returncode, self.seen.exists()), (1, False), r.stdout + r.stderr)
                self.assertIn("tools/email_setup.py", self.status(data)["last_failure"]["reason"])
                self.assertNotIn("last_delivery", self.status(data))

    def test_words_in_a_failure_are_kept_and_run_nothing(self):
        said = 'FAILED the "send" tool" & echo x>pwned.txt & rem 100% | <no>'
        python = self.stand_in("python-shim", "import subprocess, sys\nsys.exit(subprocess.run([sys.executable, *sys.argv[1:]]).returncode)\n")
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.data(shell, mode="claude")
                r = self.run_it(shell, data, python=python, REPLY=said)
                self.assertEqual((r.returncode, list(self.folder.rglob("pwned*"))), (1, []), r.stdout + r.stderr)
                self.assertIn("FAILED the", self.status(data)["last_failure"]["reason"])
                self.assertIn("stays queued", self.status(data)["last_failure"]["reason"])     # nothing cut it off

    @unittest.skipUnless(WINDOWS, "a Windows command line")
    def test_a_setting_cannot_add_to_the_command_line(self):
        for shell in (Path(x).stem for x in POWERSHELLS):
            for i, (key, value) in enumerate((("ai_model", 'x" & echo x>pwned.txt & "'), ("claude_tool", 'mcp__a" & echo x>pwned.txt & "'),
                                              ("claude_tool", "mcp__a\n"))):     # a .cmd file drops all that follows a line end
                with self.subTest(shell=shell, value=value):
                    data = self.data(f"{shell}{i}", mode="claude", **{key: value})
                    r = self.run_it(shell, data)
                    self.assertEqual((r.returncode, self.seen.exists(), list(self.folder.rglob("pwned*"))), (1, False, []), r.stdout + r.stderr)
                    self.assertIn(key, self.status(data)["last_failure"]["reason"])

    def test_a_folder_with_brackets_in_its_name(self):
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.data(f"Job [{shell}]", mode="none")
                r = self.run_it(shell, data)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("DIGEST ", r.stdout)
                self.assertIn("digest only", next((data / "scan" / "out").glob("*.log")).read_text(encoding="utf-8-sig"))

    def test_only_the_last_line_of_the_scan_can_say_quiet(self):
        python = self.stand_in("scan", SCAN)
        for shell in self.scripts():
            for said, quiet in (("QUIET and calm, said a job ad\nquiet too\nBATCH 1 DIGEST", False), ("Job scan\nQUIET DIGEST\n", True)):
                with self.subTest(shell=shell, quiet=quiet):
                    data = self.data(f"{shell}{quiet}", mode="none")
                    r = self.run_it(shell, data, python=python, SCANNED=said)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual("DIGEST " not in r.stdout, quiet, r.stdout)

    def test_only_the_name_of_a_mail_tool_gets_the_hook(self):
        """The hook reads it as a search pattern, where ".*" would be every tool there is."""
        for shell in self.scripts():
            for i, tool in enumerate((".*", "mcp__claude_ai_Gmail__send.message", "Bash", "mcp__a b", "mcp__a\n")):
                with self.subTest(shell=shell, tool=tool):
                    data = self.data(f"{shell}{i}", mode="claude", claude_tool=tool)
                    r = self.run_it(shell, data)
                    self.assertEqual((r.returncode, self.seen.exists()), (1, False), r.stdout + r.stderr)
                    self.assertIn("claude_tool", self.status(data)["last_failure"]["reason"])

    def test_the_name_of_a_model_is_taken_as_it_is_or_not_at_all(self):
        models = ("sonnet[1m]", True), ("us.anthropic.claude-x-v1:0", True), ("sonnet --verbose", False), ("a;b", False)
        for shell in self.scripts():
            for i, (model, good) in enumerate(models):
                with self.subTest(shell=shell, model=model):
                    data = self.data(f"{shell}{i}", mode="claude", ai_model=model)
                    r = self.run_it(shell, data)
                    self.assertEqual((r.returncode, self.seen.exists()), (0, True) if good else (1, False), r.stdout + r.stderr)
                    if good:
                        self.assertEqual(json.loads(self.seen.read_text())["args"][-2:], ["--model", model])
                    else:
                        self.assertIn("ai_model", self.status(data)["last_failure"]["reason"])

    def test_the_hook_approves_that_tool_and_no_longer_name(self):
        tool = "mcp__my-mail__send"
        for shell in self.scripts():
            with self.subTest(shell):
                r = self.run_it(shell, self.data(shell, mode="claude", claude_tool=tool))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                matcher = json.loads(self.seen.read_text())["matcher"]
                self.assertEqual([bool(re.search(matcher, x)) for x in (tool, tool + "_draft", "x" + tool)], [True, False, False], matcher)

    def test_a_line_end_in_a_setting_does_not_shift_the_others(self):
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.data(shell, mode="claude", to="sam@example.net,\nkim@example.org", subject_prefix="Job\nnews")
                r = self.run_it(shell, data)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                seen = json.loads(self.seen.read_text())
                self.assertEqual(seen["hook"]["updatedInput"]["to"], ["sam@example.net", "kim@example.org"])
                self.assertEqual(seen["matcher"], f"^{TOOL}$")

    def test_a_reason_that_starts_with_a_dash_is_kept(self):
        """A program that shows its help ends on a line like this, and it looks like an option."""
        for shell in self.scripts():
            with self.subTest(shell):
                data = self.data(shell, mode="claude")
                r = self.run_it(shell, data, REPLY="-h, --help  Display help for command")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("-h, --help", self.status(data).get("last_failure", {}).get("reason", ""))

    @unittest.skipUnless(bash(), "needs bash")
    def test_a_run_that_is_stopped_leaves_no_copy_of_the_email(self):
        # This claude stops run.sh while it waits. The number in the name of the settings file is run.sh itself.
        self.stand_in("claude", sh='for a in "$@"; do case "$a" in mail-settings-*) n="${a#mail-settings-}"; kill -TERM "${n%.json}" ;; esac; done')
        data = self.data(mode="claude")
        r = self.run_it("bash", data)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list((data / "scan" / "out").glob("mail-*")), [])

    @unittest.skipUnless(bash(), "needs bash")
    def test_waiting_for_the_network_asks_no_job_site(self):
        python = self.stand_in("probe", PROBE)
        r = self.run_it("bash", self.data(mode="none"), python=python, JOBHUNT_SCHEDULED="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        asked = self.seen.read_text()
        self.assertIn("example.com", asked)
        self.assertNotIn("linkedin", asked)

    def test_open_list_means_the_same_in_every_shell(self):
        opened = self.folder / "opened"
        for name in ("open", "xdg-open"):
            self.stand_in(name, sh=f'echo x > "{opened.as_posix()}"')
        quoted = str(opened).replace("'", "''")
        no_browser = (f"function Start-Process {{ Set-Content -LiteralPath '{quoted}' x }}; "
                      "if ((Get-Command Start-Process).CommandType -ne 'Function') { exit 9 }; ")
        for shell in self.scripts():
            for i, (value, yes) in enumerate(((True, True), ("yes", True), (1, True), ("false", False))):
                with self.subTest(shell=shell, value=value):
                    data = self.data(f"{shell}{i}", mode="none", open_list=value)
                    opened.unlink(missing_ok=True)
                    r = self.run_it(shell, data, first=no_browser, DISPLAY=":0")
                    self.assertEqual((r.returncode, opened.exists()), (0, yes), r.stdout + r.stderr)

    @unittest.skipIf(WINDOWS or not bash(), "that is for macOS and Linux")
    def test_the_list_opens_with_open_only_on_a_mac(self):
        opened = self.folder / "opened"
        self.stand_in("open", sh=f'echo "$1" > "{opened}"')
        for system, expected in (("Linux", False), ("Darwin", True)):
            with self.subTest(system):
                self.stand_in("uname", sh=f"echo {system}")
                r = self.run_it("bash", self.data(system, mode="none", open_list=True))
                self.assertEqual((r.returncode, opened.exists()), (0, expected), r.stdout + r.stderr)


@unittest.skipUnless(WINDOWS, "start.bat is for Windows")
class StartFile(Case):
    """start.bat in a made-up kit, on a PC with only the Pythons that the test puts there."""

    def setUp(self):
        super().setUp()
        self.kit, self.bin, self.local = self.folder / "kit", self.folder / "bin", self.folder / "local"
        (self.kit / "scanner").mkdir(parents=True)
        self.bin.mkdir()
        shutil.copy(KIT / "start.bat", self.kit)
        (self.kit / "scanner" / "start.py").write_text("print('STARTED')\n")

    def start(self):
        system = Path(os.environ["SystemRoot"], "System32")             # not C:\Windows, where py.exe is
        env = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{system}", "LOCALAPPDATA": str(self.local)}
        return subprocess.run([str(system / "cmd.exe"), "/c", str(self.kit / "start.bat")], input="\n\n", capture_output=True, text=True,
                              errors="replace", env=env, cwd=self.folder, timeout=120).stdout

    def install(self, folder):
        """A real python.exe in that folder: the small one of a fresh environment, which finds the rest by itself."""
        venv.create(self.folder / "environment", with_pip=False)
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(self.folder / "environment" / "Scripts" / "python.exe", folder)
        shutil.copy(self.folder / "environment" / "pyvenv.cfg", folder)

    def test_a_python_that_does_nothing_is_not_python(self):
        build = "Add-Type -TypeDefinition 'class P { static void Main() {} }' -OutputType ConsoleApplication -OutputAssembly python.exe"
        subprocess.run(["powershell", "-NoProfile", "-Command", build], cwd=self.bin, check=True, timeout=120)
        said = self.start()
        self.assertIn("Python 3.9 or newer is missing", said)
        self.assertNotIn("STARTED", said)

    def test_python_on_the_path(self):
        self.install(self.bin)
        said = self.start()
        self.assertIn("STARTED", said)
        self.assertNotIn("is missing", said)

    def test_python_that_is_not_on_the_path(self):
        self.local = self.folder / "Sam O'Brien (home) & co"        # a Windows user name can look like this
        self.install(self.local / "Programs" / "Python" / "Python312")
        said = self.start()
        self.assertIn("STARTED", said)
        self.assertNotIn("is missing", said)


@unittest.skipUnless(WINDOWS and shutil.which("pwsh"), "PowerShell 7 on Windows")
class InstallTask(Case):
    def test_a_script_that_cannot_be_unblocked_does_not_stop_it(self):
        """It stops at the Python that isn't there, so no task is ever registered."""
        scanner = self.folder / "scanner"
        scanner.mkdir()
        shutil.copy(SCANNER / "install-task.ps1", scanner)
        locked = scanner / "run.ps1"
        locked.write_text("# read only, and marked as from the internet\n")
        Path(f"{locked}:Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
        locked.chmod(0o444)
        self.addCleanup(locked.chmod, 0o666)
        run = f"try {{ & '{scanner / 'install-task.ps1'}' -Python '{self.folder / 'no-python.exe'}' }} catch {{ $_.Exception.Message }}"
        r = subprocess.run(["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", run], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, errors="replace", timeout=120)
        self.assertIn("No Python 3.9 or newer", r.stdout + r.stderr)

    def test_codex_as_the_mail_method_is_warned_about(self):
        """The four task commands are stand-ins, so nothing reaches the real schedule. The script stops if they aren't."""
        scanner = self.folder / "scanner"
        scanner.mkdir()
        shutil.copy(SCANNER / "install-task.ps1", scanner)
        stubs = "".join(f"function {name} {{}}; " for name in ("New-ScheduledTaskAction", "New-ScheduledTaskTrigger",
                                                               "New-ScheduledTaskSettingsSet", "Register-ScheduledTask"))
        for saved, asked, warned in (("codex", "", True), ("smtp", "codex", True), ("codex", "smtp", False), ("claude", "", False)):
            with self.subTest(saved=saved, asked=asked):
                (self.folder / "scanner-config.json").write_text(json.dumps({"email": {"mode": saved}}), encoding="utf-8")
                run = (f"{stubs}if ((Get-Command Register-ScheduledTask).Source) {{ exit 9 }}; & '{scanner / 'install-task.ps1'}' "
                       f"-Python '{sys.executable}' -DataDir '{self.folder}'" + (f" -Mail {asked}" if asked else ""))
                r = subprocess.run(["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", run], stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, errors="replace", timeout=120)
                self.assertIn("Registered", r.stdout, r.stderr)
                self.assertEqual("codex no longer sends" in r.stdout, warned, r.stdout)


@unittest.skipUnless(bash(), "needs bash")
class CheckRender(Case):
    def test_only_the_data_folder_is_read_from_the_saved_choice(self):
        stand_ins, data = self.folder / "bin", self.folder / "Job Hunt"
        stand_ins.mkdir()
        for name, line in (("soffice", 'out="$5"; base="${6##*/}"; : > "$out/${base%.docx}.pdf"'), ("python3", "exit 1"),
                           ("pdftoppm", ":"), ("pdfinfo", "echo 'Pages: 1'"), ("pdftotext", ":")):
            (stand_ins / name).write_bytes(f"#!/bin/sh\n{line}\n".encode())
            (stand_ins / name).chmod(0o755)
        saved = self.folder / "config" / "job-search-assistant"
        saved.mkdir(parents=True)
        (saved / "config.json").write_text(json.dumps({"data_dir": data.as_posix(), "other": "x"}), encoding="utf-8")
        (self.folder / "Resume.docx").write_text("")
        env = {**os.environ, "PATH": f"{stand_ins}{os.pathsep}{os.environ['PATH']}", "XDG_CONFIG_HOME": (self.folder / "config").as_posix()}
        env.pop("JOBHUNT_DATA_DIR", None)
        r = subprocess.run([bash(), str(KIT / "tools" / "check_render.sh"), "Resume.docx"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=self.folder, env=env, timeout=60)
        self.assertIn(f"Picture of page 1: {data.as_posix()}/resume/preview.png", r.stdout, r.stdout + r.stderr)


@unittest.skipUnless(bash(), "needs bash")
class MacSchedule(Case):
    """install-launchagent.sh in a made-up home folder, with a launchctl that does nothing."""

    def install(self, kit, *words, **env):
        script, stand_ins = self.folder / kit / "scanner" / "install-launchagent.sh", self.folder / "bin"
        script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(SCANNER / script.name, script)
        stand_ins.mkdir(exist_ok=True)
        for name, line in (("launchctl", '[ "$1" != print ]'), ("plutil", ":")):
            (stand_ins / name).write_bytes(f"#!/bin/sh\n{line}\n".encode())
            (stand_ins / name).chmod(0o755)
        env = {**os.environ, "HOME": str(self.folder), "XDG_CONFIG_HOME": str(self.folder / "config"), "DATA_DIR": "", "JOBHUNT_DATA_DIR": "",
               "PYTHON": Path(sys.executable).as_posix(), "PATH": f"{stand_ins}{os.pathsep}{os.environ['PATH']}", **env}
        return subprocess.run([bash() if WINDOWS else "/bin/bash", str(script), *words], capture_output=True, text=True, errors="replace",
                              env=env, timeout=60)     # on a Mac /bin/bash is 3.2

    def test_a_folder_name_in_small_letters_is_the_same_folder(self):
        """A Mac doesn't tell Downloads from downloads."""
        r = self.install("downloads/kit", "07:00")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("macOS blocks daily programs", r.stderr)

    def program(self, folder, name, line):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(f"#!/bin/sh\n{line}\n".encode())
        (folder / name).chmod(0o755)
        return folder / name

    def test_only_a_python_is_taken_from_the_setup_file(self):
        """What SETUP.md names gets run, and SETUP.md is a file that an AI can write."""
        real = f'exec "{Path(sys.executable).as_posix()}" "$@"'
        usual = self.program(self.folder / "bin", "python3", real)
        marker, data = self.folder / "ran", self.folder / "kit" / "profile"
        data.mkdir(parents=True)
        cases = [(self.program(self.folder / "tools", "tidy up", f'echo x > "{marker.as_posix()}"'), False),
                 (self.folder / "gone" / "python3", False)]
        cases += [(self.program(self.folder / "My Python", name, real), True) for name in ("python3.12", "python3.13t", "Python")]
        for named, taken in cases:
            with self.subTest(named.name, taken=taken):
                line = f"Python command to use for every kit command: `{named.as_posix()}`\n"
                (data / "SETUP.md").write_text(line, encoding="utf-8")
                r = self.install("kit", "07:00", PYTHON="")
                self.assertEqual((r.returncode, marker.exists()), (0, False), r.stdout + r.stderr)
                used = next(x for x in r.stdout.splitlines() if x.startswith("Python:"))
                self.assertTrue(used.endswith((named if taken else usual).name), used)
                self.assertEqual("not a Python" in r.stderr, not taken, r.stderr)

    def test_codex_as_the_mail_method_is_warned_about(self):
        config = self.folder / "kit" / "profile" / "scanner-config.json"
        config.parent.mkdir(parents=True)
        for saved, asked, warned in (("codex", "", True), ("smtp", "codex", True), ("codex", "smtp", False), ("claude", "", False)):
            with self.subTest(saved=saved, asked=asked):
                config.write_text(json.dumps({"email": {"mode": saved}}), encoding="utf-8")
                r = self.install("kit", "07:00", asked)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual("codex no longer sends" in r.stderr, warned, r.stderr)


if __name__ == "__main__":
    unittest.main()
