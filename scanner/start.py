"""Find jobs by answering a few plain questions. No AI, no settings to edit, nothing to install but Python.

  Windows:        double-click start.bat, or type:  py scanner/start.py
  Mac and Linux:  python3 scanner/start.py

The first time it asks what you are looking for and shows the first jobs. After that it is a small menu. Your answers are saved as
ordinary scanner settings, so an AI assistant can take over later, and everything in docs/06-daily-scan.md works too."""
from __future__ import annotations

import contextlib
import datetime as dt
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
import pipeline  # noqa: E402
from engine import find_employer, insights  # noqa: E402
from engine.jobs import norm_company  # noqa: E402
from engine.occupations import title_words  # noqa: E402
from engine.pay import number  # noqa: E402
from engine.places import countries_in  # noqa: E402
from engine.runlog import RunLog  # noqa: E402
from engine.scan import Scan  # noqa: E402
from engine.settings import Settings, load_config, shown  # noqa: E402
from engine.sources import BOARDS, SourceError  # noqa: E402
from engine.store import Busy, Store, write_text  # noqa: E402
from linkedin_jobs import LinkedIn, PoliteClient  # noqa: E402
from rate_jobs import LocalModel, NoAnswer  # noqa: E402

CURRENCY = {"united states": "USD", "canada": "CAD", "united kingdom": "GBP", "australia": "AUD", "new zealand": "NZD", "singapore": "SGD",
            "switzerland": "CHF", "india": "INR", "japan": "JPY", "south korea": "KRW", "sweden": "SEK", "norway": "NOK", "denmark": "DKK", "poland": "PLN",
            "czech republic": "CZK", "hungary": "HUF", "romania": "RON", "south africa": "ZAR", "united arab emirates": "AED", "saudi arabia": "SAR",
            "israel": "ILS", "turkey": "TRY", "brazil": "BRL", "mexico": "MXN", "philippines": "PHP", "malaysia": "MYR", "thailand": "THB",
            "hong kong": "HKD", "taiwan": "TWD", "kenya": "KES", "nigeria": "NGN", "pakistan": "PKR",
            **dict.fromkeys(("ireland", "germany", "france", "netherlands", "belgium", "austria", "spain", "italy", "portugal", "finland", "greece",
                             "luxembourg", "croatia", "estonia", "latvia", "lithuania"), "EUR")}
KNOWN_AMOUNTS = {"USD", "CAD", "GBP", "EUR", "AUD", "NZD", "CHF", "SGD"}      # there a number alone says whether it is an hour, a month or a year
# name, question, help, may be left empty
QUESTIONS = (
    ("titles", "Which jobs are you looking for?", "Put a comma between them, like: registered nurse, care assistant", False),
    ("place", "Where?", "Town, region, country, like: Leeds, England, United Kingdom", False),
    ("miles", "How far would you travel?", "Miles, or kilometres like: 30 km", True),
    ("remote", "Remote jobs in the whole country too? (yes or no)", "", True),
    ("hours", "Full-time, part-time, or both?", "", True),
    ("temporary", "Temporary and contract jobs too? (yes or no)", "", True),
    ("pay", "What is the least you would work for?", "Like: 38000 a year, 2600 a month, 550 a week or 21.50 an hour. Jobs that don't say their "
                                                     "pay are still shown", True),
    ("employers", "Any employers you would love to work for?", "Hospitals, school boards, a city, a shop, like: Cleveland Clinic, Home Depot", True),
    ("skip_employers", "Any employers to leave out?", "", True),
    ("skip_titles", "Words in a job title you don't want?", "Like: senior, manager, night", True),
    ("skills", "Skills or licences a good job would mention?", "Jobs that mention them come first. Like: phlebotomy, forklift, payroll", True),
    ("warn", "Anything you want a warning about?", "Like: nights, weekends, on-call, travel", True))
USUAL = {"miles": "25", "remote": "no", "hours": "both", "temporary": "yes"}


