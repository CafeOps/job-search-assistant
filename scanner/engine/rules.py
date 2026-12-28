"""The user's filters. Every function takes a job and the settings, and returns a reason to reject it or None."""
from __future__ import annotations

import datetime as dt
import re
from typing import TYPE_CHECKING

from . import contracts, signals
from .jobs import job_key, norm_company, norm_title, old_key, same_place, text_mark, title_key
from .occupations import roles
from .pay import PER_YEAR, day_hours, find_pay, pay_label, rate_label, week_hours
from .places import eligible, place_unknown, same_region

if TYPE_CHECKING:
    from .settings import Settings

KEY_DAYS = 60            # a job sent once isn't sent again under a new id for this many days
_INSIDERS = r"(?:current|internal|existing) (?:[\w&'.-]+ ){0,3}?(?:employees?|staff|applicants?|candidates?|colleagues?|associates?|team members?)"
INTERNAL = re.compile(rf"internal (?:applicants?|candidates?|staff|employees)(?: \w+)? only|only (?:open|available) to {_INSIDERS}|"
                      rf"open to {_INSIDERS} only", re.I)


# ---------- before the posting is opened ----------

def same_opening(j: dict, notes: dict, today: dt.date) -> str | tuple[str, str] | None:
    """Is there an earlier job with this employer, title and city? notes: key -> 'day|source|text mark'.
    -> 'same', None, or (day, mark) when only the text can tell a repost from another opening with the same title: a hospital
    can have ten "Staff Nurse" jobs at once.
    An employer's own job board gives each opening its own id, so two ids on one board are two jobs."""
    cutoff = (today - dt.timedelta(days=KEY_DAYS)).isoformat()
    start = title_key(j) + "|"
    # The employer's site writes "Hybrid - Leeds" where LinkedIn writes "Leeds, England": from another site, a similar place will do.
    # Only for two weeks: later it is more likely to be a new opening.
    lately = (today - dt.timedelta(days=14)).isoformat()
    alike = [k for k, v in notes.items() if k.startswith(start) and str(v) >= lately and f"|{j['source']}" not in str(v)
             and same_place(j, {"location": k[len(start):]})]
    for key in (job_key(j), old_key(j), *alike):
        day, source, mark = (str(notes.get(key, "")) + "||").split("|")[:3]
        if day < cutoff or source == j["source"] != "linkedin":
            continue
        return "same" if not mark or mark == text_mark(j.get("desc")) else (day, mark)
    return None


def _bare(link):
    """A link without the parts that differ for one and the same page."""
    return re.sub(r"^(https?://)?(www\.)?", "", str(link or ""), flags=re.I).rstrip("/")


def already_applied(j: dict, s: Settings) -> bool:
    """exclude_postings: 'Employer | Job title' hides that title at that employer.
    'Employer | Job title | link or number' is one application and hides only that opening. The number is the site's own."""
    title, company, number = norm_title(j["title"]), norm_company(j["company"]), j["id"].split(":")[-1]
    for co, t, ref in s.applied:
        if ref is None:
            if (co, t) == (company, title):
                return True
        elif ref:
            same_link = _bare(ref) == _bare(j.get("link"))
            same_number = ref.lstrip("#") == number and (co == company or len(number) >= 8)
            if same_link or same_number:
                return True
    return False


def listing_reasons(j: dict, s: Settings) -> list[str]:
    """Every reason that the title and employer alone give against a job."""
    keep = s.title_exceptions and s.title_exceptions.search(j["title"])
    title = s.own_titles.sub(" ", j["title"]) if s.own_titles else j["title"]
    checks = (
        ("excluded employer", s.exclude_companies and s.exclude_companies.search(j["company"])),
        # include_companies limits LinkedIn only. The user picked the watchlist employers one by one.
        ("employer not on include list", s.include_companies and j["source"] == "linkedin" and not s.include_companies.search(j["company"])),
        ("already applied", already_applied(j, s)),
        ("internal applicants only", INTERNAL.search(j["title"])),
        ("title too senior", s.title_seniority and s.title_seniority.search(title) and not keep),
        ("title you don't want", s.title_words and s.title_words.search(title) and not keep))
    return [why for why, true in checks if true]


