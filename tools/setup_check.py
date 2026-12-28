"""Setup check. The AI runs this first, before the harvest or the interview.

It checks what this computer can do and writes the answer to SETUP.md in the user's data folder, so later
steps don't fail halfway. It creates the data folder, notes "setup: done" in PROGRESS.md, and leaves a short AGENTS.md,
CLAUDE.md and GEMINI.md there, so an assistant that opens that folder finds the kit. It changes nothing else.

Usage:
  python tools/setup_check.py                      # check, and show which data folder is in use
  python tools/setup_check.py --data-dir <path>    # choose the data folder (created if missing), then check
  python tools/setup_check.py --check              # read-only: print the same report, write NOTHING, leave LinkedIn alone
"""
import importlib.util
import json
import os
import platform
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import next_step  # noqa: E402
import paths  # noqa: E402

ROOT = paths.kit_root()

POINTER = "A job-hunt folder of the Job Search Assistant"
DOWNLOAD = "https://github.com/CafeOps/job-search-assistant/releases/latest/download/job-search-assistant.zip"


def has_module(name):
    return importlib.util.find_spec(name) is not None


def tool(name):
    return shutil.which(name)


def system_name():
    """-> (name, version) as people know them. A Mac calls itself Darwin and counts its versions its own way."""
    if platform.system() == "Darwin":
        return "macOS", platform.mac_ver()[0]
    return platform.system(), platform.release()


def mac_keeps_out(folder):
    """True for a folder that macOS keeps scheduled programs out of (the list in scanner/install-launchagent.sh)."""
    return any(paths.inside(str(folder).lower(), str(Path.home() / x).lower())
               for x in ("Downloads", "Desktop", "Documents", "Library/Mobile Documents"))


def writable_target(data):
    """True when `data` (or, if it does not exist yet, its nearest existing parent) can be written. Writes nothing."""
    p = Path(data)
    while not p.exists() and p != p.parent:
        p = p.parent
    return p.is_dir() and os.access(str(p), os.W_OK)


NET_PROBES = ["https://www.linkedin.com", "https://boards-api.greenhouse.io", "https://www.example.com"]


def linkedin_off(data):
    """True when the user left LinkedIn out of the search. The words for "off" are the ones that the scan takes."""
    try:
        cfg = json.loads((data / "scanner-config.json").read_text(encoding="utf-8-sig"))
        return str(cfg["linkedin"]["enabled"]).strip().lower() in ("false", "no", "off", "0", "")
    except (OSError, ValueError, KeyError, TypeError):
        return False


def net_ok(probes=NET_PROBES):
    """True when any of the job sources the scan uses (or example.com) answers within 5 seconds.
    Testing the real sources avoids false 'no network' answers on networks that filter example.com."""
    import urllib.error
    import urllib.request
    for url in probes:
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as r:
                if r.status < 500:
                    return True
        except urllib.error.HTTPError as e:  # the server answered, so the network works
            if e.code < 500:
                return True
        except Exception:
            continue
    return False


def keyring_state():
    """-> (ok, detail). Never installs anything."""
    if not has_module("keyring"):
        return False, "keyring is not installed"
    try:
        import keyring
        name = type(keyring.get_keyring()).__name__
    except Exception as e:
        return False, f"keyring failed to load ({type(e).__name__})"
    if any(bad in name.lower() for bad in ("fail", "plaintext", "null")):
        return False, f"no secure backend ({name})"
    return True, f"backend {name}"


def gui_available():
    if not has_module("tkinter"):
        return False
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return False
    return True


def word_installed(os_name):
    """Path of Microsoft Word, or None."""
    if os_name == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Winword.exe") as key:
                return winreg.QueryValueEx(key, "")[0]
        except OSError:
            return None
    app = Path("/Applications/Microsoft Word.app")
    return str(app) if app.exists() else None


def scheduler_state(os_name):
    if os_name == "Windows":
        found = tool("schtasks") or tool("powershell") or tool("pwsh")
        return bool(found), found or "schtasks and PowerShell not found"
    if os_name == "macOS":
        found = tool("launchctl")
        return bool(found), found or "launchctl not found"
    found = tool("crontab")
    return bool(found), found or "crontab not found"


