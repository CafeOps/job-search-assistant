"""The user's settings: scanner-config.json turned into ready-to-use rules, and a plain-words check of the file.

A bad value never stops a scan. The default is used and the problem is listed in Settings.problems."""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

from .jobs import norm_company, norm_title
from .occupations import field_words, kin_of, roles
from .pay import number
from .places import town_of

# Every setting the scanner knows. A key that isn't here is probably a typing mistake.
KNOWN = {
    "keywords", "linkedin", "job_alerts", "job_banks", "watchlist", "max_detail_fetches", "max_age_hours", "first_scan_days",
    "catch_up_days", "exclude_types", "max_minutes", "max_picks", "near_misses", "title_exclude_seniority", "title_exclude_words", "title_exceptions",
    "exclude_levels", "lane_title_words", "stack_terms", "core_terms", "min_stack_hits", "min_stack_hits_offtitle",
    "watch_for", "max_office_days", "years_experience", "location_words", "strict_places", "local_ai", "allow_remote", "remote_country",
    "currency", "pay_floor", "pay_ceiling", "require_pay", "pay_prefer_pattern", "pay_avoid_pattern", "contracts",
    "exclude_companies", "include_companies", "exclude_postings", "flag_companies", "agency_words", "email",
    "accept_language", "workday_cap", "outbox_max_days", "log_days", "connections_file", "check_updates"}
# The names a user sees. The names from version 1 (on the right) keep working.
PLAIN = {"wanted_titles": "lane_title_words", "skills": "stack_terms", "must_mention": "core_terms", "min_skills": "min_stack_hits",
         "min_skills_other_titles": "min_stack_hits_offtitle"}
_SHOWN = {old: new for new, old in PLAIN.items()}
# These don't change which jobs pass, so changing them doesn't make the scan re-read old postings.
_NOT_RULES = {"email", "linkedin", "job_alerts", "job_banks", "watchlist", "keywords", "max_detail_fetches", "max_minutes",
              "max_picks", "near_misses", "log_days", "catch_up_days", "first_scan_days", "max_age_hours", "outbox_max_days",
              "exclude_postings", "flag_companies", "agency_words", "connections_file", "local_ai", "check_updates"}
_EXAMPLE = re.compile(r"\bexample ?co\b|you@example\.com|current employer inc|example employer", re.I)
_COUNTRY = {"usa": "united states", "us": "united states", "u.s.": "united states", "uk": "united kingdom",
            "united states of america": "united states", "great britain": "united kingdom"}
_BLOCKED_BY_DEFAULT = ["director", "executive"]
AGENCIES = ["staffing", "recruitment", "recruiting", "recruiters", "employment agency", "robert half", "randstad", "adecco", "manpower",
            "kelly", "hays", "reed", "aerotek", "teksystems", "kforce", "quantum management"]
_TYPES_BY_DEFAULT = ["internship", "intern", "seasonal", "volunteer"]
_YES, _NO = {"true", "yes", "on", "1"}, {"false", "no", "off", "0", ""}


def standard(cfg: dict) -> dict:
    """The same settings under the names the code uses. A plain name wins from its old name."""
    return {**{k: v for k, v in cfg.items() if k not in PLAIN}, **{PLAIN[k]: v for k, v in cfg.items() if k in PLAIN}}


def shown(name: str) -> str:
    """The name of a setting as the user sees it."""
    return _SHOWN.get(name, name)


def words(terms) -> re.Pattern | None:
    """One pattern for a list of words or phrases that must not touch other letters. Works for c++, c# and .net.
    'sql' does not match NoSQL. 'excel' does not match excellent."""
    terms = sorted({str(t).strip() for t in (terms or []) if t and str(t).strip()}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(t) for t in terms) + r")(?!\w)", re.I) if terms else None


_SHORT = {"senior": "sr", "junior": "jr", "manager": "mgr", "supervisor": "supv", "assistant": "asst", "director": "dir", "vice president": "vp"}


def with_short_forms(terms) -> list:
    """Who doesn't want "senior" doesn't want "Sr. Analyst" either."""
    return [*terms, *(_SHORT[t] for t in (str(x).strip().lower() for x in terms) if t in _SHORT)]