NOTHING = {"no", "none", "nope", "nothing", "n/a", "na", "any", "anything", "nobody", "not really", "no thanks", "not sure", "i don't know"}
# What people type about pay, and how often it is paid in a year.
PAID = (("two weeks|2 weeks|bi-?weekly|fortnight", 26), (r"hour|\bhr|/\s*h\b|p/?h\b", 2080), (r"\bday|daily", 260), (r"week|\bwk|p/?w\b", 52),
        (r"month|pcm", 12), (r"year|\byr|annum|annual|p/?a\b", 1))


def several(answer):
    """'registered nurse, care assistant' -> a list. "No" to a question that may be skipped is no answer, not a word to look for."""
    return [x.strip() for x in re.split(r"[,;\n]", answer or "") if x.strip() and x.strip(" .!").lower() not in NOTHING]


def yes(answer):
    return str(answer or "").strip().lower().startswith("y")


def in_miles(answer):
    n = number(answer) or 25
    return max(1, round(n / 1.609)) if re.search(r"\bk|km|kilo", str(answer), re.I) else int(n)


def answers_from(cfg):
    """Settings that an AI or the user wrote by hand -> the same as answers, so the questions start from them."""
    places = [x for x in (cfg.get("linkedin") or {}).get("searches") or [] if isinstance(x, dict)]
    here = next((x for x in places if not x.get("remote")), {})
    commas = lambda key: ", ".join(str(x[0] if isinstance(x, list) else x) for x in cfg.get(key) or [])
    block = cfg.get("contracts") or {}
    return {"titles": commas("keywords"), "title_words": commas("wanted_titles"), "place": here.get("location", ""), "miles": str(here.get("distance") or ""),
            "remote": "yes" if len(places) > 1 or cfg.get("allow_remote") else "no", "temporary": "no" if block.get("allowed") is False else "yes",
            "pay": str(cfg.get("pay_floor") or block.get("hourly_floor") or ""), "skip_employers": commas("exclude_companies"),
            "employers": ", ".join((cfg.get("linkedin") or {}).get("employers") or []), "skip_titles": commas("title_exclude_words"),
            "skills": commas("skills"), "warn": commas("watch_for"), "country": str(cfg.get("remote_country") or "")}


def least_pay(answer):
    """'38000', '38k', '2600 a month', '550 a week' or '21.50' -> (a year, an hour). The one that was not given is worked out for full-time."""
    answer = str(answer or "")
    m = re.search(r"\d[\d,.]*\s*k\b", answer, re.I)
    n = (number(m.group(0)) or 0) * 1000 if m else number(answer) or 0
    times = next((times for rx, times in PAID if re.search(rx, answer, re.I)), 2080 if n < 1000 else 12 if n < 10000 else 1)    # nobody works for 2,600 a year
    if times == 2080:
        return 0, n                             # Part-time work is fine then, so there is no yearly floor
    return int(n * times), round(n * times / 2080, 2)


def pay_unclear(answer, country):
    """38000, 2600 and 21.50 speak for themselves. 480 could be a day or a week, and a number in yen could be anything."""
    n = number(answer)
    return bool(n and not any(re.search(rx, answer, re.I) for rx, _ in PAID)
                and (100 <= n < 1000 and not re.search(r"\dk\b", answer, re.I) or CURRENCY.get(country.lower(), "USD") not in KNOWN_AMOUNTS))