def probably_own_computer(data):
    home_ok = Path.home().is_dir()
    sandbox = ("/mnt/data", "/home/sandbox", "/mnt/user-data", "/tmp")
    places = [str(Path(data).resolve()), str(Path.home()), str(ROOT), str(Path.cwd())]
    in_sandbox = any(p.replace("\\", "/").startswith(sandbox) for p in places)
    return home_ok and writable_target(data) and not in_sandbox, in_sandbox


def abilities(data, os_name, linkedin=True):
    """Probe what this environment can do. Returns rows of (ability, answer, detail). Writes nothing."""
    rows = []
    rows.append(("Local file write (data folder)", "yes" if writable_target(data) else "NO", str(data)))
    rows.append(("Terminal", "yes", "this script is running"))
    net = net_ok() if linkedin else net_ok(NET_PROBES[1:])      # the first one is LinkedIn
    asked = "LinkedIn, Greenhouse and example.com" if linkedin else "Greenhouse and example.com"
    rows.append(("Network", "yes" if net else "NO", "a job source answered within 5 seconds" if net else f"{asked} did not answer in 5 seconds"))
    tty = sys.stdin is not None and sys.stdin.isatty()
    rows.append(("Interactive input", "yes" if tty else "NO",
                 "a person can type in this terminal" if tty else "no interactive terminal here"))
    gui = gui_available()
    rows.append(("GUI for the password box", "yes" if gui else "NO", "tkinter usable" if gui else "tkinter missing or no display"))
    ok, detail = keyring_state()
    rows.append(("Secure credential store", "yes" if ok else "NO", detail))
    ok, detail = scheduler_state(os_name)
    rows.append(("Scheduler for the daily scan", "yes" if ok else "NO", detail))
    own, in_sandbox = probably_own_computer(data)
    if own:
        why = "home folder and data folder look like a real user machine"
    else:
        why = "paths look like a sandbox" if in_sandbox else "home or data folder not usable"
        why += ". If this is a cloud sandbox, the daily scan and email must be set up on the user's own computer."
    rows.append(("Runs on the user's own computer", "probably yes" if own else "probably NO", why))
    rows.append(("Browser control", "ask the AI tool", "Cannot be probed from Python. Ask the AI tool whether it can "
                 "drive a browser, then test it as described in docs/07."))
    rows.append(("File uploads", "ask the AI tool", "Cannot be probed from Python. Ask the AI tool whether the user "
                 "can attach files in this chat, then test it as described in docs/07."))
    return rows



def _check_python(row):
    v = sys.version_info
    row("Python", v >= (3, 9), f"{v.major}.{v.minor}.{v.micro} at {sys.executable}",
        "Install Python from python.org (the big button, nothing to tick). "
        "Or, with the user's OK: Windows `winget install Python.Python.3.12`, macOS `brew install python`.")

    # A Python that lives inside another app (for example the Codex app) moves when that app updates.
    row("Python the schedule can rely on", "windowsapps" not in sys.executable.lower(), sys.executable,
        "This Python belongs to another app and its path changes when that app updates, so the daily scan would stop. "
        "With the user's OK: `winget install Python.Python.3.12`, then use `py -3`.")


def _check_kit_files(row):
    listed = ROOT / "tools" / "kit_files.txt"         # guides, templates and the example resumes: an AI that fetched single files lacks some
    if listed.exists():
        missing = [f for f in listed.read_text(encoding="utf-8").split("\n") if f and not (ROOT / f).exists()]
    else:
        missing = ["tools/kit_files.txt"]
    row("Kit files complete", not missing, "every file is there" if not missing else f"{len(missing)} missing, like {', '.join(missing[:3])}",
        f"The download is incomplete. Download the whole ZIP again, not single files: {DOWNLOAD}")


def _check_data_folder(row, data, write):
    if write:
        try:
            data.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=data):
                pass
            row("Can write to the data folder", True, str(data))
        except OSError as e:
            row("Can write to the data folder", False, str(e),
                "Pick another folder you own, for example Job Hunt in your home folder, with --data-dir.")
    else:
        row("Can write to the data folder", writable_target(data), f"{data} (checked without writing)",
            "Pick another data folder you own with --data-dir.")

    row("Data folder outside cloud sync", not paths.in_cloud_sync(data), str(data),
        "Optional: the data folder is inside a synced folder (OneDrive, iCloud, Dropbox, Google Drive), so your "
        "personal files will sync to that cloud service. Tell the user; move it only if they ask.")


