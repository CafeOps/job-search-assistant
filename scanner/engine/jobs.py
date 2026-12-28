"""The job record: building it, its dates, and telling whether two postings are the same job.

A job is a plain dict, because it is saved as JSON between runs. make_job() is the only place that creates one."""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import re

from linkedin_jobs import paragraphs

from .places import countries_in, state_in

UTC = dt.timezone.utc


def whole(x):
    """Without half characters, which JSON allows and no file can hold: one ad with such a title would end the whole search. Letters that
    turn the reading direction go too."""
    if isinstance(x, str):
        return re.sub(r"[\u202a-\u202e\u2066-\u2069]", "", re.sub(r"[\ud800-\udfff]", "\ufffd", x))
    if isinstance(x, dict):
        return {whole(key): whole(value) for key, value in x.items()}
    return [whole(value) for value in x] if isinstance(x, (list, tuple)) else x


def text(s):
    """Anything (HTML included) to one line of plain text."""
    s = "" if s is None else str(s)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _name(place):
    """Some sites send {"name": "Boston"} where others send "Boston"."""
    if isinstance(place, dict):
        return _name(place.get("name") or place.get("location") or "")
    return place if isinstance(place, str) else ""


def make_job(source, board, job_id, title, company, location, published="", link="", desc="", updated="", **extra):
    """desc keeps its line breaks: "No relocation" in one bullet says nothing about "25% travel" in the next."""
    full = f"{source}:{board}:{job_id}" if board else f"{source}:{job_id}"
    if extra.get("extra_loc"):
        extra["extra_loc"] = [text(_name(x)) for x in extra["extra_loc"] if _name(x)]
    # Each of these is one line in the digest. A headline is not: it can stand in for the text of the ad.
    extra = {k: " ".join(v.splitlines()).strip() if isinstance(v, str) and k != "headline" else v for k, v in extra.items()}
    return whole({
        "source": source, "id": full, "title": text(title), "company": text(company), "location": text(location),
        "published_at": str(published or ""), "updated_at": str(updated or ""),
        "link": "".join(str(link or "").splitlines()).strip(), "desc": paragraphs(desc), "flags": [], **extra})


def absorb(j, twin):
    """The same job turned up twice in one scan: keep what each search knew about it. The order must not matter."""
    names = [x for x in str(j.get("found_by") or "").split(" + ") if x]
    j["found_by"] = " + ".join(names + [x for x in str(twin.get("found_by") or "").split(" + ") if x and x not in names])
    for proof in ("remote_search", "maybe_remote", "in_range", "chosen"):
        j[proof] = bool(j.get(proof) or twin.get(proof))
    j["look_back"] = max(j.get("look_back") or 0, twin.get("look_back") or 0)


# ---------- dates ----------

def parse_when(s):
    """-> (aware UTC datetime or None, date_only). A date-only value counts as the END of that day, so a
    posting dated 'today' is never rejected as old. Years before 2000 (epoch zero) are treated as missing."""
    s = str(s or "").strip()
    if not s:
        return None, False
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            d = dt.date.fromisoformat(s)
            x = dt.datetime(d.year, d.month, d.day, tzinfo=UTC) + dt.timedelta(days=1)
            return (x, True) if d.year >= 2000 else (None, False)
        x = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if x.tzinfo is None:
            x = x.replace(tzinfo=UTC)
        x = x.astimezone(UTC)
        return (x, False) if x.year >= 2000 else (None, False)
    except ValueError:
        m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
        return parse_when(m.group(1)) if m and m.group(1) != s else (None, False)


def ms_to_iso(ms):
    try:
        ms = float(ms)
        return dt.datetime.fromtimestamp(ms / 1000, UTC).isoformat() if ms > 0 else ""
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def resolve_dates(j, now, firstseen):
    """Set posted (display), age_hours and date_unknown. With no published date the first-seen time is used
    and the digest says so. updated_at is never shown as the posting date."""
    when, _ = parse_when(j.get("published_at"))
    if when:
        j["date_unknown"] = False
        j["posted"] = str(j["published_at"])[:10]
    else:
        first = firstseen.setdefault(j["id"], now.isoformat())
        j["first_seen_at"] = first
        when = parse_when(first)[0] or now
        j["date_unknown"] = True
        j["posted"] = f"date unknown, first seen {first[:10]}"
    j["age_hours"] = max(0.0, (now - when).total_seconds() / 3600)


# ---------- identity ----------

_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}
_LEGAL = {"inc", "incorporated", "ltd", "limited", "llc", "llp", "lp", "corp", "corporation", "co", "company", "plc",
          "gmbh", "ag", "sa", "bv", "pty", "ulc"}
_WORK_STYLE = re.compile(r"[(\[]\s*(?:remote|hybrid|on-?site|in-office)[^)\]]*[)\]]|\s[-|]\s*(?:remote|hybrid|on-?site)\s*$",
                         re.I)