def from_answers(a):
    """The settings that the answers decide on."""
    titles, country = several(a["titles"]), a.get("country") or a["place"].split(",")[-1].strip()
    searches = [{"location": a["place"], "distance": in_miles(a.get("miles"))}]
    if yes(a.get("remote")):
        searches.append({"location": country, "remote": True})
    (pay_year, pay_hour), hours = least_pay(a.get("pay")), str(a.get("hours") or "").lower()
    types = [t for t in ("internship", "seasonal", "volunteer") if t[:6] not in a["titles"].lower()]
    types += ["part-time"] if hours.startswith("full") else ["full-time"] if hours.startswith("part") else []
    banks = {"canada": ["canada-job-bank"], "united kingdom": ["nhs-jobs"]}.get(country.lower(), [])
    if country.lower() == "united kingdom" and re.search(r"teach|school|class|pupil|education|sencol?|learning", a["titles"], re.I):
        banks = [*banks, "teaching-vacancies"]
    return {
        "keywords": titles, "wanted_titles": several(a.get("title_words")) or title_words(titles), "title_exclude_words": several(a.get("skip_titles")),
        "linkedin": {"enabled": True, "searches": searches}, "job_banks": banks,
        "skills": several(a.get("skills")), "min_skills": 0, "min_skills_other_titles": 2, "watch_for": several(a.get("warn")), "exclude_types": types,
        "allow_remote": yes(a.get("remote")), "remote_country": country, "currency": CURRENCY.get(country.lower(), "USD"),
        "pay_floor": pay_year, "contracts": {"allowed": yes(a.get("temporary") or "yes"), "hourly_floor": pay_hour},
        "exclude_companies": several(a.get("skip_employers"))}