def _check_mac_folders(row, data):
    folders = [("the kit", ROOT)]
    if paths.is_chosen() or data.exists():          # before the user picks one, it is only a default
        folders.append(("the job-hunt folder", data))
    held = " and ".join(name for name, folder in folders if mac_keeps_out(folder))
    row("Folders the daily search can use", not held, f"in a guarded folder: {held}" if held else "nothing is in a guarded folder",
        f"macOS blocks daily programs in Downloads, Desktop, Documents and iCloud Drive. In one of them now: {held}. "
        "Needed only for the daily search: move it to the home folder. A moved job-hunt folder is chosen again with "
        "tools/setup_check.py --data-dir.")


def _check_programs(row, os_name):
    """The add-ons and programs that some steps need."""
    resume_tools = f"`{paths.pip_line('python-docx', 'pypdfium2', 'pillow', 'pypdf')}`"
    row("PDF text tool (pdftotext)", bool(tool("pdftotext")), tool("pdftotext") or "not found",
        "Optional. Helps read old PDF resumes. Windows: `winget install oschwartz10612.Poppler`, "
        "macOS: `brew install poppler`. Without it, PDFs are matched by file name only.")
    row("Word files (python-docx)", has_module("docx"), "importable" if has_module("docx") else "not installed",
        f"Needed only to build a resume. Everything for it in one go: {resume_tools}")
    row("Password store package (keyring)", has_module("keyring"), "importable" if has_module("keyring") else "not installed",
        f"Needed only for the daily email (ask the user first): `{paths.as_line(sys.executable, 'tools/email_setup.py', '--install-deps')}`")
    pdf_maker = paths.libre_office() or word_installed(os_name)
    row("PDF maker (Word or LibreOffice)", bool(pdf_maker), pdf_maker or "not found",
        "Needed only for the resume. Without it you get the Word file, and the user saves the PDF from Word online or Google Docs.")
    row("Page images (pypdfium2 or pdftoppm)", has_module("pypdfium2") or bool(tool("pdftoppm")),
        "available" if has_module("pypdfium2") or tool("pdftoppm") else "not found",
        f"Needed only to look at the finished resume page: {resume_tools}")
    row("git (optional)", bool(tool("git")), tool("git") or "not found",
        "Not needed. The kit works from a downloaded ZIP.")


def check(data, write=True):
    """-> (the system's name, rows of (item, OK or MISSING, detail), a line for each thing to fix)."""
    rows, fixes = [], []

    def row(item, ok, detail, fix=None):
        rows.append((item, "OK" if ok else "MISSING", detail))
        if not ok and fix:
            fixes.append(f"- {item}: {fix}")

    os_name, version = system_name()
    row("Operating system", True, f"{os_name} {version}")
    _check_python(row)
    _check_kit_files(row)
    _check_data_folder(row, data, write)
    if os_name == "macOS":
        _check_mac_folders(row, data)
    _check_programs(row, os_name)
    return os_name, rows, fixes



