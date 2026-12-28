"""Daily job scan. Standard library only (Python 3.9 or newer).

Finds new postings, keeps the ones that fit the user's settings, and writes a plain-text digest. It reads LinkedIn's
public job pages (no login), the user's own LinkedIn job alert emails, and employers' own job systems.

  <python> scanner/jobscan.py                      scan, write the digest, queue the picks for the email
  <python> scanner/jobscan.py --dry                show what a scan would find. Queues and sends nothing, writes only preview files
  <python> scanner/jobscan.py --quick              with or without --dry: a short test, 1 keyword and 15 postings

  <python> scanner/jobscan.py --check-config       look for mistakes in the settings
  <python> scanner/jobscan.py --status             last scan, last email, next run, problems
  <python> scanner/jobscan.py --insights           how the search is doing and what could change (--days 30)
  <python> scanner/jobscan.py --try min_skills=2          what a change would have done to the last 30 days
  <python> scanner/jobscan.py --answer "1 yes" "2 no, too junior"      keep the user's opinion of the last picks
                                                   (of an earlier email: add --day 2027-02-09)
  <python> scanner/jobscan.py --find-employer "Cleveland Clinic"      is its own job site readable? By name or careers link
  <python> scanner/jobscan.py --who "Acme"         people the user knows there (needs LinkedIn's Connections.csv)
  <python> scanner/jobscan.py --bug-report         facts for a bug report, with nothing personal in it

  --config FILE      other settings (default: <data folder>/scanner-config.json)
  --state-dir DIR    other memory (default: <data folder>/scan)

Used by the run scripts: --mark-sent BATCH, --mark-read-latest, --mark-failed BATCH --reason TEXT.
A normal run ends with the line "BATCH <id> <digest path>", or "QUIET <digest path>" when email.skip_empty is on and there is
nothing to tell. Progress goes to stderr.

Try every change of settings with --try or --dry first. What the scan remembers is listed in scanner/engine/store.py."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import html
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (str(ROOT / "tools"), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
import paths  # noqa: E402
from engine import find_employer, insights, network  # noqa: E402
from engine.report import Report  # noqa: E402
from engine.runlog import RunLog  # noqa: E402
from engine.scan import Scan  # noqa: E402
from engine.settings import Settings, check, load_config  # noqa: E402
from engine.sources import BOARDS, SOURCES, Context, SourceError  # noqa: E402
from engine.sources.official import Official  # noqa: E402
from engine.store import Busy, Store  # noqa: E402
from linkedin_jobs import PoliteClient  # noqa: E402

VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "dev"
HERE = Path(__file__).resolve().parent
TASK, OEM = "Job Search Assistant - daily scan", "oem"          # the name from install-task.ps1, and the letters that schtasks writes in


def progress_printer(every: float = 5.0, clock=time.monotonic):
    """Progress on stderr, at most one line every few seconds."""
    last = [-every]

    def show(line):
        if clock() - last[0] >= every:
            last[0] = clock()
            print(line, file=sys.stderr, flush=True)
    return show


def make_client(settings, minutes=None):
    return PoliteClient(pace=1.0, max_seconds=(minutes or settings.max_minutes) * 60, language=settings.language)


def quick(cfg):
    """A short setup test: 1 keyword, 1 page per search, at most 15 postings opened."""
    s = Settings(cfg)
    li = {**s.linkedin, "pages": 1, "employers": list(s.linkedin.get("employers") or [])[:3]}
    return {**cfg, "keywords": s.keywords[:1], "linkedin": li, "max_detail_fetches": min(15, s.max_reads), "local_ai": {}}


def _windows_job():
    """The daily task as Task Scheduler has it. Raises when there is none."""
    asked = subprocess.run(["schtasks", "/query", "/tn", TASK, "/xml"], capture_output=True, timeout=20)
    text = html.unescape(asked.stdout.decode(OEM, "replace"))
    mail, data = re.search(r" -Mail (\w+)", text), re.search(r' -DataDir "([^"]+)"', text)
    at = re.search(r"<StartBoundary>[^<T]*T(\d\d:\d\d)", text)[1]
    script = re.search(r'-File "([^"]+)"', text)[1]
    return {"at": at, "folder": Path(script).parent, "mail": mail[1] if mail else "", "data": data[1] if data else ""}


def _mac_job():
    """The daily job as the Mac's LaunchAgent file has it. Raises when there is none."""
    job = plistlib.loads((Path.home() / "Library/LaunchAgents/com.jobsearchassistant.scan.plist").read_bytes())
    at, more = job["StartCalendarInterval"], job.get("EnvironmentVariables", {})
    return {"at": f"{at['Hour']:02d}:{at['Minute']:02d}", "folder": Path(job["ProgramArguments"][1]).parent,
            "mail": more.get("MAIL", ""), "data": more.get("JOBHUNT_DATA_DIR", "")}


