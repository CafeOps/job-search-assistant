"""Find jobs by answering a few plain questions. No AI, no settings to edit, nothing to install but Python.

  Windows:        double-click start.bat, or type:  py scanner/start.py
  Mac and Linux:  python3 scanner/start.py

The first time it asks what you are looking for and shows the first jobs. After that it is a small menu. Your answers are saved as
ordinary scanner settings, so an AI assistant can take over later, and everything in docs/06-daily-scan.md works too."""
from __future__ import annotations

import contextlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (str(HERE.parent / "tools"), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
import jobscan  # noqa: E402
import paths  # noqa: E402
from engine import find_employer, insights  # noqa: E402
from engine.pay import number  # noqa: E402
from engine.runlog import RunLog  # noqa: E402
from engine.scan import Scan  # noqa: E402
from engine.settings import Settings, load_config  # noqa: E402
from engine.sources import BOARDS, SourceError  # noqa: E402
from engine.store import Busy, Store, write_text  # noqa: E402
from linkedin_jobs import LinkedIn, PoliteClient  # noqa: E402
from rate_jobs import LocalModel, NoAnswer  # noqa: E402

CURRENCY = {"united states": "USD", "canada": "CAD", "united kingdom": "GBP", "australia": "AUD", "new zealand": "NZD", "india": "INR",
            "singapore": "SGD", "switzerland": "CHF",
            **dict.fromkeys(("ireland", "germany", "france", "netherlands", "belgium", "austria", "spain", "italy", "portugal", "finland"), "EUR")}
# "Warehouse worker": the first word says more than the last. "Registered nurse": the last one does.
VAGUE = {"worker", "assistant", "manager", "officer", "operator", "associate", "specialist", "coordinator", "representative", "staff", "member",
         "helper", "agent", "lead", "supervisor", "technician", "administrator", "analyst", "consultant", "engineer", "aide", "clerk", "attendant"}
# name, question, help, may be left empty
QUESTIONS = (
    ("titles", "Which jobs are you looking for?", "Put a comma between them, like: registered nurse, care assistant", False),
    ("place", "Where?", "Town, region, country, like: Leeds, England, United Kingdom", False),
    ("miles", "How many miles would you travel?", "", True),
    ("remote", "Remote jobs in the whole country too? (yes or no)", "", True),
    ("hours", "Full-time, part-time, or both?", "", True),
    ("temporary", "Temporary and contract jobs too? (yes or no)", "", True),
    ("pay", "What is the least you would work for?", "A year like 38000, or an hour like 21.50. Jobs that don't say their pay are still shown", True),
    ("employers", "Any employers you would love to work for?", "Hospitals, school boards, a city, a shop, like: Cleveland Clinic, IKEA", True),
    ("skip_employers", "Any employers to leave out?", "", True),
    ("skip_titles", "Words in a job title you don't want?", "Like: senior, manager, night", True),
    ("skills", "Skills or licences a good job would mention?", "Jobs that mention them come first. Like: phlebotomy, forklift, payroll", True),
    ("warn", "Anything you want a warning about?", "Like: nights, weekends, on-call, travel", True))
USUAL = {"miles": "25", "remote": "no", "hours": "both", "temporary": "yes"}


def several(answer):
    return [x.strip() for x in re.split(r"[,;\n]", answer or "") if x.strip()]


def yes(answer):
    return str(answer or "").strip().lower().startswith("y")


def title_words(titles):
    """The jobs as typed, plus the word in each that counts, so "registered nurse" also keeps "Staff Nurse"."""
    out = [t.lower() for t in titles]
    for t in out[:]:
        words = t.split()
        if len(words) > 1:
            out.append(" ".join(words[:-1]) if words[-1] in VAGUE else words[-1])
    return list(dict.fromkeys(out))


def make_settings(a, old=None):
    """The answers -> scanner settings. Settings that no question is about stay as they are."""
    cfg, titles = dict(old or {}), several(a["titles"])
    country = a["place"].split(",")[-1].strip()
    searches = [{"location": a["place"], "distance": int(number(a.get("miles")) or 25)}]
    if yes(a.get("remote")):
        searches.append({"location": country, "remote": True})
    pay, hours = number(a.get("pay")) or 0, str(a.get("hours") or "").lower()
    types = [t for t in ("internship", "seasonal", "volunteer") if t[:6] not in a["titles"].lower()]
    types += ["part-time"] if hours.startswith("full") else ["full-time"] if hours.startswith("part") else []
    cfg.update({
        "_answers": a, "keywords": titles, "wanted_titles": title_words(titles), "title_exclude_words": several(a.get("skip_titles")),
        "linkedin": {**(cfg.get("linkedin") or {}), "enabled": True, "searches": searches},
        "skills": several(a.get("skills")), "min_skills": 0, "min_skills_other_titles": 2, "watch_for": several(a.get("warn")), "exclude_types": types,
        "allow_remote": yes(a.get("remote")), "remote_country": country, "currency": CURRENCY.get(country.lower(), cfg.get("currency") or "USD"),
        "pay_floor": pay if pay >= 1000 else 0,
        "contracts": {"allowed": yes(a.get("temporary") or "yes"), "hourly_floor": pay if pay < 1000 else round(pay / 2080, 2)},
        "exclude_companies": several(a.get("skip_employers")), "email": cfg.get("email") or {"mode": "none"}})
    banks = set(cfg.get("job_banks") or [])
    if country.lower() == "canada":
        banks.add("canada-job-bank")
    if country.lower() == "united kingdom":
        banks.add("nhs-jobs")
        if re.search(r"teach|school|class|pupil|education|sencol?|learning", a["titles"], re.I):
            banks.add("teaching-vacancies")
    cfg["job_banks"] = sorted(banks)
    return cfg


class Talk:
    """Asks and shows. ask and say can be replaced, for the tests."""

    def __init__(self, store, client, ask=input, say=print, find_ai=LocalModel):
        self.store, self.client, self.ask, self.say, self.find_ai = store, client, ask, say, find_ai

    def one(self, question, help_text="", usual="", empty_ok=True):
        self.say(f"\n{question}" + (f"\n  {help_text}" if help_text else ""))
        while True:
            answer = self.ask(f"  [{usual}] > " if usual else "  > ").strip() or usual
            if answer or empty_ok:
                return "" if answer == "-" else answer
            self.say("  This one is needed.")

    def answers(self, old=None):
        old = old or {}
        self.say("\nA few questions. Press Enter to keep what is between [ ], or to skip a question that has nothing there."
                 + (" Type - to empty an answer." if old else ""))
        a = {}
        for key, question, help_text, empty_ok in QUESTIONS:
            a[key] = self.one(question, help_text, old.get(key) or USUAL.get(key, ""), empty_ok)
            if key == "place":
                a[key] = self.place(a[key])
        return a

    def place(self, typed):
        """The place as LinkedIn writes it, so the search is not about another town with that name."""
        while True:
            hit = LinkedIn(self.client).place(typed)
            if hit is False:                # it could not be asked right now
                return typed
            if hit and (hit["name"].lower() == typed.lower() or yes(self.one(f"Is this the place: {hit['name']}? (yes or no)", usual="yes"))):
                return hit["name"]
            typed = self.one("Which place then?", "Town, region, country", empty_ok=False)

    def employers(self, names, cfg):
        """Each employer from its own job site when that can be read, and from LinkedIn when it is there."""
        ctx = jobscan.employer_context(Settings(cfg))
        ctx.client = self.client
        watch, on_linkedin = [], []
        try:
            rows = find_employer.employer_list(ctx, self.store.folder) if names else []
        except SourceError as e:
            rows = []
            self.say(f"  {e}")
        for name in names:
            best = next((e for e in find_employer.by_name(name, rows) if e["company"].lower() == name.lower()), None)
            openings = 0
            if best:
                with contextlib.suppress(SourceError):
                    openings = len(BOARDS[best["ats"]].find_at(best, ctx))
            if openings:
                watch.append(best)
            hit = LinkedIn(self.client).company(name)
            if hit:
                on_linkedin.append(hit["name"])
            self.say(f"  {name}: " + (f"{openings} openings on its own job site" if openings else f"found on LinkedIn as {hit['name']}" if hit else
                                      "not found. Check how the name is written, or leave it out"))
        cfg["watchlist"], cfg["linkedin"]["employers"] = watch, on_linkedin
        return cfg

    def local_ai(self, a, cfg):
        """When Ollama, LM Studio or the like runs on this computer, it can read each pick. What it knows about the user is in about.txt."""
        if cfg.get("local_ai"):
            return cfg
        try:
            name = self.find_ai().model
        except NoAnswer:
            return cfg
        if yes(self.one(f"There is a local AI on this computer ({name}). Shall it read each job and say whether it fits you? (yes or no)", usual="yes")):
            cfg["local_ai"], about = {"enabled": True, "about": "about.txt"}, self.store.folder.parent / "about.txt"
            if not about.exists():
                labels = (("Jobs I want", "titles"), ("Where", "place"), ("Least pay", "pay"), ("Hours", "hours"), ("My skills and licences", "skills"),
                          ("I don't want", "skip_titles"), ("I would rather not have", "warn"))
                write_text(about, "\n".join(f"{label}: {a[key]}" for label, key in labels if a.get(key)) + "\n")
            self.say(f"  It knows you from {about}. Add a few lines about your experience there: the more it knows, the better it sorts.")
        else:
            cfg["local_ai"] = {"enabled": False}
        return cfg

    # ---------- the menu ----------

    def setup(self, file, old=None):
        a = self.answers((old or {}).get("_answers"))
        cfg = make_settings(a, old)
        self.say("")
        cfg = self.local_ai(a, self.employers(several(a.get("employers")), cfg))
        write_text(file, json.dumps(cfg, indent=1, ensure_ascii=False))
        self.say(f"\nSaved in {file}\nIt looks for titles with: {', '.join(cfg['wanted_titles'])}")
        return cfg

    def search(self, cfg, first=False):
        s = Settings({**cfg, "max_detail_fetches": 30} if first else cfg)
        self.say(f"\nLooking. This takes {'3 to 5' if first else '3 to 10'} minutes, because LinkedIn turns fast readers away.\n")
        with self.store.lock(), self.client.at_most(s.max_minutes * 60):
            body, _, path = Scan(s, self.store, self.client, progress=jobscan.progress_printer()).run()
        self.show(body, path)

    def show(self, body, path):
        self.say(f"{body}\n\nThis list is also in {path}")
        log = RunLog(self.store.log)
        picks = insights.numbered_picks(log.lines(60))
        while picks and "Link: " in body:
            text = self.one("What do you think? It makes the next lists better.", "Like: 1 yes, 2 no too far, 3 applied. Enter to skip")
            if not text:
                break
            try:
                lines, said = insights.answer_lines(insights.parse_answers([text]), picks)
            except ValueError as e:
                self.say(f"  {e}")
                continue
            log.add(lines)
            self.say("\n".join(f"  {x}" for x in said if "exclude_postings" not in x))
            break
        self.store.mark_latest()        # the user has just read it

    def daily(self):
        at = self.one("At what time every day?", usual="07:00")
        if sys.platform == "win32":
            command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "install-task.ps1"), "-Time", at]
        elif sys.platform == "darwin":
            command = ["bash", str(HERE / "install-launchagent.sh"), at]
        else:
            hour, minute = (at.split(":") + ["0"])[:2]
            self.say(f"  Type crontab -e and add this line:\n  {int(minute)} {int(hour)} * * * bash '{HERE / 'run.sh'}'")
            return
        subprocess.run(command, check=False)
        self.say("  The new list is here every day: start this again and choose 2. To get it by email: docs/09-tool-setup.md")

    def menu(self, file):
        cfg = load_config(file) if file.exists() else None
        if cfg is None:
            self.say("Hello! Let's find you some jobs.")
            cfg = self.setup(file)
            self.search(cfg, first=True)
        while True:
            choice = self.one("What now?", "1 look for new jobs   2 show the last list   3 change my answers   4 how is my search doing?   "
                                           "5 look every day by itself   6 stop", usual="6")
            if choice == "1":
                self.search(cfg)
            elif choice == "2":
                lists = sorted(self.store.out.glob("2*.txt"))
                self.show(lists[-1].read_text(encoding="utf-8"), lists[-1]) if lists else self.say("  There is no list yet.")
            elif choice == "3":
                cfg = self.setup(file, cfg)
            elif choice == "4":
                self.say("\n" + insights.report(RunLog(self.store.log).lines(30), self.store.saved_postings(), cfg, 30))
            elif choice == "5":
                self.daily()
            else:
                return 0


def data_folder(talk_once=input, say=print):
    """The folder for the user's own files, asked once."""
    if paths.is_chosen() or (paths.data_dir() / "scanner-config.json").exists():
        return paths.data_dir()
    usual = Path.home() / "Job Hunt"
    say(f"Your answers and lists get their own folder. Press Enter for {usual}, or type another one.")
    return paths.set_data_dir(talk_once("  > ").strip().strip('"') or usual)


def main():
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        data = data_folder()
        store = Store(data / "scan")
        return Talk(store, PoliteClient(pace=1.0)).menu(data / "scanner-config.json")
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")
        return 0
    except (Busy, ValueError) as e:
        print(e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