def settle(j, reasons):
    """The first reason is the one shown. The others are kept, so the log can tell which setting hid a job alone."""
    if len(reasons) > 1:
        j["also"] = reasons[1:]
    return reasons[0] if reasons else None


def by_listing(j: dict, s: Settings) -> str | None:
    """What the title and employer alone can settle."""
    return settle(j, listing_reasons(j, s))


def early(j: dict, s: Settings, seen: dict, queued: dict, today: dt.date) -> str | None:
    for notes, why in ((queued, "already queued"), (seen, "already sent")):      # sent comes last, so its day is the one kept
        if j["id"] in notes["ids"]:
            return why
        like = same_opening(j, notes["keys"], today)
        if like == "same":
            return why
        if like:        # settled once its text is known. A waiting job hides its repost, but no day: the user got nothing yet
            j["like_sent"] = like if notes is seen else ("", like[1])
    return by_listing(j, s)


def too_old(j: dict, s: Settings) -> bool:
    """look_back is how far back the source that found it was searched."""
    return j["age_hours"] > max(s.max_age_hours, j.get("look_back") or 0)


def late(j: dict, s: Settings) -> str | None:
    """Age and place, once the date is known."""
    if too_old(j, s):
        return "too old"
    if place_unknown(j) or eligible(j, s)[0]:
        return None
    wanted = not s.lane or s.lane.search(j["title"]) or related(j, s)
    if j.get("chosen") and wanted and same_region(j, s):      # an employer they named, a town they didn't
        return _near(j, "location", 1, f"it is in {j['location']}. Near enough? Then say a larger distance, or add the town to location_words")
    return "location"


def rejudge(j: dict, s: Settings) -> str | None:
    """A posting that was read before, against other settings. Fills in j like judge() does. -> reason or None."""
    for old in ("near_miss", "gap", "also", "concerns", "uncertain", "pay", "stack_hits"):
        j.pop(old, None)
    j["flags"] = []
    return by_listing(j, s) or (None if eligible(j, s)[0] else "location") or judge(j, s)


def recheck_queued(j: dict, s: Settings, desc: str = "") -> str | None:
    """A job still waiting to be emailed, against today's settings. desc is its saved text, when there is one."""
    if desc:
        lasting = ("Listed before", "You applied", "Another site", "posting date", "from your LinkedIn")
        kept = [f for f in j.get("flags") or [] if f.startswith(lasting)]
        fresh = {**j, "desc": desc}
        why = rejudge(fresh, s)
        if why is None:
            j.update({k: v for k, v in fresh.items() if k != "desc"}, flags=kept + fresh["flags"])
        return why
    why = by_listing(j, s)
    if why or not eligible(j, s)[0]:
        return why or "location"
    high = j.get("pay_annual_high")
    if high and j.get("pay_comparable", True) and not j.get("pay_open_top"):
        return _under_floor(high, j.get("pay_hourly_basis"), s)
    return None


# ---------- after the posting is opened ----------

def _under_floor(annual_high, hourly_basis, s):
    if hourly_basis and s.hourly_floor:
        return "under hourly floor" if annual_high / PER_YEAR["hour"] < s.hourly_floor else None
    return "under pay floor" if s.pay_floor and annual_high < s.pay_floor else None


_HIRING = (r"(?:looking for|seeking|hiring|recruiting|searching for|in need of|join (?:us|our team|the team) as|"
           r"opportunity for|vacancy for|role of)\s+")


def named_in_text(j: dict, s: Settings) -> bool:
    """A posting often names the job in its text and not in its title: "Screening Practitioner. We are looking for a registered nurse"."""
    if not s.lane:
        return False
    text = j.get("desc", "")
    m = (re.search(_HIRING + r"((?:[\w&'/-]+[ ,]+){0,8}[\w&'/-]+)", text, re.I)
         or re.search(r"((?:[\w&'/-]+ ){1,4})(?:wanted|needed|required|sought)\b", text, re.I))      # "Care assistant wanted"
    said = m.group(1) if m else ""
    if not s.lane.search(said):
        return False
    rest = s.own_titles.sub(" ", said) if s.own_titles else said
    return not any(rx and rx.search(rest) for rx in (s.title_seniority, s.title_words))


