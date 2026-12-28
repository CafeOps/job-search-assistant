"""Find jobs by answering a few plain questions. No AI, no settings to edit, nothing to install but Python.

  Windows:        double-click start.bat, or type:  py scanner/start.py
  Mac and Linux:  python3 scanner/start.py

It opens a page in your own browser (web.py). With --cli it asks its questions in this window instead. The first time it asks what you
are looking for and shows the first jobs. After that it is a small menu. Your answers are saved as
ordinary scanner settings, so an AI assistant can take over later, and everything in docs/06-daily-scan.md works too."""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import textwrap
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (str(HERE.parent / "tools"), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
import jobscan  # noqa: E402
import paths  # noqa: E402
import pipeline  # noqa: E402
from engine import find_employer, insights, network, newer  # noqa: E402
from engine.digest import _address  # noqa: E402
from engine.jobs import norm_company  # noqa: E402
from engine.occupations import another_job, search_words, title_words  # noqa: E402
from engine.pay import PER_DOLLAR, SYMBOL, number  # noqa: E402
from engine.places import countries_in, town_of  # noqa: E402
from engine.runlog import RunLog  # noqa: E402
from engine.scan import Scan  # noqa: E402
from engine.settings import AGENCIES, Settings, load_config, shown, standard, with_short_forms, words  # noqa: E402
from engine.sources import BOARDS, SourceError  # noqa: E402
from engine.store import Busy, NotNoted, Store, load, together, write_json, write_text  # noqa: E402
from linkedin_jobs import LinkedIn, PoliteClient, full_place, job_link, job_number, marked  # noqa: E402
from rate_jobs import LocalModel, NoAnswer, on_this_computer  # noqa: E402

CURRENCY = {"united states": "USD", "canada": "CAD", "united kingdom": "GBP", "australia": "AUD", "new zealand": "NZD", "singapore": "SGD",
            "switzerland": "CHF", "india": "INR", "japan": "JPY", "south korea": "KRW", "sweden": "SEK", "norway": "NOK",
            "denmark": "DKK", "poland": "PLN", "czech republic": "CZK", "hungary": "HUF", "romania": "RON", "south africa": "ZAR",
            "united arab emirates": "AED", "saudi arabia": "SAR", "israel": "ILS", "turkey": "TRY", "brazil": "BRL", "mexico": "MXN",
            "philippines": "PHP", "malaysia": "MYR", "thailand": "THB", "hong kong": "HKD", "taiwan": "TWD", "kenya": "KES",
            "nigeria": "NGN", "pakistan": "PKR", "iceland": "ISK", "liechtenstein": "CHF", "usa": "USD", "us": "USD", "uk": "GBP",
            **dict.fromkeys(("ireland", "germany", "france", "netherlands", "belgium", "austria", "spain", "italy", "portugal", "finland", "greece",
                             "luxembourg", "croatia", "estonia", "latvia", "lithuania", "bulgaria", "cyprus", "malta", "slovakia",
                             "slovenia"), "EUR")}
KNOWN_AMOUNTS = {"USD", "CAD", "GBP", "EUR", "AUD", "NZD", "CHF", "SGD"}      # there a number alone says whether it is an hour, a month or a year


def money(country, typed=""):
    """The money of the country, or else the three letters that were typed. "" when neither tells: never dollars by itself."""
    known = countries_in(country)
    code = CURRENCY.get(known.pop() if len(known) == 1 else country.strip().lower())
    typed = str(typed or "").strip().upper()
    return code or (typed if re.fullmatch("[A-Z]{3}", typed) and typed.lower() not in NOTHING else "")


# name, question, help, may be left empty
QUESTIONS = (
    ("titles", "Which jobs are you looking for?", "Put a comma between them, like: registered nurse, care assistant", False),
    ("place", "Where?", "Town and region, like: Leeds, England or Houston, TX", False),
    ("miles", "How far would you travel?", "Miles, or kilometres like: 30 km", True),
    ("remote", "Remote jobs in the whole country too? (yes, no, or only remote)", "", True),
    ("hours", "Full-time, part-time, or both?", "", True),
    ("temporary", "Temporary and contract jobs too? (yes or no)", "", True),
    ("pay", "What is the least you would work for?", "Like: 38000 a year, 2600 a month, 550 a week or 21.50 an hour. Jobs that don't say their "
                                                     "pay are still shown", True),
    ("employers", "Any employers you would love to work for?", "A hospital, a school board, a shop, like: Cleveland Clinic, Home Depot. "
                                                               "No idea? Type your town, to see employers with that name", True),
    ("skip_employers", "Any employers to leave out?", "", True),
    ("skip_titles", "Words in a job title you don't want?", "Like: senior, manager, night", True),
    ("skills", "Skills or licences a good job would mention?", "Jobs that mention them come first. Like: phlebotomy, forklift, payroll", True),
    ("warn", "Anything you want a warning about?", "Like: nights, weekends, on-call, travel", True))
USUAL = {"miles": "25", "remote": "no", "hours": "both", "temporary": "yes"}


NOTHING = {"yes", "y", "yep", "yeah", "ok", "okay", "fine", "good", "sure", "correct", "enter", "that is fine", "that's fine",
           "looks good", "no", "none", "nope", "nothing", "n/a", "na", "any", "anything", "nobody", "not really", "no thanks",
           "not sure", "i don't know", "n", "skip", "pass"}
SKIP = ("skip", "pass")
KM = re.compile(r"\d\s*(?:km|kilom)", re.I)
SHORT_COUNTRY = {"us": "United States", "usa": "United States", "uk": "United Kingdom", "gb": "United Kingdom", "ca": "Canada", "au": "Australia",
                 "aus": "Australia", "ie": "Ireland", "nz": "New Zealand"}
# "Acme, Inc." is one employer. On its own, "Inc." would stand for thousands.
LEGAL_ONLY = re.compile(r"(?:inc|incorporated|l\.?l\.?c|llp|ltd|limited|plc|corp|co|pty(?: ltd)?|gmbh|ulc)\.?", re.I)
# What people type about pay, and how often it is paid in a year.
PAID = (("two weeks|2 weeks|bi-?weekly|fortnight", 26), (r"hour|\bhr|/\s*h\b|p/?h\b", 2080), (r"\bday|daily", 260), (r"week|\bwk|p/?w\b", 52),
        (r"month|pcm", 12), (r"year|\byr|annum|annual|p/?a\b", 1))


def several(answer):
    """'registered nurse, care assistant' -> a list. A plain yes or no is no answer to these questions, and not a word to look for."""
    return [x.strip() for x in re.split(r"[,;\n]", answer or "") if x.strip() and x.strip(" .!").lower() not in NOTHING]


def employer_names(answer):
    return [x for x in several(answer) if not LEGAL_ONLY.fullmatch(x)]


def country_name(typed):
    """'UK', 'England', 'au' -> the name that the currency and the job banks go by."""
    known = countries_in(typed)
    return SHORT_COUNTRY.get(typed.lower().replace(".", "").strip()) or (known.pop().title() if len(known) == 1 else typed)


def country_of(place):
    """The country of a place as people write it. -> (its name, is it sure?)"""
    known = countries_in(place)
    return (known.pop().title(), True) if len(known) == 1 else (country_name(full_place(place).split(",")[-1].strip()), False)


def usual_answer(key, country):
    """What an empty answer to a question stands for."""
    return "40 km" if key == "miles" and country.lower() not in ("united states", "united kingdom") else USUAL.get(key, "")


def unwanted(answer):
    """'no nights, manager' -> nights, night, manager. People write the "no" again, and an ad says "Night Shift"."""
    bare = [re.sub(r"^(?:no|not|never|without)\s+", "", y, flags=re.I) for x in several(answer) for y in re.split(r"\s+n?or\s+", x)]
    return list(dict.fromkeys(y for x in bare for y in ((x, x[:-1]) if re.search(r"[a-z]{3}[^s\W]s$", x, re.I) else (x,))))


# Out goes "Reed Recruitment", but not Walter Reed hospital. The short names are still flagged as an agency.
ALL_AGENCIES = [{"kelly": "kelly services", "hays": "hays recruitment", "reed": "reed recruitment"}.get(x, x) for x in AGENCIES]
ANY_AGENCY = re.compile(r"(?:no |any |all )?(?:(?:staffing|temp|temporary|recruiting|recruitment|employment|job) )?"
                        r"(?:agenc(?:y|ies)|recruiters|staffing(?: compan(?:y|ies))?)", re.I)


def yes(answer):
    return bool(re.match(r"\s*(?:y|ja\b|oui\b|s[i\u00ed]\b|sure|ok|of course|please|only remote|remote|both|1$)", str(answer or ""), re.I))


def agreed(answer):
    """A clear yes to a yes-or-no question. "Please don't" and "yesterday" are none."""
    return bool(re.fullmatch(r"\W*(?:y|ja|oui|s[i\u00ed]|yes|yep|yeah|yup|ok|okay|sure|of course|that's right|correct)"
                             r"(?:,? (?:please|thanks|thank you|do|it is))?\W*", str(answer or ""), re.I))


def in_miles(answer):
    """'25', '30 km', or a time: an hour is about 30 miles."""
    answer = str(answer or "").lower()
    n = number(answer)
    if re.search(r"hour|\bhrs?\b|\d\s*h\b|\d\s*min", answer):
        h, m = re.search(r"(\d+(?:\.\d+)?)\s*h", answer), re.search(r"(\d+)\s*min", answer)
        hours = (float(h.group(1)) if h else 0) + (int(m.group(1)) / 60 if m else 0) or (0.5 if re.search(r"half (?:an )?hour", answer) else 1)
        return round(max(5, min(100, (hours + 0.5 * ("and a half" in answer)) * 30)))
    if n is None and re.search(r"any|no limit|matter|far", answer):
        return 100
    return max(1, round((n or 25) / 1.609) if re.search(r"\d\s*k\b|\d\s*km|kilomet", answer) else int(n or 25))


# The settings that hold a list, and the ones that hold a block in { }.
LISTS = ("keywords", "wanted_titles", "skills", "must_mention", "watch_for", "title_exclude_words", "title_exclude_seniority", "title_exceptions",
         "exclude_types", "exclude_levels", "exclude_companies", "include_companies", "exclude_postings", "flag_companies", "agency_words",
         "location_words", "job_banks", "watchlist")
BLOCKS = ("linkedin", "contracts", "email", "job_alerts", "local_ai")


def as_list(value):
    """"cook" -> ["cook"], like the search reads it. What nobody can read as a list stays as it is."""
    if value in (None, ""):
        return []
    return [value] if isinstance(value, str) else value


def in_one_shape(cfg):
    """Settings from an older version or written by hand -> the same ones, in the names and shapes that this program writes."""
    cfg = {shown(key): value for key, value in standard(cfg).items()}
    cfg.update({key: as_list(cfg[key]) for key in LISTS if key in cfg})
    cfg.update({key: cfg[key] or {} for key in BLOCKS if key in cfg})
    if isinstance(cfg.get("linkedin"), dict):
        cfg["linkedin"] = linkedin = dict(cfg["linkedin"])
        for key in {"searches", "employers"} & set(linkedin):
            linkedin[key] = [linkedin[key]] if linkedin[key] and isinstance(linkedin[key], dict) else as_list(linkedin[key] or None)
    added = cfg.get("_added")
    if added and not (isinstance(added, dict) and all(isinstance(added.get(key), list) for key in ("watchlist", "employers"))):
        del cfg["_added"]
    if unreadable(cfg) or not (cfg.get("_answers") or cfg.get("_unfinished")):
        return cfg
    typed = cfg["_answers"] if isinstance(cfg.get("_answers"), dict) else {}          # an answer that is missing comes from the settings
    typed = {key: ", ".join(map(str, value)) if isinstance(value, list) else str(value) for key, value in typed.items() if value is not None}
    return {**cfg, "_answers": {**answers_from(cfg), **typed}}


def unreadable(cfg):
    """-> the names of the settings that have a shape which nobody can read"""
    linkedin = cfg.get("linkedin") if isinstance(cfg.get("linkedin"), dict) else {}
    return [*(key for key in LISTS if not isinstance(cfg.get(key, []), list)), *(key for key in BLOCKS if not isinstance(cfg.get(key, {}), dict)),
            *(f"linkedin.{key}" for key in ("searches", "employers") if not isinstance(linkedin.get(key, []), list))]


def answers_from(cfg):
    """Settings that an AI or the user wrote by hand -> the same as answers, so the questions start from them."""
    def listed(key):
        return ", ".join(str(x[0] if isinstance(x, list) else x) for x in cfg.get(key) or [] if x)

    linkedin, contracts = cfg.get("linkedin") or {}, cfg.get("contracts") or {}
    s = Settings({key: cfg[key] for key in ("linkedin", "contracts", "allow_remote") if key in cfg})        # reads them like the search does
    places = s.searches()
    here = next((x for x in places if not x["remote"]), {})
    kinds = " ".join(map(str, cfg.get("exclude_types") or [])).lower()
    return {
        "titles": listed("keywords"), "title_words": listed("wanted_titles"),
        "place": here.get("location", ""), "miles": str(here.get("distance") or ""),
        "remote": "only remote" if places and not here else "yes" if len(places) > 1 or cfg.get("allow_remote") and s.allow_remote else "no",
        "temporary": "yes" if s.contracts_allowed else "no",
        "hours": "full-time" if "part-time" in kinds else "part-time" if "full-time" in kinds else "both",
        "pay": str(cfg.get("pay_floor") or contracts.get("hourly_floor") or ""), "skip_employers": listed("exclude_companies"),
        "employers": ", ".join(map(str, linkedin.get("employers") or [])), "skip_titles": listed("title_exclude_words"),
        "skills": listed("skills"), "warn": listed("watch_for"), "country": str(cfg.get("remote_country") or "")}


def earlier_answers(old):
    """The answers that the questions start from. The money that the settings count in now is the usual one. Settings without one count in dollars."""
    return {**(old.get("_answers") or answers_from(old)), "money": str(old.get("currency") or "USD").replace("XXX", "")} if old else {}


def only_remote(a):
    """"Only remote", "remote only", "fully remote". But "local only" is the opposite."""
    return bool(re.search(r"^\s*only\W*$|only (?:\w+ )?(?:remote|from home|at home)|(?:remote|from home|at home) only|"
                          r"fully remote|100\s?% remote", str(a.get("remote") or ""), re.I))


def least_pay(answer):
    """'38000', '38k', '2600 a month', '550 a week' or '21.50' -> (a year, an hour). The one that was not given is worked out for full-time."""
    answer = str(answer or "")
    m = re.search(r"\d[\d,.]*\s*(?:k|thousand|grand)\b", answer, re.I)
    n = (number(m.group(0)) or 0) * 1000 if m else number(answer) or 0
    usual = 2080 if n < 1000 else 12 if n < 10000 else 1        # nobody works for 2,600 a year
    times = next((times for rx, times in PAID if re.search(rx, answer, re.I)), usual)
    if times == 2080:
        return 0, n                             # Part-time work is fine then, so there is no yearly floor
    return int(n * times), round(n * times / 2080, 2)


def pay_unclear(answer, country):
    """38000, 2600 and 21.50 speak for themselves. 480 could be a day or a week, and a number in yen could be anything."""
    n = number(answer)
    return bool(n and not any(re.search(rx, answer, re.I) for rx, _ in PAID)
                and (100 <= n < 1000 and not re.search(r"\d\s*(?:k|thousand|grand)\b", answer, re.I) or money(country) not in KNOWN_AMOUNTS))


def from_answers(a):
    """The settings that the answers decide on."""
    titles, country = several(a["titles"]), a.get("country") or a["place"].split(",")[-1].strip()
    searches = [{"location": a["place"], "distance": in_miles(a.get("miles"))}]
    if yes(a.get("remote")) or only_remote(a):
        searches = [*([] if only_remote(a) else searches), {"location": country, "remote": True}]
    (pay_year, pay_hour), hours = least_pay(a.get("pay")), str(a.get("hours") or "").lower()
    full, part = "full" in hours and "part" not in hours, "part" in hours and "full" not in hours       # "full-time or part-time" is both
    currency = money(a.get("country") or a["place"], a.get("money"))
    if not currency:
        pay_year = pay_hour = 0         # nobody knows which money that is, so pay hides no job
    types = [t for t in ("internship", "seasonal", "volunteer") if t[:6] not in a["titles"].lower()]
    types += ["part-time"] if full else ["full-time"] if part else []
    banks = {"canada": ["canada-job-bank"], "united kingdom": ["nhs-jobs"]}.get(country.lower(), [])
    if country.lower() == "united kingdom" and re.search(r"teach|school|class|pupil|education|sencol?|learning", a["titles"], re.I):
        banks = [*banks, "teaching-vacancies"]
    # "office administrator" also brings "office manager". Not for somebody who doesn't want "manager".
    skip, typed = words(with_short_forms(unwanted(a.get("skip_titles")))), {t.lower() for t in titles}
    wanted = [w for w in several(a.get("title_words")) or title_words(titles) if w.lower() in typed or not (skip and skip.search(w))]
    return {
        "keywords": search_words(titles), "wanted_titles": wanted, "title_exclude_words": [*unwanted(a.get("skip_titles")), *another_job(titles)],
        "linkedin": {"enabled": True, "searches": searches}, "job_banks": banks,
        "skills": several(a.get("skills")), "min_skills": 0, "min_skills_other_titles": 2,
        "watch_for": several(a.get("warn")), "exclude_types": types,
        "allow_remote": len(searches) > 1 or bool(searches[0].get("remote")), "remote_country": country, "currency": currency or "XXX",
        "pay_floor": pay_year, "contracts": {"allowed": yes(a.get("temporary") or "yes"), "hourly_floor": pay_hour},
        "exclude_companies": [w for x in employer_names(a.get("skip_employers")) for w in (ALL_AGENCIES if ANY_AGENCY.fullmatch(x) else [x])]}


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


def about_text(a):
    """The answers, as something an AI can read about the user."""
    if only_remote(a):
        place = f"Only remote work in {a.get('country')}"
    else:
        place = f"{a.get('place')}. Anywhere within {in_miles(a.get('miles'))} miles of it is fine"
        if yes(a.get("remote")):
            place += ", and remote work"
    facts = {**a, "place": place}
    labels = (("Jobs I want", "titles"), ("My experience", "experience"), ("Where", "place"), ("Least pay", "pay"), ("Hours", "hours"),
              ("My skills and licences", "skills"), ("I don't want", "skip_titles"), ("I would rather not have", "warn"))
    return "\n".join(f"{label}: {facts[key]}" for label, key in labels if several(facts.get(key))) + "\n"


HELLO = """Hello! Let's find you some jobs.
This runs on your own computer and only looks for jobs. It never applies for you and never writes to an employer.
You answer a few plain questions (it asks LinkedIn about a place or employer you type), then get a first list."""

CHAT = """Help me decide about one job. Use only what is written here. If something isn't here, say so and ask me. \
Never make up experience, numbers or certificates.

1. Should I apply? Start with APPLY, MAYBE or SKIP, and one sentence why.
2. What the ad says is a must: for each one, whether I have it, don't have it, or you can't tell.
3. What I should find out first: pay, hours, shifts, travel, how long the contract is.
4. Then ask me if I want a short cover letter in plain words, or five interview questions with notes for my answers.

ABOUT ME
{about}

THE JOB
{job}
"""


# What "how is my search doing" offers to change, in the words of the questions.
STEPS = {"min_stack_hits": "ask an ad to name only {} of your skills",
         "min_stack_hits_offtitle": "ask only {} of your skills of a job with another title",
         "pay_floor": "go down to {} a year", "contracts.hourly_floor": "go down to {} an hour",
         "contracts.min_months": "take contracts from {} months"}


CRON_OFF = "Type crontab -e and take out the line with run.sh"         # on Linux nothing else knows about it


def amount(value, currency):
    """11.7 -> \u00a311.70, and 24000 -> $24,000"""
    sign = SYMBOL.get(currency) or (f"{currency} " if currency in PER_DOLLAR else "$")
    return sign + (f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}")


def job_id_of(x):
    """The number that the site gave to a job, for one without a link. "" when it has none that exclude_postings can read."""
    number_ = str(x.get("id") or "").split(":")[-1]
    return number_ if re.fullmatch(r"[^\s|]*\d[^\s|]*", number_) else ""


def applied_line(x):
    """How exclude_postings names a job that the user applied for."""
    return f"{x['company']} | {x['title']} | {x['link'] or job_id_of(x)}"


def applied_row(x):
    """Its row in PIPELINE.md, behind the date."""
    company, title, link = (str(x[key]).replace("|", "/") for key in ("company", "title", "link"))
    where = link or (f"Job number: {job_id_of(x)}" if job_id_of(x) else "")
    return f" | {company} | {title} |  | Applied. Source: {x.get('source', 'other')}. {where} |  | APPLIED |"


def table_lines(text):
    """The lines of the tables in PIPELINE.md as they are, because people give their columns other names and leave some out."""
    return [line for line in text.splitlines() if line.lstrip().startswith("|")]


def has_link(line, link):
    """Is this link in the line? /1 is not /10 and not /1/2, but it is /1?from=mail. A link inside another address doesn't count."""
    for found in re.finditer(rf"{re.escape(link.rstrip('/'))}/?(?![\w/%~+=@-]|[.,;:]\w)", line):
        word_before = re.split(r"[\s|<>()\[\]*\"',;]", line[:found.start()])[-1]
        if "://" not in word_before:
            return True
    return False


def is_noted(x, text):
    """Is the application for this job in PIPELINE.md? A job without a link goes by its employer and title, and by its number when the
    line names one."""
    company, title, link = (" ".join(str(x[key]).replace("|", "/").split()) for key in ("company", "title", "link"))
    if link:
        return any(has_link(line, link) for line in table_lines(text))
    for line in table_lines(text):
        cells, numbered = {" ".join(cell.split()) for cell in line.split("|")}, re.search(r"Job number: ([^\s|]+)", line)
        if {company, title} <= cells and (not numbered or numbered[1] == job_id_of(x)):
            return True
    return False


def batch_of(body):
    """Which scan made this list. "" when it doesn't say."""
    found = re.search(r"^Batch: (\S+)", body, re.M)
    return found[1] if found else ""


def to_clipboard(text):
    """-> True when the text is ready to paste."""
    tool, data = ("clip", text.encode("utf-16")) if sys.platform == "win32" else ("pbcopy", text.encode("utf-8"))
    try:
        return bool(shutil.which(tool)) and subprocess.run([tool], input=data, check=False).returncode == 0
    except OSError:
        return False


class Talk:
    """Asks and shows. ask and say can be replaced, for the tests."""

    def __init__(self, store, client, ask=input, say=print, find_ai=LocalModel, open_page=None, copy=lambda text: False):
        self.store, self.client, self.ask, self.say, self.find_ai, self.open_page, self.copy = store, client, ask, say, find_ai, open_page, copy
        self.file = None

    def one(self, question, help_text="", usual="", empty_ok=True, skip=None):
        """"skip" and "pass" are the same as Enter, unless skip says what they stand for."""
        self.say(f"\n{question}" + (f"\n  {help_text}" if help_text else ""))
        return self.typed(usual, empty_ok, skip)

    def typed(self, usual="", empty_ok=True, skip=None):
        """The answer to a question that was just shown."""
        while True:
            answer = self.ask(f"  [{usual}] > " if usual else "  > ").strip()
            if answer.lower().strip(" .!") in SKIP:
                answer = usual if skip is None else skip
            answer = answer or usual
            if answer or empty_ok:
                return "" if answer == "-" else answer
            self.say("  This one is needed.")

    def pick(self, question, names, several=False):
        """A question with a numbered list. -> the numbers that were typed"""
        return self.one(question, "   ".join(f"{n} {x}" for n, x in enumerate(names, 1))
                        + ("   (like: 2 5, or Enter for none)" if several else "   (Enter for none of these)"))

    def answers(self, old=None):
        old, a = old or {}, {}
        for key, question, help_text, empty_ok in QUESTIONS:
            a[key] = self.one(question, help_text, old.get(key) or usual_answer(key, a.get("country", "")), empty_ok)
            while key == "titles" and not several(a[key]):
                a[key] = self.one("Name at least one job. You can add more later.", "Like: cashier, warehouse worker", empty_ok=False)
            if key == "titles":
                same = a[key] == old.get(key)
                a["title_words"] = self.words_that_count(old.get("title_words") if same else ", ".join(title_words(several(a[key]))))
            if key == "miles" and re.search(r"[a-z]", a[key], re.I) and not KM.search(a[key]):
                self.say(f"  That is about {in_miles(a[key])} miles.")
            if key == "place":
                a[key] = self.place(a[key])
                a["country"], sure = country_of(a[key])         # LinkedIn also has areas: "New York City Metropolitan Area"
                if not sure:
                    a["country"] = country_name(self.one("Which country is that?", usual=a["country"]))
            if key == "pay" and a[key] != old.get(key) and pay_unclear(a[key], a["country"]):       # a kept one is read already
                known = money(a["country"])      # for other money there is no safe guess: a year taken as a month hides every job
                usual = ("week" if number(a[key]) < 1000 else "month") if known else ""
                a[key] += " a " + self.one(f"Is {a[key]} for an hour, a day, a week, a month or a year?", usual=usual, empty_ok=bool(known))
            if key == "pay" and number(a[key]) and not money(a["country"]):
                a["money"] = self.one("Which money is that? Its three letters, like: EUR or USD", "Without them, pay hides no job",
                                      old.get("money", ""))
                while a["money"] and not money("", a["money"]):
                    a["money"] = self.one("Three letters, like: EUR or USD. Or press Enter to leave pay out.")
        return a

    def words_that_count(self, usual):
        """Which words in a job title count. usual: the ones that go with the jobs."""
        typed = self.one(f"Job titles with one of these words will count: {usual}", "Enter if that is fine, or type your own list")
        if typed.lower().strip(" .!") in ("n", "no", "nope"):
            typed = self.one("Which words should count?", f"With commas, like: {usual}")
        return typed if several(typed) else usual

    def place(self, typed):
        """The place as LinkedIn writes it, so the search is not about another town with that name."""
        while True:
            hit = LinkedIn(self.client).place(typed)
            if hit is False:                # it could not be asked right now
                return typed
            if hit and (hit["name"].lower() == typed.lower() or agreed(self.one(f"Is this the place: {hit['name']}? (yes or no)", usual="yes"))):
                return hit["name"]
            again = self.one("Which place then?" if hit else "LinkedIn doesn't know that place. Is there a bigger town near it?",
                             "Town, region, country" + ("" if hit else ". Enter keeps what you typed"), usual="" if hit else typed, empty_ok=False)
            if not hit and again == typed:
                return typed
            typed = again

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
        towns, self.named = {town_of(x["location"]).lower() for x in Settings(cfg).searches()}, []
        linkedin = LinkedIn(self.client, load(self.store.lookups_file, {}))         # the scan reads this file, so it need not ask again
        for typed in names:
            for name, entries in self.meant(typed, rows, ctx, typed.lower() in towns):
                self.named.append(typed if "/" in typed else name)
                hit, openings = linkedin.company(name), {}
                if hit and not entries:         # typed "ohio health", and it writes itself OhioHealth
                    entries = [e for e in find_employer.by_name(hit["name"], rows) if norm_company(e["company"]) == norm_company(hit["name"])]
                for n, entry in enumerate(entries):
                    with contextlib.suppress(SourceError):
                        openings[n, json.dumps(entry)] = len(BOARDS[entry["ats"]].find_at(entry, ctx))
                if openings:        # the list can have an employer twice. No openings today is fine: there may be some tomorrow
                    (_, entry), openings = max(openings.items(), key=lambda x: (x[1], -x[0][0]))
                    watch.append(json.loads(entry))
                else:
                    openings = None
                if hit:
                    on_linkedin.append(hit["name"])
                if openings is not None:
                    where = f"{openings} openings on its own job site"
                elif hit:
                    where = f"found on LinkedIn as {hit['name']}"
                else:
                    where = "not found. Check how the name is written, or leave it out"
                self.say(f"  {name}: {where}")
        write_json(self.store.lookups_file, {k: v for k, v in linkedin.lookups.items() if v})
        # Employers that this script didn't add (by hand, or by an AI) stay where they are.
        ours = cfg.get("_added") or {"watchlist": [], "employers": []}
        cfg["watchlist"] = [w for w in cfg.get("watchlist") or [] if w not in ours["watchlist"] and w not in watch] + watch
        by_hand = [e for e in cfg["linkedin"].get("employers") or [] if e not in ours["employers"] and e not in on_linkedin]
        cfg["linkedin"]["employers"] = by_hand + on_linkedin
        cfg["_added"] = {"watchlist": watch, "employers": on_linkedin}
        return cfg

    def meant(self, name, rows, ctx, is_town):
        """What was typed: the link of a job site, an employer, or the user's town. -> [(employer, its entries in the open list)]."""
        if re.search(r"://|^www\.|\w\.\w+/", name):
            try:
                entry, _ = find_employer.find(name, "", ctx)
                return [(entry["company"], [entry])]
            except SourceError as e:
                self.say(f"  {name}: {e}")
                return []
        found = find_employer.by_name(name, rows, 12 if is_town else 6)
        if not is_town:
            entries = self.which(name, found)
            return [(entries[0]["company"] if entries else name, entries)]
        names = list(dict.fromkeys(e["company"] for e in found))
        if not names:
            self.say(f"  No employers with {name} in their name.")
            return []
        answer = self.pick(f"Employers with {name} in their name. Which ones do you want?", names, several=True)
        return [(x, [e for e in found if e["company"] == x]) for n, x in enumerate(names, 1) if str(n) in re.findall(r"\d+", answer)]

    def which(self, name, found):
        """-> the entries for the employer that is meant. Many have similar names, so ask when it isn't clear."""
        def plain(employer):
            return norm_company(re.sub(r"^the ", "", employer, flags=re.I))

        same = [e for e in found if plain(e["company"]) == plain(name)]
        if same or not found:
            return same
        names = list(dict.fromkeys(e["company"] for e in found))
        answer = self.pick(f"Which {name} is it?", names)
        return [e for e in found if answer.isdigit() and 0 < int(answer) <= len(names) and e["company"] == names[int(answer) - 1]]

    def local_ai(self, a, cfg, changed=True):
        """When Ollama, LM Studio or the like runs on this computer, it can read each pick. What it knows about the user is in about.txt.
        A yes is for one model at one address, and any other one needs a new yes. After changed answers it is asked again, so it can be
        switched on and off."""
        old = cfg["local_ai"] if isinstance(cfg.get("local_ai"), dict) else {}
        on = Settings(cfg).local_ai_on
        if old and not on and not changed:
            return cfg
        url, name = str(old.get("url") or ""), str(old.get("model") or "")
        if on and changed and url and name:
            question = f"Your local AI ({name}) reads each job and says whether it fits you. Shall it go on? (yes or no)"
            if not agreed(self.one(question, usual="yes")):
                cfg["local_ai"] = {**old, "enabled": False}
                return cfg
        for want in dict.fromkeys(((url, name), ("", ""))):     # the one that is written down, or else any
            try:
                found = self.find_ai(*want, only=True)
                break
            except NoAnswer:
                pass
        else:
            return cfg
        if on and url and name and want == (url, name):
            return cfg
        gone = f"Your local AI {name} is not answering. " if on and url and name else ""
        there = "a local AI on this computer" if on_this_computer(found.url) else f"an AI at {found.url}, not on this computer"
        question = f"{gone}There is {there} ({found.model}). Shall it read each job and say whether it fits you? (yes or no)"
        answer = self.one(question, usual="" if on else "no")
        if agreed(answer):
            mine = old.get("about") or "about.txt"
            cfg["local_ai"] = {**old, "enabled": True, "about": mine, "url": found.url, "model": found.model}
            file = self.about(a) if mine == "about.txt" else self.store.folder.parent / mine
            self.say(f"  It knows you from {file}. Add a few lines about your experience there: the more it knows, the better it sorts.")
        elif not on or not gone and answer.lower().startswith("n"):       # an earlier yes stays until a no is typed
            cfg["local_ai"] = {**old, "enabled": False}
        return cfg

    def about(self, a):
        """about.txt: what an AI may know about the user. Made from the answers the first time, after that it is the user's own. -> the file."""
        file = self.store.folder.parent / "about.txt"
        if not file.exists():
            a["experience"] = self.one("In a few words: what is your experience?", "Like: 6 years as a line cook, food safety certificate")
            write_text(file, about_text(a))
        return file

    def keep_about_true(self, before, a):
        """After new answers: about.txt changes with them, unless the user wrote in it."""
        file = self.store.folder.parent / "about.txt"
        a["experience"] = before.get("experience", "")
        if file.exists() and about_text(before) != about_text(a):
            if file.read_text(encoding="utf-8") == about_text(before):
                write_text(file, about_text(a))
            else:
                self.say(f"  You wrote in {file} yourself. Check that it still says what you want, because an AI reads it.")

    def how_is_it_going(self, cfg):
        """The log in plain words, and then every step that would have added jobs, as a yes or no question."""
        postings = self.store.saved_postings()
        self.say("\n" + insights.report(RunLog(self.store.log).lines(30), postings, cfg, 30, plain=True))
        steps = self.looser(cfg, postings)
        for step, jobs, words_ in steps:
            some = "; ".join(f"{p['title']} - {p['company']}" for p in jobs[:3])
            if agreed(self.one(f"What if you {words_}? Then {len(jobs)} more would have fitted: {some}. Shall I change it? (yes or no)", usual="no")):
                cfg = self.loosen(cfg, step)
                self.say("\n".join(["  Changed, from the next search on. These are the ones it kept out:",
                                    *(f"  - {p['title']} - {p['company']} ({p['location']}): {p['link']}" for p in jobs[:15])]))
        if postings and not steps:
            self.say("   Loosening your answers a little would not have added a job. More or other job titles help more: choose 3.")
        return cfg

    @staticmethod
    def looser(cfg, postings):
        """Every step that would have added jobs. -> [({setting: new value}, the jobs, the step in words)]"""
        def in_words(key, value):
            return STEPS[key].format(amount(value, cfg.get("currency") or "USD") if "floor" in key else value)
        return [(step, jobs, " and ".join(in_words(key, value) for key, value in step.items()))
                for step, jobs in (insights.better(postings, cfg) if postings else [])]

    def loosen(self, cfg, step):
        """Take such a step, and save it. -> the new settings"""
        cfg = {shown(k): v for k, v in insights.change(cfg, [f"{key}={value}" for key, value in step.items()]).items()}
        year, hour = step.get("pay_floor"), step.get("contracts.hourly_floor")
        if (year or hour) and cfg.get("_answers"):      # the question about pay then shows the new figure, and the old one can be typed again
            before = dict(cfg["_answers"])
            cfg["_answers"]["pay"] = f"{year} a year" if year else f"{hour} an hour"
            self.keep_about_true(before, cfg["_answers"])
        write_text(self.file, json.dumps(cfg, indent=1, ensure_ascii=False))
        return cfg

    def ask_an_ai(self, cfg):
        """One job and what the user said about themself, as a question for any AI chat, a free one too."""
        picks = insights.numbered_picks(RunLog(self.store.log).lines(60))
        answer = self.one("Which job? Its number in the last list, or paste the link of any LinkedIn job.",
                          "   ".join(f"{n} {x['title']} - {x['company']}" for n, x in sorted(picks.items())))
        if "linkedin.com" in answer and job_number(answer):
            try:
                x, text = self.linkedin_ad(answer)
            except ValueError as e:
                return self.say(f"  {e}")
        else:
            x = picks.get(int(answer)) if answer.isdigit() else None
            if x is None:
                return self.say("  That number is not in the list." if picks else "  There is no list with jobs yet.")
            x, text = self.with_ad(x)
        question, file = self.question_for_ai(cfg, x, text)
        self.say("  It is copied. Open ChatGPT, Claude, Gemini or your own AI and paste it." if self.copy(question) else
                 f"  Copy everything from {file} and paste it in ChatGPT, Claude, Gemini or your own AI.")

    def linkedin_ad(self, link):
        """The job behind a LinkedIn link -> (the job, the text of its ad). Raises ValueError with a sentence for the user."""
        state, _, d = LinkedIn(self.client).read(job_number(link))
        if state != "ok":
            raise ValueError("This job is closed." if state == "closed" else "LinkedIn doesn't show this job right now. Try again in a minute.")
        return {**d, "link": job_link(job_number(link))}, d["description"]

    def with_ad(self, x):
        """A job of the last list -> (the job, the text of its ad)"""
        ad = next((p for p in self.store.saved_postings() if p["id"] == x["id"]), {})
        return {**x, "salary_box": ad.get("salary_box")}, ad.get("desc", "")

    def question_for_ai(self, cfg, x, text):
        """One job and the user, as a question for an AI. -> (the question, the file that has it too)"""
        a = cfg.get("_answers") or answers_from(cfg)
        pay = x.get("pay") or (f"the ad says {x['salary_box'][:80]}" if x.get("salary_box") else "none found in the ad")
        link = _address(x) or "(no public address)"
        job = marked(text or "(open the link and paste the ad here)", f"{x['title']} - {x['company']}", x["location"], f"Pay: {pay}", link)
        question = CHAT.format(about=self.about(a).read_text(encoding="utf-8").strip(), job="\n".join(job))
        cfg["_answers"] = a         # with the experience, so it isn't asked again
        write_text(self.file, json.dumps(cfg, indent=1, ensure_ascii=False))
        file = self.store.folder.parent / "ask-an-ai.txt"
        write_text(file, question)
        return question, file

    # ---------- the menu ----------

    def setup(self, file, old=None):
        self.say("\nA few questions. Press Enter to keep what is between [ ], or to skip a question that has nothing there."
                 + (" Type - to empty an answer." if old else ""))
        a = self.answers(earlier_answers(old))
        self.say("")
        return self.take(file, a, old)

    def take(self, file, a, old=None):
        """New answers -> new settings, saved and looked up. Employers are asked about only when they changed, or when that was not finished."""
        before = earlier_answers(old)
        cfg = make_settings(a, {**old, "_answers": before} if old else None)
        return self.finish(file, cfg, before, not old or bool(old.get("_unfinished")) or a["employers"] != before.get("employers"))

    def finish(self, file, cfg, before, look_up=True):
        """The part of the setup that asks other sites. The answers are saved first, so an interruption loses nothing."""
        a = cfg["_answers"]
        write_text(file, json.dumps({**cfg, "_unfinished": True}, indent=1, ensure_ascii=False))
        self.keep_about_true(before, a)
        if look_up:
            cfg = self.employers(employer_names(a["employers"]), cfg)
            a["employers"] = ", ".join(self.named)       # not the town that was typed, but the employers that were picked from it
        cfg = {k: v for k, v in self.local_ai(a, cfg).items() if k != "_unfinished"}
        write_text(file, json.dumps(cfg, indent=1, ensure_ascii=False))
        self.say(f"\nSaved in {file}\n\n" + self.what_it_looks_for(cfg))
        return cfg

    @staticmethod
    def what_it_looks_for(cfg):
        """The settings in plain words, so that a slip is seen before the search and not after it."""
        answers, s = cfg.get("_answers") or {}, Settings(cfg)
        coin, unwanted_words = cfg.get("currency"), unwanted(answers.get("skip_titles"))

        def in_words(search):
            """One place to search, and how far around it."""
            if search.get("remote"):
                return f"remote jobs in {search['location']}"
            if not search.get("distance"):
                return search["location"]
            in_km = KM.search(str(answers.get("miles")))
            return f"{search['location']}, up to {answers['miles'] if in_km else str(search['distance']) + ' miles'}"

        where = [in_words(search) for search in s.searches() if search.get("location")]
        pay = []
        if s.pay_floor:
            pay.append(f"{s.pay_floor:,.0f} {coin} a year")
        if s.hourly_floor:
            pay.append(f"{s.hourly_floor:,.2f} {coin} an hour")
        left_out = several(answers.get("skip_employers"))
        if unwanted_words:
            left_out.append(f"titles with {' or '.join(unwanted_words)}")
        left_out += [f"{kind} jobs" for kind in s._list("exclude_types")]
        if not s.contracts_allowed:
            left_out.append("temporary jobs")

        lines = [f"It looks for titles with: {', '.join(map(str, cfg.get('wanted_titles') or []))}",
                 f"Where: {', and '.join(where)}",
                 f"Pay: at least {' or '.join(pay)}. Jobs that don't say their pay are shown too" if pay else "Pay: any"]
        if left_out:
            lines.append(f"Left out: {', '.join(left_out)}")
        return "\n".join(lines)

    def fresh_start(self):
        """A new thing that the user asks for: a site that turned us away a while ago is asked again."""
        for memory in (self.client.given_up, self.client.rested, self.client.in_a_row):
            memory.clear()
        self.client.requests = self.client.refusals = 0

    def search(self, cfg, first=False):
        self.say(f"\nLooking. This takes {'3 to 8' if first else '3 to 12'} minutes, because LinkedIn turns fast readers away.\n")
        self.show(*self.look(cfg, first, jobscan.progress_printer()), cfg)

    def look(self, cfg, first, progress):
        """One search. -> (the list as text, its file)"""
        self.fresh_start()
        s = Settings({**cfg, "max_detail_fetches": 24} if first else cfg)
        connections = network.find_file(s, self.store.folder.parent)
        with self.store.lock(), self.client.at_most(s.max_minutes * 60):
            body, _, path = Scan(s, self.store, self.client, progress=progress, people=network.read(connections) if connections else {}).run()
        return body, path

    def widen(self, cfg):
        """After a short list: titles that came up a lot but aren't on the user's list. -> True when some were added."""
        often = self.store.status().get("near_titles") or []
        numbered = "   ".join(f"{n} {word} ({jobs} jobs)" for n, (word, jobs) in enumerate(often, 1))
        text = often and self.one("Few jobs? These came up a lot in the same searches, but are not on your list. Would some suit you too?",
                                  f"{numbered}\n  Like: 1 2, or Enter for none")
        every = re.fullmatch(r"\W*(?:yes|y|yeah|sure|ok|all|both)\b[^\d]*", text or "", re.I) and not any(word in text.lower() for word, _ in often)
        more = [word for n, (word, _) in enumerate(often, 1) if every or re.search(rf"\b(?:{n}|{re.escape(word)})\b", text or "", re.I)]
        if more:
            self.add_titles(cfg, more)
            self.say(f"  Added: {', '.join(more)}. Looking again, now for those too.")
        return bool(more)

    def add_titles(self, cfg, more):
        """More words that make a job title count."""
        cfg["wanted_titles"] = [*(cfg.get("wanted_titles") or []), *more]
        cfg["_answers"] = {**(cfg.get("_answers") or answers_from(cfg)), "title_words": ", ".join(cfg["wanted_titles"])}
        write_text(self.file, json.dumps(cfg, indent=1, ensure_ascii=False))

    def show(self, body, path, cfg=None):
        web = path.with_suffix(".html")
        opens = self.open_page and web.exists()
        also = "The list also opens in your browser, with links to click:" if opens else "This list is also in"
        self.say(f"{body}\n\n{also} {web if web.exists() else path}")
        if opens:
            self.open_page(web.as_uri())
        picks = self.numbers(batch_of(body))
        if not picks and "Link: " in body:
            self.say("  The record of this list's numbers is gone, so nothing can be noted about its jobs.")
        while picks and "Link: " in body:
            text = self.one("What do you think? It makes the next lists better.", "Like: 1 yes, 2 no too far, 3 applied. Enter to skip")
            if not text or text.lower().strip(" .!") in ("n", "no", "none", "nope"):
                break
            try:
                said = self.opinion(insights.parse_answers([text]), picks, cfg)
            except (ValueError, NotNoted) as e:
                self.say(f"  {e}")
                continue
            self.say("\n".join(f"  {x}" for x in said))
            break
        self.tick_off(batch_of(body))

    def numbers(self, batch):
        """The jobs of exactly this list, by their number: a scheduled scan may have made a newer one meanwhile. An old list counts too.
        Empty when the list had no jobs that fit, or when its record is gone."""
        return insights.numbered_picks(RunLog(self.store.log).lines(3650), run=batch)

    def opinion(self, answers, picks, cfg):
        """Write down what the user thinks of the picks, all of it or nothing. -> what was understood, as lines"""
        lines, said = insights.answer_lines(answers, picks)
        applied = [picks[n] for n, answer, _ in answers if answer == "applied" and n in picks]
        now, new = dt.datetime.now(dt.timezone.utc), {}
        with together(*([self.pipeline_file, self.file] if applied and cfg is not None else [])):
            if applied and cfg is not None:     # never offered again, also not by another site, and kept in the list of applications
                self.applications(applied)
                hidden = as_list(cfg.get("exclude_postings"))
                new["exclude_postings"] = [*hidden, *(line for line in map(applied_line, applied) if line not in hidden)]
                write_text(self.file, json.dumps({**cfg, **new}, indent=1, ensure_ascii=False))
            # Last, because it says "noted" about the others. The log is never put back: a daily search may have written in it meanwhile.
            RunLog(self.store.log).add(lines, now)
        if cfg is not None:
            cfg.update(new)
        return [x for x in said if "exclude_postings" not in x]

    def take_back(self, x, cfg):
        """An opinion was a slip, so it is as if nothing was said. A job is no longer hidden, and its row goes, unless the user wrote in it."""
        def is_it(raw):
            with contextlib.suppress(ValueError):       # a damaged line stays
                line = json.loads(raw)
                return isinstance(line, dict) and line.get("kind") == "answer" and line.get("id") == x["id"]

        def without(file, unwanted_line):
            lines = file.read_text(encoding="utf-8").splitlines(keepends=True) if file.exists() else []
            kept = [line for line in lines if not unwanted_line(line)]
            if kept != lines:
                write_text(file, "".join(kept))
        hidden = as_list(cfg.get("exclude_postings"))
        shown_again = [line for line in hidden if line != applied_line(x)]
        with self.store.lock(), together(self.pipeline_file, self.file):        # a daily search writes in the log too
            without(self.pipeline_file, lambda line: line.rstrip().endswith(applied_row(x)))
            if shown_again != hidden:
                write_text(self.file, json.dumps({**cfg, "exclude_postings": shown_again}, indent=1, ensure_ascii=False))
            logs = list(self.store.log.glob("*.jsonl"))
            with together(*logs):           # only now, or an opinion from another window would be put back too
                for file in logs:
                    without(file, is_it)
        if shown_again != hidden:
            cfg["exclude_postings"] = shown_again

    def tick_off(self, batch):
        """The user has seen this list, so its jobs don't come again."""
        if batch:
            try:
                with self.store.lock():
                    self.store.mark_sent(batch)
            except Busy:
                self.say("  Another search is running, or a program holds its files, so this list is not ticked off. Its jobs come once more.")

    @property
    def pipeline_file(self):
        """The list of applications. It is the user's own file, and an AI assistant keeps the same one."""
        return self.store.folder.parent / "PIPELINE.md"

    def applications(self, applied=()):
        """Add these to PIPELINE.md, unless they are in it. -> what is due and how it goes, as text."""
        file = self.pipeline_file
        empty = HERE.parent / "templates" / "profile" / "PIPELINE.md"
        text = before = (file if file.exists() else empty).read_text(encoding="utf-8")
        if applied and not table_lines(text):
            raise ValueError(f"Nothing was noted: there is no table in {file}. Give that file another name, and the program makes a new one.")
        for x in applied:
            if not is_noted(x, text):
                text = f"{text.rstrip()}\n| {dt.date.today()}{applied_row(x)}\n"
        if text != before:
            write_text(file, text)
        rows = pipeline.read(text)
        return pipeline.report(rows, dt.date.today()) if rows else "No applications yet. Tell me after a list, like \"3 applied\", and it lands here."

    def no_daily(self):
        """Take the schedule away again."""
        command = {"win32": ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "install-task.ps1"), "-Uninstall"],
                   "darwin": ["/bin/bash", str(HERE / "install-launchagent.sh"), "--uninstall"]}.get(sys.platform)
        if not command:
            return self.say(f"  {CRON_OFF}.")
        self.say("  It is off." if subprocess.run(command, check=False).returncode == 0 else "  That did not work. The lines above say why.")

    def other_copy(self, cfg):
        """A new version comes in a new folder, and then the daily search still starts the copy before it, or one that is in the Trash by now."""
        job = jobscan.daily_job()
        what = jobscan.other_copy(job)
        there = what and (job["folder"] / "jobscan.py").exists()
        both = f"{job['folder']} | {HERE}" if job else ""
        if not what or there and self.store.status().get("keep_copy") == both:
            return
        if there and newer.is_newer(job["folder"].parent):
            return self.say(f"This is an older copy of the kit. Your daily search starts the newer one in {job['folder'].parent}.")
        if agreed(self.one(f"Your daily search: {what}. Shall it start this one? (yes or no)", usual="yes", skip="no")):
            self.say("  Done." if self.switch_on(cfg, job["at"], job["mail"], job["data"]) else "  That did not work. The lines above say why.")
        elif there:
            self.store.update_status(keep_copy=both)                       # asked once is enough
            self.say("  It stays as it is. 5 in the menu changes it later.")

    def daily(self, cfg):
        """Every day by itself. Without email the list opens on the screen, and only when there is something new."""
        at = ""
        while not at:
            answer = self.one("At what time every day?", "Like 07:00 or 7:30 pm. Type stop to switch it off", "07:00", skip="skip")
            answer = answer.lower().strip(" .!")
            if answer == "skip":
                return self.say("  Nothing changed.")
            if answer in ("stop", "off", "no", "n", "never"):
                return self.no_daily()
            m = re.fullmatch(r"(\d{1,2})(?:[:.h](\d{2}))?\s*(am|pm)?", re.sub(r"([ap])\.\s?m\b", r"\1m", answer))
            hour = int(m.group(1)) if m else 99
            if m and m.group(3):
                hour = hour % 12 + 12 * (m.group(3) == "pm") if 1 <= hour <= 12 else 99
            if hour < 24 and int(m.group(2) or 0) < 60:
                at = f"{hour:02d}:{m.group(2) or '00'}"
            else:
                self.say("  That is not a time I understand.")
        mail = cfg.setdefault("email", {})
        by_mail = mail.get("mode", "smtp" if mail.get("smtp_host") else "none") != "none"         # settings from the first version name no mode
        if not by_mail:
            mail.update(mode="none", open_list=True, skip_empty=True)
            write_text(self.file, json.dumps(cfg, indent=1, ensure_ascii=False))
        if sys.platform not in ("win32", "darwin"):
            run = shlex.quote(str(HERE / "run.sh")).replace("%", "\\%")       # to cron a bare % is the end of the command
            self.say(f"  Type crontab -e and add this line:\n  {int(at[3:])} {int(at[:2])} * * * bash {run}")
            return
        what = "come by email" if by_mail else "open on your screen. To get them by email: docs/09-tool-setup.md"
        if mail.get("mode") == "codex":
            what = "do not come by email: codex no longer sends it. Set up the app password: tools/email_setup.py"
        if self.switch_on(cfg, at):
            self.say(f"  Done. Every day at {at}, while this computer is on, new jobs {what}")
        else:
            self.say("  That did not work. The lines above say why.")

    def switch_on(self, cfg, at, mail="", data=""):
        """Hand the daily search to Windows or to the Mac. Settings and job-hunt folder stay as they are. -> True when it was taken"""
        data = data if data and Path(data).exists() else ""
        if sys.platform == "win32":
            command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "install-task.ps1"), "-Time", at]
            command += ["-Mail", mail] if mail else []
            command += ["-DataDir", data] if data else []
        else:
            email = cfg.get("email") or {}
            by_smtp = (mail or email.get("mode") or "smtp") == "smtp" or bool(email.get("smtp_host"))        # its --turn-on may still come
            # Emails need the Python that has the password package
            python = [] if by_smtp and not importlib.util.find_spec("keyring") else [f"PYTHON={sys.executable}"]
            command = ["/usr/bin/env", *python, f"DATA_DIR={data or self.store.folder.parent}"]
            command += ["/bin/bash", str(HERE / "install-launchagent.sh"), at]
            command += [mail] if mail else []
        return subprocess.run(command, check=False).returncode == 0

    def is_right(self):
        return agreed(self.one("Is that right? (yes or no)", "Enter to start looking. After no, you go through your answers again", "yes"))

    def what_it_keeps(self, cfg):
        """Where everything is, who else gets some of it, what is switched on, and how to get rid of it."""
        s, data, mail = Settings(cfg), self.store.folder.parent, cfg.get("email") or {}
        job = jobscan.daily_job()
        if job:
            daily = f"every day at {job['at']}"
        elif sys.platform in ("win32", "darwin"):
            daily = "off"
        else:
            daily = "off, unless you added the line to your crontab"

        by_mail = mail.get("mode", "smtp" if mail.get("smtp_host") else "none") != "none"
        ai, local = str(s.local_ai.get("url") or ""), "off"
        if s.local_ai_on and (not ai or on_this_computer(ai)):
            local = "on, on this computer"
        elif s.local_ai_on:
            local = f"on, at {ai}. That is not this computer: it gets the jobs and what you wrote about yourself"

        lines = ["", f"Your answers and lists: {data}", "  They are on this computer. There is no account, and we never see them."]
        if paths.in_cloud_sync(data):
            lines.append("  That folder syncs to a cloud service like OneDrive, so they are there too.")
        lines += ["  An AI app that you use with them, like ChatGPT or Claude, sends what it reads to its company.",
                  f"Daily search: {daily}",
                  f"Daily email: to {mail.get('to')}, with the new jobs in it" if by_mail else "Daily email: off",
                  "Your mailbox: only LinkedIn's alert emails are read" if s.alerts_on else "Your mailbox: not read",
                  f"Local AI: {local}",
                  "LinkedIn: gets your search words and the place, like from any visitor. It never uses your account",
                  "", "To remove everything:"]
        lines += [f"  {n}. {step}" for n, step in enumerate(self.how_to_remove_it(s, mail, data, daily), 1)]
        self.say("\n".join(lines))

    @staticmethod
    def how_to_remove_it(s, mail, data, daily):
        """The steps, in the order that loses nothing."""
        steps = []
        if daily.startswith("off, unless"):
            steps.append(f"{CRON_OFF}, if you added it.")
        elif daily != "off":
            steps.append("Choose 5 here and type stop.")
        # A password can be saved before the email is on ("new"), for an address used before, or only to read job alerts.
        if any(mail.get(key) for key in ("smtp_host", "from", "new", "earlier")) or s.job_alerts.get("address"):
            line = paths.as_line(sys.executable, paths.kit_root() / "tools" / "email_setup.py", "--remove")
            where = " (in PowerShell)" if line.startswith("&") else ""
            steps.append(f"Take the email password out{where}: {line}")
        # The user's files first: an old copy keeps them inside the program's own folder.
        return [*steps, f"Look through {data}, move out what you want to keep, and delete the rest.",
                f"Delete this program: {paths.kit_root()}",
                f"Delete this small file, which only knows that folder: {paths.config_path()}"]

    def welcome_back(self, cfg):
        """What may have changed since the last time: the copy that the daily search starts, and the local AI."""
        self.other_copy(cfg)
        ai = cfg.get("local_ai")
        if isinstance(ai, dict) and ai.get("enabled"):      # it may be gone, or the yes may be from before its address was kept
            self.say("\nLooking for your local AI...")         # on Windows this can take seconds
            cfg = self.local_ai(cfg.get("_answers") or answers_from(cfg), cfg, changed=False)
            if cfg["local_ai"] != ai:
                write_text(self.file, json.dumps(cfg, indent=1, ensure_ascii=False))
        return cfg

    def menu(self, file):
        self.file = file
        cfg = in_one_shape(load_config(file)) if file.exists() else None
        if cfg is None or cfg.get("_unfinished"):
            if cfg:
                self.say("Your answers are still here. The last step was not finished, so that comes first.")
            cfg = self.finish(file, cfg, cfg["_answers"]) if cfg else self.setup(file)
            while not self.is_right():
                cfg = self.setup(file, cfg)
            self.search(cfg, first=True)
            if self.widen(cfg):
                self.search(cfg, first=True)
        cfg = self.welcome_back(cfg)
        while True:
            choice = self.one("What now?", "1 look for new jobs   2 show the last list   3 change my answers   4 how is my search doing?   "
                                           "5 look every day by itself   6 my applications   7 ask any AI about a job   8 stop   "
                                           "9 what it keeps, and how to remove it", usual="8")
            choice = re.sub(r"^\W*(\d)\W*$", r"\1", choice).lower().rstrip(" .!")       # "1." and "(1)" too
            self.fresh_start()
            if choice == "1":
                self.search(cfg)
                if self.widen(cfg):
                    self.search(cfg)
            elif choice == "2":
                lists = sorted(self.store.out.glob("2*.txt"), key=lambda f: f.stat().st_mtime, reverse=True)
                last = None             # (words, file) of the last one that had jobs, else of the newest
                for f in lists:         # older ones are not opened
                    with contextlib.suppress(OSError, UnicodeError):        # one that can't be read is skipped
                        words = f.read_text(encoding="utf-8")
                        if "Link: " in words:
                            last = words, f
                            break
                        last = last or (words, f)
                self.show(*last, cfg) if last else self.say("  There is no list yet.")
            elif choice == "3":
                cfg = self.setup(file, cfg)
            elif choice == "4":
                cfg = self.how_is_it_going(cfg)
            elif choice == "5":
                self.daily(cfg)
            elif choice == "6":
                self.say("\n" + self.applications() + f"\n\nChange them here when you hear back: {self.store.folder.parent / 'PIPELINE.md'}")
            elif choice == "7":
                self.ask_an_ai(cfg)
            elif choice == "9":
                self.what_it_keeps(cfg)
            elif choice in ("8", "", "stop", "quit", "q", "exit", "bye", "n", "no"):
                return 0
            else:
                self.say("  Type a number from 1 to 9.")