def daily_job() -> dict | None:
    """What really starts every day on this computer, asked from the system.
    -> {"at": its time, "folder": the scanner folder of that copy, "mail": its mail method, "data": its data folder}, or None"""
    with contextlib.suppress(Exception):
        if sys.platform == "win32":
            return _windows_job()
        if sys.platform == "darwin":
            return _mac_job()
    return None


def same_folder(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def other_copy(job: dict | None) -> str:
    """-> what to say when the daily search doesn't start this copy of the kit, or ''"""
    if not job or same_folder(job["folder"], HERE):
        return ""
    return f"it starts the copy in {job['folder'].parent}" + ("" if (job["folder"] / "jobscan.py").exists() else ", which is gone, so nothing runs")


def next_run() -> str:
    job = daily_job()
    other = other_copy(job)
    other = f" (but {other}. Start the menu of this one to change that)" if other else ""
    with contextlib.suppress(Exception):
        if sys.platform == "win32":
            ps = shutil.which("powershell") or shutil.which("pwsh")
            command = f"(Get-ScheduledTaskInfo -TaskName '{TASK}').NextRunTime"
            r = subprocess.run([ps, "-NoProfile", "-Command", command], capture_output=True, text=True, timeout=20)
            return r.stdout.strip() + other if r.returncode == 0 and r.stdout.strip() else "not scheduled (run scanner/install-task.ps1)"
        if job:
            label = f"gui/{os.getuid()}/com.jobsearchassistant.scan"
            known = subprocess.run(["launchctl", "print", label], capture_output=True, timeout=10).returncode == 0
            return f"daily at {job['at']}" + (other if known else " (but this Mac let go of it. Switch it on again)")
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=10)
        line = next((x for x in r.stdout.splitlines() if "run.sh" in x and not x.startswith("#")), "")
        if line:
            return f"cron: {line.strip()}"
    return "not scheduled"


def show_status(store):
    st, box = store.status(), store.outbox()
    sent, failed, health = st.get("last_delivery"), st.get("last_failure"), st.get("health") or []
    print(f"Version:         {VERSION}")
    print(f"Last scan:       {st.get('last_scan', 'never')}"
          + (f" ({st.get('picks', 0)} picks from {st.get('total', 0)} listings, {len(health)} problems)" if st.get("last_scan") else ""))
    print("Last delivery:   " + (f"batch {sent['batch']} at {sent['at']} ({sent['count']} picks)" if sent else "none yet"))
    if failed:
        print(f"LAST EMAIL FAILED at {failed['at']}: {failed['reason']}")
    print(f"Queued unsent:   {len(box['jobs'])}")
    if box["batches"] and not failed:
        print("                 Without email, picks stay queued until --mark-read-latest is run after the user has read the digest.")
    print(f"Next run:        {next_run()}")
    print("Recent problems: " + ("none" if not health else ""))
    for h in health[-5:]:
        print(f"  - {h}")
    return 0