# One worry, and the ways an ad writes it. "Nights" also has to see "night shift" and "overnight".
ALSO = {"night": ["nights", "night", "overnight", "overnights", "nightshift"],
        "weekend": ["weekends", "weekend", "saturday", "saturdays", "sunday", "sundays"],
        "evening": ["evenings", "evening"], "on-call": ["on call", "standby", "stand-by"], "on call": ["on-call", "standby", "stand-by"],
        "travel": ["travelling", "traveling"], "shift": ["shifts", "shift work", "rotating"],
        "driving": ["driver's license", "driver's licence", "driving licence"],
        "lifting": ["heavy lifting", "lift up to"], "heavy lifting": ["lifting", "lift up to"], "cold calling": ["cold calls", "cold-calling"]}


def _with_other_wording(term):
    """A word to watch for, together with the other ways an ad writes the same worry."""
    if not isinstance(term, str):
        return term
    return [term, *ALSO.get(re.sub(r"s$", "", term.strip().lower()), [])]


def _with_plurals(titles):
    """"Cleaner" also has to see "Cleaners wanted"."""
    out = []
    for t in titles:
        out += (str(t), f"{t}s") if len(str(t)) > 3 else (t,)
    return out


def _applications(line):
    """One line of exclude_postings -> [(employer, title, link or number)]. None: neither was given, so the title is hidden."""
    parts = [p.strip() for p in str(line).split("|")]
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return []
    # A title can hold a bar itself, so the link or number is looked for behind it.
    at = next((i for i in range(2, len(parts)) if re.search(r"://|^www\.|^[\w-]+(\.[\w-]+)+/", parts[i])), None)
    if at is None and len(parts) > 2 and re.fullmatch(r"(\S*\d\S*)?", parts[-1]):
        at = len(parts) - 1
    # Without either, the words behind the title may belong to it or be a note ("applied in May"), so each reading is hidden.
    ends = [at] if at else range(2, len(parts) + 1)
    return [(norm_company(parts[0]), norm_title(" | ".join(parts[1:end])), None if at is None else parts[at]) for end in ends]


def groups(terms):
    """Skill terms. A plain word is one skill. A list is one skill with several names: ["sql", "postgresql"].
    -> [(label, pattern)]."""
    out = []
    for t in terms or []:
        names = [t] if isinstance(t, str) else list(t) if isinstance(t, (list, tuple)) else []
        rx = words(names)
        if rx:
            out.append((str(names[0]).lower(), rx))
    return out