def usual_folder():
    """Where the user's own files go when they name no other folder."""
    return Path.home() / "Job Hunt"


def data_folder(talk_once=input, say=print):
    """The folder for the user's own files, asked once."""
    if paths.is_chosen() or (paths.data_dir() / "scanner-config.json").exists():
        return paths.data_dir()
    usual = usual_folder()
    say(f"Your answers and lists get their own folder. Press Enter for {usual}, or type another one.")
    while True:
        typed = talk_once("  > ").strip().strip('"')
        named = Path(usual if typed.lower().strip(" .!") in NOTHING else typed or usual).expanduser().resolve()
        folder = paths.own_folder(named)
        if folder.is_file():
            say(f"  {folder} is a file, not a folder. Another folder?")
            continue
        if not paths.inside(folder, paths.kit_root()):
            if folder != named:
                say(f"  {named} holds other things, so your files get their own folder: {folder}")
            if paths.in_cloud_sync(folder):
                say("  That folder syncs to a cloud service like OneDrive. It works, and your job files go there too.")
            return paths.set_data_dir(folder)
        say("  Not inside this kit, because a new download replaces it. Another folder?")


def in_window(text, width):
    """Long lines broken between words. The window itself would cut a word in two. A line with a path or a link stays whole:
    people copy it."""
    out = []
    for line in str(text).split("\n"):
        if len(line) <= width or re.search(r"[\\/]\S*[\\/]", line):
            out.append(line)
            continue
        indent = re.match(r" *", line)[0]
        out += textwrap.wrap(line, width, subsequent_indent=indent, break_long_words=False, break_on_hyphens=False)
    return "\n".join(out)


def main():
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    person = sys.stdin.isatty()         # not when a script types the answers
    window = person and sys.stdout.isatty()         # and not in the tool of an AI: Windows calls its empty input a terminal too
    say = (lambda line="": print(in_window(line, max(40, shutil.get_terminal_size().columns - 1)))) if window else print
    screen = sys.platform in ("win32", "darwin") or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if window and screen and "--cli" not in sys.argv[1:]:
        import web          # here, because web.py imports this file
        if web.run(say):
            return 0
    try:
        if not (paths.data_dir() / "scanner-config.json").exists():
            say(HELLO)          # before the first question, which is about a folder
        data = data_folder(say=say)
        store = Store(data / "scan")
        return Talk(store, PoliteClient(pace=1.0), say=say, open_page=webbrowser.open if person and screen else None,
                    copy=to_clipboard if person else lambda text: False).menu(data / "scanner-config.json")
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")
        return 0
    except (Busy, ValueError) as e:
        print(e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