def _to_stderr(line):
    print(line, file=sys.stderr)


def employer_context(settings: Settings) -> Context:
    return Context(settings, make_client(settings, 5), Report(), dt.datetime.now(dt.timezone.utc), progress=_to_stderr)


def show_employers_called(name, settings, store):
    """Every employer with this name whose own job site can be read, the first three tried out."""
    ctx = employer_context(settings)
    try:
        entries = find_employer.by_name(name, find_employer.employer_list(ctx, store.folder))
    except SourceError as e:
        entries = []
        print(f"{e}. A careers link works too: --find-employer https://...")
    for n, entry in enumerate(entries):
        found = ""
        if n < 3:
            try:
                jobs = BOARDS[entry["ats"]].find_at(entry, ctx)
                found = f": {len(jobs)} openings" + (f", such as {jobs[0]['title']} ({jobs[0]['location'] or 'place unknown'})" if jobs else "")
            except SourceError as e:
                found = f": did not answer ({e})"
        print(f"- {entry['company']}{found}\n  {json.dumps(entry)}")
    if entries:
        print("Pick the right one (names repeat) and add its line to 'watchlist'.")
    hit = find_employer.on_linkedin("", name, ctx)
    if hit:
        print(f"On LinkedIn it is \"{hit}\". Added to 'linkedin.employers', the scan reads its jobs there" + (" as well." if entries else "."))
    elif not entries:
        print(f"Nothing found for '{name}'. Try its careers link: --find-employer https://...")
    return 0 if entries or hit else 1