def norm_title(t):
    """Lower case, punctuation and '(Hybrid)' notes removed. Level numerals stay, so 'Analyst I' and
    'Analyst II' differ ('I' and '1' are the same level)."""
    toks = re.sub(r"[^\w ]|_", " ", _WORK_STYLE.sub(" ", t or "").lower()).split()
    if toks and toks[-1] in _ROMAN:
        toks[-1] = _ROMAN[toks[-1]]
    return " ".join(toks)


def norm_company(c):
    """'Acme, Inc.' and 'ACME' are the same employer. 'Acme Health' is another one."""
    toks = re.sub(r"[^\w ]|_", " ", (c or "").lower()).split()
    while len(toks) > 1 and toks[-1] in _LEGAL:
        toks.pop()
    return " ".join(toks)


def city(location):
    """The first part of a location, or '' when it names no single place."""
    first = re.split(r"[,|(/]", (location or "").lower())[0]
    if re.search(r"\d+\s+locations?|remote|anywhere|multiple|various", first):
        return ""
    return " ".join(w for w in re.sub(r"[^\w ]", " ", first).split() if w not in ("greater", "area", "metropolitan"))


def cities(j):
    return {c for c in (city(x) for x in [j.get("location", ""), *(j.get("extra_loc") or [])]) if c}


def same_place(a, b):
    """True when two postings could be in the same place. Unknown matches anything."""
    ca, cb = cities(a), cities(b)
    return not ca or not cb or any(x == y or f" {x} " in f" {y} " or f" {y} " in f" {x} " for x in ca for y in cb)


NO_TOWN = re.compile(r"hybrid|remote|office|\bhq\b|head|location|multiple|various|on-?site|campus|flexible|home|anywhere|wide", re.I)


def vague(j):
    """A place that says nothing about the town: "Hybrid", "Head office", "Ontario"."""
    place = str(j.get("location") or "")
    return "," not in place and bool(not place or countries_in(place) or NO_TOWN.search(place))


def other_state(a, b):
    """Portland, OR and Portland, ME."""
    one, two = state_in(str(a.get("location") or "")), state_in(str(b.get("location") or ""))
    return bool(one and two and one != two)


def title_key(j):
    return f"{norm_company(j['company'])}|{norm_title(j['title'])}"


def job_key(j):
    """Employer, title and city: what a reposted job keeps when its id changes."""
    return f"{title_key(j)}|{city(j.get('location'))}"


def old_key(j):
    """The key written by kit versions before 2.0. Still honoured until it expires."""
    toks = re.sub(r"[^a-z0-9 ]", " ", (j["title"] or "").lower()).split()
    if toks and toks[-1] in _ROMAN:
        toks[-1] = _ROMAN[toks[-1]]
    return f"{j['company'].lower()}|{' '.join(toks)}"


def text_mark(desc):
    """A short mark for a posting's text. A repost keeps its text, another opening has its own, if only another ward number."""
    letters = re.sub(r"[\W_]+", "", (desc or "").lower())
    return hashlib.sha1(letters[:2000].encode()).hexdigest()[:10] if letters else ""


def same_text(a, b):
    """Is one ad a copy of the other? A copy may be cut short, laid out differently or have lines added around it. One other
    word inside can mean another opening: days for nights."""
    short, long = sorted((re.sub(r"[\W_]+", "", (x or "").lower()) for x in (a, b)), key=len)
    return bool(short) and (short == long or len(short) >= 150 and short in long)    # a few words prove nothing, unless they are all there is


def look_alike(a, b):
    """One employer and title, on two sites, in what could be one place."""
    # A long title is a name of its own when one site is vague about the place ("Hybrid", "Head office"). But Boston is not Chicago.
    named = len(norm_title(a["title"]).split()) >= 5
    return (a["source"] != b["source"] and title_key(a) == title_key(b) and not other_state(a, b)
            and (same_place(a, b) or (named and (vague(a) or vague(b)))))


def merge_duplicates(cands, rank):
    """The same job found on two sites is kept once: the copy from the best source, with its gaps filled from
    the other. Postings in different cities, two postings on one site, or two texts that differ, are separate jobs.
    A copy whose text isn't there yet can't be told apart, so it stays until it was opened.
    rank(source) -> lower is better. -> (kept, dropped)."""
    groups = {}
    for j in cands:
        groups.setdefault(title_key(j), []).append(j)
    kept, dropped = [], []
    for group in groups.values():
        group.sort(key=lambda j: (rank(j["source"]), not j.get("desc")))
        mine = []
        for j in group:
            twin = next((k for k in mine if look_alike(k, j) and same_text(k.get("desc"), j.get("desc"))), None)
            if twin is None:
                mine.append(j)
                continue
            dropped.append(j)
            absorb(twin, j)
            for f in ("salary_box", "type", "salary_struct", "seniority"):
                if not twin.get(f) and j.get(f):
                    twin[f] = j[f]
            if not parse_when(twin.get("published_at"))[0] and parse_when(j.get("published_at"))[0]:
                twin["published_at"] = j["published_at"]
        kept += mine
    return kept, dropped