def closeness(title: str, s: Settings) -> int:
    """0: what the user typed. 1: another title from their list. 2: the same field. 3: something else."""
    if s.typed and s.typed.search(title):
        return 0
    if not s.lane or s.lane.search(title):
        return 1
    return 2 if s.field and s.field.search(title) else 3


def related(j: dict, s: Settings) -> bool:
    """Much the same kind of work, at an employer that the user named."""
    return bool(j.get("chosen") and s.kin & roles(j["title"]))


def _skills(j, s):
    body = f"{j['title']}\n{j.get('desc', '')}"
    j["stack_hits"] = hits = [label for label, rx in s.stack if rx.search(body)]
    if s.lane and not s.lane.search(j["title"]) and not named_in_text(j, s):
        need = min(s.min_hits_off_title, 1 if s.stack else 0) if related(j, s) else s.min_hits_off_title
        if len(hits) < need:
            return _near(j, "title not on your list", need - len(hits),
                         f"the title is outside your list, and then it needs {need} of your skills (has {len(hits)})")
        if related(j, s):
            j["flags"].append("Another title than yours, but much the same kind of work at an employer you named.")
    if s.core and not any(rx.search(body) for _, rx in s.core):
        return _near(j, "a must-have word is missing", 1 if hits and len(hits) >= s.min_hits else 9,
                     f"it never mentions {' or '.join(label for label, _ in s.core[:3])}, which you said it must")
    if s.stack and len(hits) < s.min_hits:
        return _near(j, "too few of your skills", s.min_hits - len(hits), f"it names {len(hits)} of your skills, you ask for {s.min_hits}")
    return None


_KIND = r"(?:full|part)[\s-]?time|temporary|casual|seasonal|internship|volunteer|permanent"
_TYPE_SAID = re.compile(rf"\b(?:job|employment|position|contract) type\W{{1,3}}((?:{_KIND})[^\n.;]{{0,30}})|"
                        rf"\bthis is an? (?:[\w-]+,? ){{0,2}}?({_KIND}) (?:job|role|position|opportunity)|"
                        rf"(?:^|[\n.;:!*\u2022]\s*)({_KIND}) only\b", re.I)


_HOURS_SAID = re.compile(r"\bworking pattern\W{0,4}((?:full|part)[\s-]?time\b[^\n]{0,60})", re.I)


def type_said(j: dict) -> str:
    """The employment type. Not every site has a field for it, and then the text often says it: "This is a part-time position".
    Small employers tick "Internship" on LinkedIn for ordinary jobs, so that only counts when the ad speaks of one."""
    if re.fullmatch(r"\s*internship\s*", str(j.get("type") or ""), re.I) and not re.search(
            r"\bintern|\bplacement|\bco-?op\b|\bstudent|\btrainee|\bgraduate", f"{j['title']} {j.get('desc') or ''}", re.I):
        return ""
    m = None if j.get("type") else _TYPE_SAID.search(j.get("desc") or "")
    kind = j.get("type") or (next(filter(None, m.groups())) if m else "")
    hours = None
    if not re.search(r"\b(?:full|part)[\s_-]?time", kind, re.I):        # the NHS: "Permanent", and the hours further down
        hours = _HOURS_SAID.search(j.get("desc") or "")
    return ", ".join(x for x in (kind, hours and hours.group(1).strip()) if x)


def _unwanted(kind, s):
    """Does the employment type, or the title, name a type the user doesn't want? LinkedIn calls a "Support Volunteer" full-time, so the
    title counts too. "Full-time or part-time" is a choice, so that is fine."""
    kind = re.sub(r"\b(full|part)[\s_-]?time\b", r"\1-time", str(kind or ""), flags=re.I)
    if not s.exclude_types.search(kind):
        return False
    return not ("full-time" in kind.lower() and "part-time" in kind.lower())