def show_employer(link, company, settings):
    ctx = employer_context(settings)
    try:
        entry, jobs = find_employer.find(link, company, ctx)
    except SourceError as e:
        print(f"No direct feed: {e}.")
        name = find_employer.on_linkedin(link, company, ctx)
        print(f"LinkedIn has it as \"{name}\". If that is the right one, add that name to 'linkedin.employers' and the scan reads its jobs there."
              if name else "Look up how LinkedIn writes the employer's name, and add it to 'linkedin.employers'.")
        return 1
    print((f"Found {len(jobs)} openings." if jobs else "The job feed answers, but it has no openings right now.") +
          f" Add this to 'watchlist' (after the user's yes):\n  {json.dumps(entry)}")
    for j in jobs[:5]:
        print(f"  - {j['title']} ({j['location'] or 'place unknown'})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, usage="jobscan.py [options]")
    for flag in ("--dry", "--quick", "--check-config", "--status", "--insights", "--bug-report", "--mark-read-latest"):
        p.add_argument(flag, action="store_true", help=argparse.SUPPRESS)
    for flag in ("--mark-sent", "--mark-failed", "--find-employer", "--who"):
        p.add_argument(flag, help=argparse.SUPPRESS)
    p.add_argument("--reason", default="", help=argparse.SUPPRESS)
    p.add_argument("--company", default="", help=argparse.SUPPRESS)
    p.add_argument("--days", type=int, default=30, help=argparse.SUPPRESS)
    p.add_argument("--try", dest="trial", nargs="+", metavar="KEY=VALUE", help=argparse.SUPPRESS)
    p.add_argument("--answer", nargs="+", metavar="ANSWER", help=argparse.SUPPRESS)
    p.add_argument("--day", default="", help=argparse.SUPPRESS)
    p.add_argument("--config", default="", help=argparse.SUPPRESS)
    p.add_argument("--state-dir", default="", help=argparse.SUPPRESS)
    return p


def _note_failure(store, batch, reason):
    """--mark-failed: the run script says that the scan or the email went wrong."""
    note = batch, reason or "no reason given"
    try:
        with store.lock():
            store.mark_failed(*note)
    except Busy:        # a scan is running. The note must not get lost, and the scan writes that file only at its end
        store.mark_failed(*note)
    return 0


def _mark_as_sent(store, batch):
    """--mark-sent BATCH, or --mark-read-latest when batch is None."""
    with store.lock():
        ok, message = store.mark_sent(batch) if batch else store.mark_latest()
    print(message)
    return 0 if ok else 2


def _settings_file(a):
    """-> the config. Looking up an employer or a connection also works while it can't be read."""
    try:
        return load_config(a.config or paths.data_dir() / "scanner-config.json")
    except ValueError as e:
        if not (a.find_employer or a.who):
            sys.exit(str(e))
        return {}


def _check_config(cfg):
    services = [n for n, x in SOURCES.items() if isinstance(x, Official)]
    problems = check(cfg, {name: b.fields for name, b in BOARDS.items()}, services, load_config(ROOT / "scanner" / "config.example.json"))
    print("\n".join(f"- {p}" for p in problems) if problems else "The settings look fine.")
    return 1 if problems else 0


def _find_employer(wanted, company, settings, store):
    """--find-employer takes a careers link or a name."""
    is_link = "." in wanted and " " not in wanted.strip()
    return show_employer(wanted, company, settings) if is_link else show_employers_called(wanted, settings, store)


def _show_who(employer, people, has_file):
    known = people.get(network.norm_company(employer), [])
    if known:
        print("\n".join(f"- {name}: {title}" for name, title in known))
    elif has_file:
        print(f"Nobody at {employer} in your connections file.")
    else:
        print("There is no Connections.csv yet. LinkedIn: Settings, Data privacy, Get a copy of your data, Connections. "
              "Save it in the data folder.")
    return 0


def _try_or_answer(a, store, log, cfg):
    """--try shows what a change would have done. --answer keeps the user's opinion of the picks."""
    try:
        if a.trial:
            print(insights.show_try(store.saved_postings(), log.lines(30), cfg, a.trial))
            return 0
        lines, said = insights.answer_lines(insights.parse_answers(a.answer), insights.numbered_picks(log.lines(90), a.day))
    except ValueError as e:
        sys.exit(str(e))
    log.add(lines)
    print("\n".join(said))
    return 0


def _run_scan(settings, store, log, people, dry):
    with store.lock():
        try:
            scan = Scan(settings, store, make_client(settings), dry=dry, progress=progress_printer(), people=people)
            body, batch_id, path = scan.run()
        except Exception as e:      # say so in --status and in the next digest, then stop with the full error
            if not dry:
                store.mark_failed("none", f"the scan crashed: {type(e).__name__}: {e}")
                log.add([{"kind": "run", "error": type(e).__name__, "picks": 0}])
            raise
    print(body)
    print(f"PREVIEW {path}" if dry else f"QUIET {path}" if scan.quiet else f"BATCH {batch_id} {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):     # job titles hold characters that an old Windows console can't show
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    a = build_parser().parse_args(argv)
    store = Store(a.state_dir or paths.data_dir() / "scan")
    if a.status:
        return show_status(store)
    if a.mark_failed:
        return _note_failure(store, a.mark_failed, a.reason)
    if a.mark_sent or a.mark_read_latest:
        return _mark_as_sent(store, a.mark_sent)
    cfg = _settings_file(a)
    settings = Settings(quick(cfg) if a.quick else cfg)
    log = RunLog(store.log, settings.log_days)
    if a.check_config:
        return _check_config(cfg)
    if a.find_employer:
        return _find_employer(a.find_employer, a.company, settings, store)
    connections = network.find_file(settings, store.folder.parent)
    people = network.read(connections) if connections else {}
    if a.who:
        return _show_who(a.who, people, connections is not None)
    if a.insights:
        print(insights.report(log.lines(a.days), store.saved_postings(), cfg, a.days))
        return 0
    if a.bug_report:
        print(insights.bug_report(log.lines(a.days), store.status(), cfg, VERSION))
        return 0
    if a.trial or a.answer:
        return _try_or_answer(a, store, log, cfg)
    return _run_scan(settings, store, log, people, a.dry)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Busy as e:
        sys.exit(str(e))