class Settings:
    def __init__(self, cfg: dict | None = None):
        self.raw = cfg = standard(cfg if isinstance(cfg, dict) else {})
        self.problems = []
        # In this order: the problems are listed as they are found.
        self._read_sources()
        self._read_titles(cfg)
        self._read_wishes()
        self._read_places(cfg)
        self._read_pay(cfg)
        self._read_employers(cfg)
        self._read_limits(cfg)

    def _read_sources(self):
        """Where the jobs come from."""
        self.keywords = self._list("keywords")
        self.linkedin = {**self._dict("linkedin")}
        for key in ("employers", "searches"):       # "Acme" instead of ["Acme"] is clear enough
            v = self.linkedin.get(key)
            if v is not None and not isinstance(v, list):
                self.linkedin[key] = [v] if isinstance(v, (str, dict)) and v else []
                if not isinstance(v, (str, dict)):
                    self._wrong(f"linkedin.{key}", v, "a list")
        self.job_alerts = self._dict("job_alerts")
        self.job_banks = self._list("job_banks")
        self.watchlist = [w for w in self._list("watchlist") if isinstance(w, dict)]
        self.email = self._dict("email")
        self.linkedin_on = self._flag("enabled", True, self.linkedin, "linkedin.enabled")
        self.alerts_on = self._flag("enabled", False, self.job_alerts, "job_alerts.enabled")
        self.skip_empty = self._flag("skip_empty", False, self.email, "email.skip_empty")
        self.pace = (self._number("pace_seconds", 0, self.linkedin, "linkedin.pace_seconds")
                     or self._number("sleep_seconds", 0, self.linkedin, "linkedin.sleep_seconds"))
        self.pages = self._number("pages", 1, self.linkedin, "linkedin.pages")
        self._searches = [{"location": str(x["location"]).strip(), "distance": self._number("distance", None, x, "linkedin.searches: distance"),
                           "remote": self._flag("remote", False, x, "linkedin.searches: remote")}
                          for x in self.linkedin.get("searches") or [] if isinstance(x, dict) and str(x.get("location") or "").strip()]

    def _read_titles(self, cfg):
        """Which titles count, which are left out, and the kinds of employment."""
        self.title_seniority = words(with_short_forms(self._list("title_exclude_seniority")))
        self.title_words = words(with_short_forms(self._list("title_exclude_words")))
        self.title_exceptions = words(self._list("title_exceptions"))
        self.lane = words(_with_plurals(self._list("lane_title_words")))
        self.kin = kin_of([*self.keywords, *self._list("lane_title_words")])
        self.typed, self.field = words(self.keywords), words(field_words([*self.keywords, *self._list("lane_title_words")]))
        self.roles = {role for t in self.keywords for role in roles(str(t))}
        self.named = {norm_company(str(x)) for x in (*(self.linkedin.get("employers") or []), *(w.get("company") for w in self.watchlist)) if x}
        # A word inside a title the user asked for is never held against it: "staff" in "staff nurse".
        self.own_titles = words([t for t in (*self.keywords, *self._list("lane_title_words"), *self._list("title_exceptions"))
                                 if any(rx and rx.search(str(t)) for rx in (self.title_seniority, self.title_words))])
        self.exclude_levels = {str(x).lower() for x in self._levels(cfg)}
        # Internships and seasonal work are left out, unless the user searches for them.
        wanted = " ".join(str(k) for k in self.keywords).lower()
        types = self._list("exclude_types") if "exclude_types" in cfg else [t for t in _TYPES_BY_DEFAULT if t[:6] not in wanted]
        if any(str(t).strip().lower() == "internship" for t in types):      # the title says "Network Analyst - Intern"
            types = [*types, "intern"]
        self.exclude_types = words(types)

    def _levels(self, cfg):
        """The job levels to leave out. Without a setting these are the top ones, unless the user looks for such work."""
        if "exclude_levels" in cfg:
            return self._list("exclude_levels")
        allows_them = "title_exclude_seniority" in cfg and not (self.title_seniority and self.title_seniority.search("director"))
        searched = " ".join(map(str, self.keywords))
        if allows_them or re.search(r"\b(?:director|vp|vice president|chief|head of|executive)\b", searched, re.I):
            return []
        return _BLOCKED_BY_DEFAULT

    def _read_wishes(self):
        """What a posting should say, and what to warn about."""
        self.stack, self.core = groups(self._list("stack_terms")), groups(self._list("core_terms"))
        self.min_hits = self._number("min_stack_hits", 3)
        self.min_hits_off_title = self._number("min_stack_hits_offtitle", 5)
        self.watch_for = groups([_with_other_wording(t) for t in self._list("watch_for")])
        self.max_office_days = self._number("max_office_days", None)
        self.years_experience = self._number("years_experience", None)

    def _read_places(self, cfg):
        """Where a job may be, and what else is switched on or off."""
        # Without location_words, the towns that are searched are the towns that count.
        self.places_listed = bool(self._list("location_words"))
        self.places = words(self._list("location_words") or [town_of(x["location"]) for x in self._searches if not x["remote"]])
        self.strict_places = self._flag("strict_places", False)
        self.check_updates = self._flag("check_updates", True)
        self.local_ai = self._dict("local_ai")
        self.local_ai_on = self._flag("enabled", False, self.local_ai, "local_ai.enabled")
        self.allow_remote = self._flag("allow_remote", True)
        country = str(cfg.get("remote_country") or "").strip().lower()
        self.remote_country = _COUNTRY.get(country, country)

    def _read_pay(self, cfg):
        """Pay, and the terms of a contract."""
        self.currency = str(cfg.get("currency") or "USD").upper()
        self.pay_floor, self.pay_ceiling = self._number("pay_floor", 0), self._number("pay_ceiling", 0)
        self.require_pay = self._flag("require_pay", False)
        self.pay_prefer, self.pay_avoid = self._pattern("pay_prefer_pattern"), self._pattern("pay_avoid_pattern")

        c = self._dict("contracts")
        self.contracts_allowed = self._flag("allowed", True, c, "contracts.allowed")
        self.contract_to_perm_only = self._flag("contract_to_perm_only", False, c, "contracts.contract_to_perm_only")
        self.min_months = self._number("min_months", 0, c, "contracts.min_months")
        self.hourly_floor = self._number("hourly_floor", 0, c, "contracts.hourly_floor")

    def _read_employers(self, cfg):
        """Employers to skip or to flag, and the jobs applied for."""
        self.exclude_companies = words(self._list("exclude_companies"))
        self.include_companies = words(self._list("include_companies"))
        self.flag_companies = words(self._list("flag_companies"))
        self.agencies = words(self._list("agency_words") if "agency_words" in cfg else AGENCIES)
        self.applied = [entry for line in self._list("exclude_postings") for entry in _applications(line)]

    def _read_limits(self, cfg):
        """How far back, how long and how much."""
        self.max_age_hours = max(1, self._number("max_age_hours", 48))
        self.catch_up_days = self._number("catch_up_days", 7)
        self.first_scan_days = self._number("first_scan_days", 30)
        self.max_minutes = max(1, self._number("max_minutes", 30))
        self.max_reads = max(0, int(self._number("max_detail_fetches", 60)))
        self.max_picks = max(1, int(self._number("max_picks", 10)))
        self.near_misses = max(0, int(self._number("near_misses", 3)))
        self.outbox_days = self._number("outbox_max_days", 7)
        self.log_days = max(7, int(self._number("log_days", 180)))
        self.language = str(cfg.get("accept_language") or "en-US,en;q=0.9")

    # ---------- reading values ----------

    def _wrong(self, name, value, wanted):
        self.problems.append(f"Setting '{shown(name)}' should be {wanted}, but it is {json.dumps(value)[:60]}. It was ignored.")

    def _list(self, name):
        v = self.raw.get(name)
        if v is None:
            return []
        if isinstance(v, str):      # "sql" instead of ["sql"] is clear enough
            return [v] if v.strip() else []
        if isinstance(v, list):
            return v
        self._wrong(name, v, "a list")
        return []

    def _dict(self, name):
        v = self.raw.get(name)
        if v is None or isinstance(v, dict):
            return v or {}
        self._wrong(name, v, "a block in { }")
        return {}

    def _number(self, name, default, source=None, label=None):
        v = (self.raw if source is None else source).get(name)
        if v is None or v == "":
            return default
        if isinstance(v, str):
            m = re.fullmatch(r"\s*[$\u00a3\u20ac]?\s*(\d[\d.,' ]*?)\s*(k?)\s*", v, re.I)        # "90,000", "$90k" and "17,5", but not "1e2"
            v = number(m.group(1)) * (1000 if m.group(2) else 1) if m else v
        try:
            if isinstance(v, bool):
                raise ValueError
            return float(v) if float(v) != int(float(v)) else int(float(v))
        except (TypeError, ValueError):
            self._wrong(label or name, v, "a number")
            return default

    def _flag(self, name, default, source=None, label=None):
        """On or off. The text "false" is off, although Python would call it true."""
        v = (self.raw if source is None else source).get(name)
        if v is None or isinstance(v, bool):
            return default if v is None else v
        if str(v).strip().lower() in _YES | _NO:
            return str(v).strip().lower() in _YES
        self._wrong(label or name, v, "true or false")
        return default

    def _pattern(self, name):
        v = self.raw.get(name)
        if not v:
            return None
        try:
            return re.compile(str(v), re.I)
        except re.error:
            self._wrong(name, v, "a valid search pattern")
            return None

    # ---------- questions about the settings as a whole ----------

    def searches(self):
        """-> the places to search in, as the user listed them under linkedin.searches."""
        return self._searches

    def linkedin_searches(self):
        """-> the searches to run on LinkedIn, or [] when it is off or not set up."""
        return self._searches if self.linkedin_on else []

    def has_sources(self):
        aimed = self.keywords or self.linkedin.get("employers")
        return bool((aimed and self.linkedin_searches()) or self.watchlist or self.alerts_on or self.job_banks)

    def fingerprint(self):
        """Changes when a rule that decides on jobs changes."""
        rules = {k: v for k, v in self.raw.items() if k not in _NOT_RULES and not k.startswith("_")}
        return hashlib.sha1(json.dumps(rules, sort_keys=True).encode()).hexdigest()[:10]