def _near(j, why, gap, note):
    """Remember how close a rejected job came. The digest shows the closest ones, so a filter that is too tight
    can be seen."""
    if gap <= 2:
        j["near_miss"], j["gap"] = note, gap
    return why


def _contract(j, s):
    if not contracts.is_contract(j):
        return None
    if not s.contracts_allowed:
        return "contract"
    kind, flags, j["temporary"] = str(j.get("type") or ""), j["flags"], True
    to_perm = contracts.can_turn_permanent(j)
    if s.contract_to_perm_only and not to_perm:
        return "contract (not to perm)"
    if not contracts.CONTRACT_TYPE.search(kind):
        flags.append("temporary, contract or cover: the posting's text says so")
    if to_perm:
        flags.append("contract to perm")
    if s.min_months:
        months = contracts.contract_months(f"{j['title']}. {kind}. {j.get('desc', '')}")
        if months is None:
            flags.extend([] if to_perm else ["contract length unknown"])
        elif months < s.min_months:
            if not to_perm:
                return "short contract"
            flags.append(f"the first term is {months:g} months, under your {s.min_months:g}")
    return None


def _paid_week(j, p, week, short):
    """-> (the hours of a week that the pay is for, if known; True when nobody can tell how long a paid day is)."""
    # A short week says nothing about the length of a day, or the hours behind a full-time figure.
    if short and p["period"] == "day":
        hours = day_hours(j)
        return (5 * hours if hours else None), not hours
    if short and p.get("full_time") == "fte":
        return 37.5, False
    return week, False


def _hourly_rate(p, usual):
    """What an hour of this pays, or 0 when it can't be worked out. 14,026 a year for 20 hours a week is 13.49 an hour."""
    if p["period"] == "hour":
        return p["high"]
    return p["annual_high"] / 52 / usual if usual else 0


def _compared_range(p, hourly, usual):
    """The two ends of the pay as figures for a year, the way they are held against the floor."""
    if not hourly:
        return p["annual_low"], p["annual_high"]
    if p["period"] == "hour":
        return p["low"] * PER_YEAR["hour"], p["high"] * PER_YEAR["hour"]
    # what an hour of a yearly salary pays depends on the hours, and 37.5 is common when nothing is said
    low, high = (x * 40 / (usual or 37.5) for x in (p["annual_low"], p["annual_high"]))
    return low, high


def _against_floor(j, s, low, high, hourly, open_top, label):
    """The pay against the user's floor and ceiling. -> reason or None."""
    floor = s.hourly_floor * PER_YEAR["hour"] if hourly else s.pay_floor
    if not open_top:
        why = _under_floor(high, hourly, s)
        if why:
            shortfall = 1 - high / floor
            gap = 1 if shortfall <= 0.1 else 2 if shortfall <= 0.2 else 9
            return _near(j, why, gap, f"the pay is under your floor: {label}")
    if floor and low < floor:
        j["flags"].append("Only a starting figure is posted, and it is under your floor." if open_top else
                          "Pay range crosses your floor: the bottom is under it, the top is not.")
    if s.pay_ceiling and low > s.pay_ceiling:
        return "pay says too senior"
    return None