def report(data, os_name, rows, fixes, abil):
    lines = [f"# Setup check ({datetime.now():%Y-%m-%d %H:%M})", "",
             f"Data folder: `{data}`", "",
             f"Python command to use for every kit command: `{sys.executable}`", "",
             "| Item | Status | Detail |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    lines += ["", "## Abilities", "",
              "What this environment can do, probed by the script. Plan the setup around these answers, not "
              "around which AI tool is running.", "",
              "| Ability | Answer | Detail |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in abil]
    lines += ["", "## To fix (ask the user before installing anything)"] + (fixes or ["- Nothing."])
    return "\n".join(lines) + "\n"


def note(data, os_name):
    """What an assistant would have to write by hand: the setup line in PROGRESS.md, and the way back to this kit."""
    progress = data / "PROGRESS.md"
    if progress.exists():
        old = progress.read_text(encoding="utf-8", errors="replace")
        new = re.sub(r"^- setup: not started\b.*$", f"- setup: done {datetime.now():%Y-%m-%d}", old, count=1, flags=re.M)
        new = re.sub(r"^- AI tool and OS:[ \t]*$", f"- AI tool and OS: {os_name}", new, count=1, flags=re.M)
        if new != old:
            progress.write_text(new, encoding="utf-8")
    pointer = (f"# {POINTER}\n\nThe kit is in `{ROOT}`. Read `AGENTS.md` there first and work by it, from \"Every session\" on.\n"
               "The files here belong to the user. `PROGRESS.md` says where things stand.\n")
    for name, text in (("AGENTS.md", pointer), ("CLAUDE.md", "@AGENTS.md\n"), ("GEMINI.md", "@AGENTS.md\n")):
        file = data / name
        # ours is written again: the kit may have moved
        if not file.exists() or (name == "AGENTS.md" and POINTER in file.read_text(encoding="utf-8", errors="replace")):
            file.write_text(text, encoding="utf-8")


def _choose_data_dir(argv):
    """--data-dir <path>: remember the folder and put the empty profile files into it."""
    i = argv.index("--data-dir")
    if i + 1 >= len(argv):
        sys.exit("--data-dir needs a folder path.")
    wanted = Path(argv[i + 1]).expanduser().resolve()
    folder = paths.own_folder(wanted)
    if folder.is_file():
        sys.exit(f"{folder} is a file, not a folder. Pick another folder.")
    if paths.inside(folder, ROOT):
        sys.exit("That folder is inside the kit folder. Personal files must live OUTSIDE the kit, so updating "
                 "or sharing the kit can never touch them. Pick another folder, for example Job Hunt in your home folder.")
    data = paths.set_data_dir(folder)
    if folder != wanted:
        print(f"{wanted} holds other things, so the files go in {data}. Tell the user that this is their job-hunt folder.")
    print(f"Data folder set to: {data}")
    new = [t for t in sorted((ROOT / "templates" / "profile").iterdir()) if t.is_file() and not (data / t.name).exists()]
    for t in new:
        shutil.copy(t, data / t.name)
    print(f"Empty profile files added: {len(new)}. Files that were already there were left alone.")
    if paths.in_cloud_sync(data):
        print("WARNING: this folder is inside a cloud-synced location (OneDrive, iCloud, Dropbox or Google "
              "Drive). Your personal files will sync to that service. Tell the user; move it only if they ask.")


def _save_report(data, report_text):
    """SETUP.md and the other notes in the data folder. A folder that can't be written is left alone."""
    try:
        ours = data / "SETUP.md"
        # never over a file of the user
        if not ours.exists() or ours.read_text(encoding="utf-8", errors="replace").startswith("# Setup check ("):
            ours.write_text(report_text, encoding="utf-8")
        if paths.is_chosen():
            note(data, " ".join(system_name()).strip())
    except OSError:
        pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    read_only = "--check" in argv
    if read_only and "--data-dir" in argv:
        sys.exit("--check writes nothing, so it can't be combined with --data-dir. Run them one after the other.")
    if "--data-dir" in argv:
        _choose_data_dir(argv)
    elif not paths.is_chosen():
        print("No data folder chosen yet. Ask the user where to keep their job-hunt files (suggest "
              "\"Job Hunt\" in their home folder, outside OneDrive), then run: "
              f"{paths.as_line(sys.executable, 'tools/setup_check.py', '--data-dir')} <path>")
        print(f"(Until then the old default is used: {paths.legacy_dir()})\n")
    data = paths.data_dir()
    print(f"Data folder: {data}")
    if not paths.is_chosen() and not data.exists():
        read_only = True        # nothing is written before the user has picked a folder
    os_name, rows, fixes = check(data, write=not read_only)
    linkedin = "--check" not in argv and not linkedin_off(data)      # a look without writing, or LinkedIn left out: it isn't visited
    out = report(data, os_name, rows, fixes, abilities(data, os_name, linkedin))
    if read_only:
        out += "\n(--check: read-only run. Nothing was written, no folder was created, SETUP.md was not updated.)\n"
    else:
        _save_report(data, out)
    print(out)
    print(next_step.describe(data))



if __name__ == "__main__":
    main()