def load_config(path) -> dict:
    """-> the config dict. Raises ValueError with a message for the user."""
    path = Path(path)
    if not path.exists():
        raise ValueError(f"No config at {path}. Copy scanner/config.example.json to <data folder>/scanner-config.json "
                         "and fill it in (the intake interview does this for you).")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"The config file {path} is not valid JSON: {e}") from None
    if not isinstance(cfg, dict):
        raise ValueError(f"The config file {path} should hold one block in {{ }}.")
    return cfg


def unknown_settings(cfg: dict) -> list[str]:
    """-> a line for each setting the scanner doesn't know. Usually a typing mistake."""
    out = []
    names = {*KNOWN, *PLAIN}
    for key in cfg:
        if PLAIN.get(key) in cfg:
            out.append(f"'{key}' and '{PLAIN[key]}' are the same setting. '{key}' is used, so remove the other.")
        if key not in names and not key.startswith("_"):
            close = difflib.get_close_matches(key.lower().replace("-", "_"), sorted(names, key=lambda n: n in _SHOWN), 1, 0.75)
            out.append(f"'{key}' is not a setting the scanner knows." + (f" Did you mean '{close[0]}'?" if close else ""))
    return out


def check(cfg: dict, boards: dict, services=(), example: dict | None = None) -> list[str]:
    """Everything worth fixing in a config, in plain words. boards: {ats name: fields its watchlist entry needs}.
    services: the names that "job_banks" can hold. example: config.example.json, to notice values that were never replaced.
    -> list of lines, empty when all is well."""
    s = Settings(cfg)
    out = [*s.problems, *unknown_settings(cfg)]
    if not s.has_sources():
        out.append("There is nothing to search: fill in 'keywords' with 'linkedin.searches', add employers to "
                   "'watchlist', or turn on 'job_alerts'.")
    elif s.keywords and not s.linkedin_searches() and s.linkedin_on:
        out.append("'keywords' are set, but 'linkedin.searches' has no place to search in.")
    if not s.places and not s.allow_remote:
        out.append("No job can pass: 'location_words' is empty and 'allow_remote' is off.")
    if s.stack and s.min_hits > len(s.stack):
        out.append(f"No job can pass: 'min_skills' is {s.min_hits} but there are only {len(s.stack)} in 'skills'.")
    if s.pay_ceiling and s.pay_floor and s.pay_ceiling < s.pay_floor:
        out.append("'pay_ceiling' is lower than 'pay_floor', so no job with posted pay can pass.")
    if s.contracts_allowed and s.pay_floor and not s.hourly_floor:
        out.append("Contracts are allowed but 'contracts.hourly_floor' is not set: hourly pay is compared with "
                   "'pay_floor' as if it were a full year.")
    for line in s._list("exclude_postings"):
        if str(line).count("|") < 1:
            out.append(f"'exclude_postings' line without a | is ignored: {line!r}. Write 'Employer | Job title'.")
    unknown = [str(b) for b in s.job_banks if services and str(b).lower() not in services]
    if unknown:
        out.append(f"'job_banks' has {', '.join(unknown)}. Known: {', '.join(sorted(services))}.")
    if s.email.get("mode") == "codex":
        out.append("'email.mode' is codex, which no longer sends the email. Set up the app password: tools/email_setup.py")
    for w in s.watchlist:
        name, ats = w.get("company") or w.get("slug") or "?", str(w.get("ats", "")).lower()
        if ats not in boards:
            out.append(f"Watchlist: '{name}' has ats '{ats}'. Known: {', '.join(sorted(boards))}.")
        else:
            missing = [f for f in boards[ats] if not w.get(f)]
            if missing:
                out.append(f"Watchlist: '{name}' is missing {', '.join(missing)}.")
    if example:
        same = [shown(k) for k in ("lane_title_words", "stack_terms", "core_terms", "location_words", "title_exclude_words")
                if s.raw.get(k) and s.raw.get(k) == standard(example).get(k) and s.raw.get("keywords") != example.get("keywords")]
        if same:
            out.append("Still the example's own values, so probably not yours: " + ", ".join(same) + ".")
    left = sorted(k for k, v in cfg.items() if not k.startswith("_") and _EXAMPLE.search(json.dumps(v)))
    if left:
        out.append("Example values are still in: " + ", ".join(left) + ".")
    return out