def make_settings(a, old=None):
    """The answers -> scanner settings. With older settings, only what a changed answer is about changes: the rest may have been set by
    hand or by an AI."""
    cfg, new = json.loads(json.dumps(old or {})), from_answers(a)
    was = from_answers(cfg["_answers"]) if cfg.get("_answers") else {}
    for key, value in new.items():
        if isinstance(value, dict):
            block = cfg.setdefault(key, {})
            block.update({k: v for k, v in value.items() if k not in block or v != (was.get(key) or {}).get(k)})
        elif key not in cfg or value != was.get(key):
            cfg[key] = value
    cfg.setdefault("email", {"mode": "none"})
    return {**cfg, "_answers": a}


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
            while key == "titles" and not several(a[key]):
                a[key] = self.one("Name at least one job. You can add more later.", "Like: cashier, warehouse worker", empty_ok=False)
            if key == "titles":
                usual = old.get("title_words") if a[key] == old.get(key) else ", ".join(title_words(several(a[key])))
                a["title_words"] = self.one(f"Job titles with one of these words will count: {usual}", "Enter if that is fine, or type your own list") or usual
            if key == "place":
                a[key] = self.place(a[key])
                known = countries_in(a[key])        # LinkedIn also has areas: "New York City Metropolitan Area"
                a["country"] = known.pop().title() if len(known) == 1 else self.one("Which country is that?", usual=a[key].split(",")[-1].strip())
            if key == "pay" and pay_unclear(a[key], a["country"]):
                a[key] += " a " + self.one("Is that an hour, a day, a week, a month or a year?", usual="week" if number(a[key]) < 1000 else "month")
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
            openings = {}
            for n, entry in enumerate(self.which(name, find_employer.by_name(name, rows, 6))):
                with contextlib.suppress(SourceError):
                    openings[n, json.dumps(entry)] = len(BOARDS[entry["ats"]].find_at(entry, ctx))
            if openings:        # the list can have an employer twice. No openings today is fine: there may be some tomorrow
                (_, entry), openings = max(openings.items(), key=lambda x: (x[1], -x[0][0]))
                watch.append(json.loads(entry))
            else:
                openings = None
            hit = LinkedIn(self.client).company(name)
            if hit:
                on_linkedin.append(hit["name"])
            self.say(f"  {name}: " + (f"{openings} openings on its own job site" if openings is not None else f"found on LinkedIn as {hit['name']}" if hit else
                                      "not found. Check how the name is written, or leave it out"))
        # Employers that this script didn't add (by hand, or by an AI) stay where they are.
        ours = cfg.get("_added") or {"watchlist": [], "employers": []}
        cfg["watchlist"] = [w for w in cfg.get("watchlist") or [] if w not in ours["watchlist"] and w not in watch] + watch
        cfg["linkedin"]["employers"] = [e for e in cfg["linkedin"].get("employers") or [] if e not in ours["employers"] and e not in on_linkedin] + on_linkedin
        cfg["_added"] = {"watchlist": watch, "employers": on_linkedin}
        return cfg

    def which(self, name, found):
        """-> the entries for the employer that is meant. Many have similar names, so ask when it isn't clear."""
        same = [e for e in found if norm_company(re.sub(r"^the ", "", e["company"], flags=re.I)) == norm_company(re.sub(r"^the ", "", name, flags=re.I))]
        if same or not found:
            return same
        names = list(dict.fromkeys(e["company"] for e in found))
        answer = self.one(f"Which {name} is it?", "   ".join(f"{n} {x}" for n, x in enumerate(names, 1)) + "   (Enter for none of these)")
        return [e for e in found if answer.isdigit() and 0 < int(answer) <= len(names) and e["company"] == names[int(answer) - 1]]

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
                a["experience"] = self.one("In a few words: what is your experience?", "Like: 6 years as a line cook, food safety certificate")
                facts = {**a, "place": f"{a['place']}. Anywhere within {in_miles(a.get('miles'))} miles of it is fine"
                                       + (", and remote work" if yes(a.get("remote")) else "")}
                labels = (("Jobs I want", "titles"), ("My experience", "experience"), ("Where", "place"), ("Least pay", "pay"), ("Hours", "hours"),
                          ("My skills and licences", "skills"), ("I don't want", "skip_titles"), ("I would rather not have", "warn"))
                write_text(about, "\n".join(f"{label}: {facts[key]}" for label, key in labels if facts.get(key)) + "\n")
            self.say(f"  It knows you from {about}. Add a few lines about your experience there: the more it knows, the better it sorts.")
        else:
            cfg["local_ai"] = {"enabled": False}
        return cfg

    # ---------- the menu ----------

    def setup(self, file, old=None):
        before = (old or {}).get("_answers") or (answers_from(old) if old else {})
        a = self.answers(before)
        cfg = make_settings(a, {**old, "_answers": before} if old else None)
        self.say("")
        cfg = self.local_ai(a, self.employers(several(a.get("employers")), cfg))
        write_text(file, json.dumps(cfg, indent=1, ensure_ascii=False))
        self.say(f"\nSaved in {file}\nIt looks for titles with: {', '.join(cfg['wanted_titles'])}")
        return cfg

    def search(self, cfg, first=False):
        s = Settings({**cfg, "max_detail_fetches": 24} if first else cfg)
        self.say(f"\nLooking. This takes {'3 to 8' if first else '3 to 12'} minutes, because LinkedIn turns fast readers away.\n")
        with self.store.lock(), self.client.at_most(s.max_minutes * 60):
            body, _, path = Scan(s, self.store, self.client, progress=jobscan.progress_printer()).run()
        self.show(body, path, cfg)

    def show(self, body, path, cfg=None):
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
            applied = [picks[n] for n, answer, _ in insights.parse_answers([text]) if answer == "applied" and n in picks]
            if applied and cfg is not None:     # never offered again, also not by another site, and kept in the list of applications
                cfg["exclude_postings"] = [*(cfg.get("exclude_postings") or []), *(f"{x['company']} | {x['title']} | {x['link']}" for x in applied)]
                write_text(self.file, json.dumps(cfg, indent=1, ensure_ascii=False))
                self.applications(applied)
            break
        self.store.mark_latest()        # the user has just read it

    def applications(self, applied=()):
        """PIPELINE.md, the same list that an AI assistant keeps. -> what is due and how it goes, as text."""
        file, bar = self.store.folder.parent / "PIPELINE.md", lambda x: str(x).replace("|", "/")
        text = file.read_text(encoding="utf-8") if file.exists() else (HERE.parent / "templates" / "profile" / "PIPELINE.md").read_text(encoding="utf-8")
        rows = [f"| {dt.date.today()} | {bar(x['company'])} | {bar(x['title'])} |  | Applied. Source: {x.get('source', 'other')} |  | APPLIED |" for x in applied]
        if rows:
            write_text(file, text.rstrip() + "\n" + "\n".join(rows) + "\n")
        rows = pipeline.read(text)
        return pipeline.report(rows, dt.date.today()) if rows else "No applications yet. Tell me after a list, like \"3 applied\", and it lands here."

    def daily(self, cfg):
        """Every day by itself. Without email the list opens on the screen, and only when there is something new."""
        at = ""
        while not at:
            m = re.fullmatch(r"\s*(\d{1,2})(?:[:.h](\d{2}))?\s*(am|pm)?\s*", self.one("At what time every day?", "Like 07:00 or 7:30 pm", "07:00"), re.I)
            hour = int(m.group(1)) % 12 + 12 * (m.group(3).lower() == "pm") if m and m.group(3) else int(m.group(1)) if m else 99
            if hour < 24 and int(m.group(2) or 0) < 60:
                at = f"{hour:02d}:{m.group(2) or '00'}"
            else:
                self.say("  That is not a time I understand.")
        if cfg["email"].get("mode") == "none":
            cfg["email"].update(open_list=True, skip_empty=True)
            write_text(self.file, json.dumps(cfg, indent=1, ensure_ascii=False))
        if sys.platform == "win32":
            command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "install-task.ps1"), "-Time", at]
        elif sys.platform == "darwin":
            command = ["bash", str(HERE / "install-launchagent.sh"), at]
        else:
            self.say(f"  Type crontab -e and add this line:\n  {int(at[3:])} {int(at[:2])} * * * bash '{HERE / 'run.sh'}'")
            return
        done = subprocess.run(command, check=False).returncode == 0
        self.say(f"  Done. Every day at {at}, while this computer is on, new jobs open on your screen. To get them by email: docs/09-tool-setup.md" if done else
                 "  That did not work. The lines above say why.")

    def menu(self, file):
        self.file = file
        cfg = {shown(k): v for k, v in load_config(file).items()} if file.exists() else None
        if cfg is None:
            self.say("Hello! Let's find you some jobs.")
            cfg = self.setup(file)
            self.search(cfg, first=True)
        while True:
            choice = self.one("What now?", "1 look for new jobs   2 show the last list   3 change my answers   4 how is my search doing?   "
                                           "5 look every day by itself   6 my applications   7 stop", usual="7")
            if choice == "1":
                self.search(cfg)
            elif choice == "2":
                lists = [(f.read_text(encoding="utf-8"), f) for f in sorted(self.store.out.glob("2*.txt"), key=lambda f: f.stat().st_mtime)]
                lists = [x for x in lists if "Link: " in x[0]] or lists         # the last one that had jobs
                self.show(*lists[-1], cfg) if lists else self.say("  There is no list yet.")
            elif choice == "3":
                cfg = self.setup(file, cfg)
            elif choice == "4":
                self.say("\n" + insights.report(RunLog(self.store.log).lines(30), self.store.saved_postings(), cfg, 30))
            elif choice == "5":
                self.daily(cfg)
            elif choice == "6":
                self.say("\n" + self.applications() + f"\n\nChange them here when you hear back: {self.store.folder.parent / 'PIPELINE.md'}")
            else:
                return 0


def data_folder(talk_once=input, say=print):
    """The folder for the user's own files, asked once."""
    if paths.is_chosen() or (paths.data_dir() / "scanner-config.json").exists():
        return paths.data_dir()
    usual = Path.home() / "Job Hunt"
    say(f"Your answers and lists get their own folder. Press Enter for {usual}, or type another one.")
    while True:
        folder = Path(talk_once("  > ").strip().strip('"') or usual).expanduser().resolve()
        if not paths.inside(folder, paths.kit_root()):
            return paths.set_data_dir(folder)
        say("  Not inside this kit, because a new download replaces it. Another folder?")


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