def _pay(j, s):
    p = find_pay(j, s.currency, s.pay_prefer, s.pay_avoid)
    if not p:
        return "no pay posted" if s.require_pay else None
    # Contracts are held to the hourly floor, and so is every job when that is the only floor. Then the rate counts and not the year,
    # so part-time hours don't make it look low. With both floors, a permanent job has to meet one of them.
    week = week_hours(j)
    kind = f"{type_said(j)} {j['title']}"
    part_time = bool(re.search(r"part[\s-]?time", kind, re.I) and not re.search(r"full[\s-]?time", kind, re.I))
    short = part_time or bool(week and week < 35)
    usual, unsure = _paid_week(j, p, week, short)
    rate = _hourly_rate(p, usual)
    hourly = bool(s.hourly_floor and (contracts.is_contract(j) or not s.pay_floor or rate >= s.hourly_floor))
    low, high = _compared_range(p, hourly, usual)
    by_rate = (p["period"] == "day" and short) or (p["period"] == "hour" and part_time and not week)
    label = rate_label(p, s.currency) if by_rate else pay_label(p, s.currency)
    if hourly and s.pay_floor and week and p["comparable"] and p["annual_high"] < s.pay_floor and not contracts.is_contract(j):
        j["flags"].append(f"At {week:g} hours a week a year of this pays less than you asked for.")
    if short and p.get("full_time"):
        j["flags"].append("The pay may be the full-time figure (FTE or pro rata): part-time hours pay less than that.")
    j.update(pay=label, pay_annual_high=high, pay_comparable=p["comparable"], pay_hourly_basis=hourly, pay_open_top=p["open_top"])
    if not p["comparable"]:
        j["flags"].append(f"Pay is in {p['currency']}: not compared with your floor.")
        return None
    if unsure and s.hourly_floor and (hourly or high < s.pay_floor):      # the hour can't be worked out, and unknown is not no
        j["pay_comparable"] = False
        j["flags"].append("How long a paid day is isn't clear from the ad, so check what it pays an hour.")
        return None
    return _against_floor(j, s, low, high, hourly, p["open_top"], label)


def _sent_before(j):
    """Was a job with this title here sent already? The same text means the same job. A different one gets a note."""
    if not j.get("like_sent") or not j.get("desc"):
        return False
    day, mark = j["like_sent"]
    if text_mark(j["desc"]) == mark:
        return True
    if day:
        j["flags"].append(f"You got a job with this title here on {day}. The text is different, so it may be another opening.")
    return False


def _wrong_place(j, s):
    """Why a job outside every place is left out. Some remote jobs never say so, so the good titles can be looked at."""
    if not j.get("maybe_remote"):
        return "location"
    wanted = not s.lane or s.lane.search(j["title"])
    return _near(j, "not remote", 2 if wanted else 9, "your remote search found it, but the posting never says it is remote")


def _unwanted_type(j, s):
    """Is it a kind of employment that the user doesn't want, by the posting's type or by its title?"""
    title = s.own_titles.sub(" ", j["title"]) if s.own_titles else j["title"]
    return _unwanted(type_said(j), s) or _unwanted(title, s)


def judge(j: dict, s: Settings) -> str | None:
    """The final word on one job. -> reject reason or None. Sets flags, stack_hits, pay and near_miss.
    A job whose posting could not be read keeps j['uncertain'] and is never rejected for what is missing."""
    j["flags"] = list(j.get("flags") or [])
    if j.get("closed"):
        return "closed"
    if _sent_before(j):
        return "already sent"
    ok, note = eligible(j, s)
    if not ok and not (j.get("uncertain") and place_unknown(j)):
        return _wrong_place(j, s)
    if note:
        j["flags"].append(note)
    if str(j.get("seniority") or "").lower() in s.exclude_levels:
        return "level too senior"
    if j.get("uncertain"):
        return None
    if not j.get("desc", "").strip() and (s.stack or s.core):
        j["uncertain"] = "the posting text was empty"
        return None
    if INTERNAL.search(j.get("desc", "")):
        return "internal applicants only"
    if s.exclude_types and _unwanted_type(j, s):
        return "job type you don't want"
    why = settle(j, [r for r in (_skills(j, s), _contract(j, s), _pay(j, s)) if r])
    if j.get("also"):               # more than one setting is in the way, so it did not "just miss"
        j.pop("near_miss", None)
    if j.get("near_miss"):          # it is shown with its link, so the warnings come along
        j["near_miss"] = ". ".join([j["near_miss"], *signals.warnings(j)])
    if why is None:
        j["concerns"], j["asks"] = signals.concerns(j, s), signals.asks_for(j.get("desc"))
        if not signals.in_english(j.get("desc")):
            j["flags"].append("This ad isn't in English, so its pay, hours or something you wanted a warning about can be missed. "
                              "Read it yourself.")
    return why
