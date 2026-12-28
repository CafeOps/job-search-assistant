"""Turns the run log into answers a person can use: is it running, which searches work, what is being kept out, and
what would happen if a setting changed. It only advises. Settings change when the user says so."""
from __future__ import annotations

import copy
import datetime as dt
import json
import platform
import re
from collections import Counter, defaultdict

from . import rules
from .jobs import job_key
from .occupations import VAGUE
from .places import eligible
from .settings import KNOWN, PLAIN, Settings, shown, standard, unknown_settings
from .sources import BOARDS

ANSWER = re.compile(r"^\s*#?(\d+)\s*[:=.)-]?\s*(yes|no|y|n|good|bad|applied)\b[\s:,.-]*(.*)$", re.I)
OPINION = re.compile(r"^\s*#?(\d+)(?:\s*[:=.)-]\s*|\s+)([a-z].*)$", re.I)          # "5 too far"
# "no, already applied" says applied. "no, applied elsewhere" does not.
APPLIED = re.compile(r"(?:(?:i|i've|have|just|already)\s+)*applied"
                     r"(?:\s+(?:already|(?:to|for)\s+(?:it|this|that)(?:\s+(?:one|job|role|position|vacancy|posting))?|"
                     r"online|today|yesterday|thanks|(?:(?:back\s+)?in|last|this|on)\s+\w+|\w+\s+(?:days?|weeks?|months?)\s+ago|"
                     r"(?:on|through|via)\s+(?:(?:their|the)\s+)?\w+(?:\s+(?:site|website|page|portal))?))*"
                     r"(?:\s+there)?\s*(?:$|[.,!:(-])", re.I)
NOT_THIS = re.compile(r"\b(?:elsewhere|somewhere else|(?:another|other|different|similar)\s+(?:\w+\s+)?"
                      r"(?:one|job|role|position|vacancy|company|employer|place|home)s?)\b|\?$", re.I)
LIKES = re.compile(r"(?:(?:it|this|that|looks?|sounds?|seems?|is|are|very|really|quite|pretty|i|i'd|i'll|would|will|definitely|absolutely)\s+)*"
                   r"(?:yeah|yep|yup|good|great|nice|perfect|excellent|awesome|cool|ok(?:ay)?|interest\w*|like|love|maybe|fine|sure|definitely|"
                   r"absolutely|not bad|(?:would|could) work|works for me|this one|(?:want to |going to )?apply)\b(?!\s+not\b)", re.I)
DISLIKES = re.compile(r"\b(?:nope|nah|not(?! sure)|never|too|far|away|low|bad|skip|pass|hate|wrong|boring|cannot|"
                      r"(?:do|does|is|ca|wo)n'?t)\b", re.I)
# A number starts a new answer only when a word like these follows. In "2 no, 12-hour shifts" and "2 no, 18 an hour" it belongs to the reason.
_STARTS = (r"(?:yes|no|y|n|nope|nah|yeah|yep|yup|good|bad|applied|already|too|way|not|looks?|sounds?|seems?|is|are|i|i'd|i'll|i've|maybe|ok|okay|"
           r"great|nice|perfect|excellent|awesome|cool|fine|sure|like|love|hate|skip|pass|very|really|quite|pretty|definitely|absolutely|would|will|"
           r"want|never|interest\w*)\b")
_NUMBER = r"#?\d{1,2}(?:\s*[:=.)-]\s*|\s+)"
NEXT = re.compile(rf"[;\n]|,\s*(?={_NUMBER}{_STARTS})|(?<!band)(?<!grade)(?<!level)(?<!tier)\s+(?={_NUMBER}(?:yes|no|applied|too)\b)", re.I)
SHARED = re.compile(rf"(?<![\w$.,-])#?(\d{{1,2}})((?:\s*(?:,|&|\+|and)\s*#?\d{{1,2}}\b)+)"          # "1 and 3 yes"
                    rf"(?:\s*[:=.)-]\s*|\s+)(?={_STARTS})([^,;\n]*)", re.I)


# ---------- the user's answers ----------

def _one_for_each(shared):
    """A match of SHARED, '1 and 3 yes' -> '1 yes; 3 yes'."""
    numbers = re.findall(r"\d+", shared.group(1) + shared.group(2))
    return "; ".join(f"{n} {shared.group(3)}" for n in numbers)


def _one_answer(part):
    """-> (number, 'yes'|'no'|'applied', reason), or None when it isn't clear."""
    m, said = ANSWER.match(part), OPINION.match(part)
    if m:
        word, reason = m.group(2).lower(), m.group(3).strip()
        answer = {"y": "yes", "good": "yes", "n": "no", "bad": "no"}.get(word, word)
    elif said and not part.strip().endswith("?"):
        reason = said.group(2).strip()
        answer = "yes" if LIKES.match(reason) else "no" if DISLIKES.search(reason) else ""
    else:
        return None
    if APPLIED.match(reason) and not NOT_THIS.search(reason):
        answer = "applied"
    if answer == "applied" and NOT_THIS.search(part.strip()):      # a wrong "applied" would hide the job
        return None
    return (int((m or said).group(1)), answer, reason) if answer else None


def parse_answers(texts: list[str]) -> list[tuple[int, str, str]]:
    """'1 yes', '2 no, too junior', '3 too far', '4 and 5 no', or all in one text -> [(number, 'yes'|'no'|'applied', reason)].
    Raises ValueError for what isn't clear: a wrong "no" would hide jobs."""
    out, text = [], SHARED.sub(_one_for_each, "; ".join(texts))
    for part in filter(str.strip, NEXT.split(text)):
        answer = _one_answer(part)
        if not answer:
            raise ValueError(f"I can't read '{part.strip()}'. Write a number and yes, no or applied, like: 2 no, too junior")
        out.append(answer)
    return out


def _local_day(line):
    return dt.datetime.fromisoformat(line["at"]).astimezone().date().isoformat()


def numbered_picks(lines: list[dict], day: str = "", run: str | None = None) -> dict[int, dict]:
    """The picks of the newest digest that had any, of the digest of one day ('2027-02-09'), or of one batch -> {number: job line}."""
    numbered = [x for x in lines if x["kind"] == "job" and x.get("number")]
    runs = [x["run"] for x in numbered if (not day or _local_day(x) == day) and (run is None or x["run"] == run)]
    if not runs:
        return {}
    newest = max(runs)
    return {x["number"]: x for x in numbered if x["run"] == newest}


def answer_lines(answers: list[tuple[int, str, str]], picks: dict[int, dict]) -> tuple[list[dict], list[str]]:
    """-> (log lines, messages for the user)."""
    lines, said = [], []
    for number, answer, reason in answers:
        job = picks.get(number)
        if not job:
            said.append(f"There is no pick number {number} in that digest.")
            continue
        lines.append({"kind": "answer", "answer": answer, "reason": reason,
                      **{k: job.get(k, "") for k in ("id", "title", "company", "found_by")}})
        said.append(f"{number}. {job['title']} - {job['company']}: {answer}{f' ({reason})' if reason else ''}")
        if answer == "applied":
            line = f"{job['company']} | {job['title']} | {job.get('link', '')}"
            said.append(f"   To hide it from now on, add this line to exclude_postings: \"{line}\"")
    return lines, said


# ---------- trying a change ----------

def _names(value):
    """The words of one entry of a list, in small letters. A skill can have several names."""
    return [str(n).lower() for n in (value if isinstance(value, list) else [value])]


def change(raw: dict, edits: list[str]) -> dict:
    """A copy of the settings with edits applied. An edit is 'key=value', 'list+=word' or 'list-=word'.
    A dot reaches inside a block: contracts.min_months=6. Raises ValueError."""
    raw = standard(copy.deepcopy(raw))
    for edit in edits:
        m = re.match(r"^\s*([\w.]+)\s*(\+=|-=|=)\s*(.*)$", edit, re.S)
        if not m:
            raise ValueError(f"I can't read '{edit}'. Write it like min_skills=2 or title_exclude_words-=manager")
        *path, key = m.group(1).split(".")
        key = PLAIN.get(key, key) if not path else key
        block = raw
        for p in path:
            block = block.setdefault(p, {})
        try:
            value = json.loads(m.group(3))
        except ValueError:
            value = m.group(3).strip()
        if m.group(2) == "=":
            block[key] = value
        else:
            old = block.get(key) or []
            gone = str(value).lower()
            block[key] = [*old, value] if m.group(2) == "+=" else [x for x in old if gone not in _names(x)]
    return raw


def compare(postings: list[dict], before: dict, after: dict) -> tuple[list, list]:
    """Judge real saved postings under two sets of settings. -> (jobs gained, jobs lost)."""
    a, b = Settings(before), Settings(after)
    gained, lost = [], []
    for p in postings:
        was, now = rules.rejudge(dict(p), a), rules.rejudge(dict(p), b)
        if was and not now:
            gained.append((p, was))
        elif now and not was:
            lost.append((p, now))
    return gained, lost


_LEVEL = {"senior", "sr", "junior", "jr", "intermediate", "lead", "principal", "staff", "head", "chief", "entry", "level",
          "the", "and", "of", "for", "in", "to"}


def _other_titles(jobs, s):
    """The titles that are not on the list, once per employer -> {(title, employer): its words}."""
    titles = {}
    for j in jobs:
        if j["reject"] in (None, "title not on your list") and rules.closeness(j["title"], s) == (2 if s.field else 3):
            first = re.split(r"\s[-\u2013|:]\s|[,(/]", j["title"].lower())[0]
            titles[first, j["company"]] = [w for w in re.findall(r"[^\W\d_][\w&'+-]+", first) if w not in _LEVEL]
    return titles


def _phrases(words):
    """The words and pairs of words of one title that can say what kind of job it is."""
    single = (x for x in words if x not in VAGUE)
    pairs = (" ".join(x) for x in zip(words, words[1:]) if not VAGUE.issuperset(x))
    return {*single, *pairs}


def _phrase_count(titles, s, taken):
    """In how many of the titles each phrase is. A phrase inside one that is already listed is not counted."""
    count = Counter()
    for words in titles.values():
        for phrase in _phrases(words):
            if (not s.field or s.field.search(phrase)) and not any(phrase in listed for listed, _ in taken):
                count[phrase] += 1
    return count


def near_titles(jobs: list[dict], s: Settings, least: int = 3, most: int = 3) -> list[tuple[str, int]]:
    """What many jobs in the same searches are called when it isn't on the user's list -> [(words, how many)].
    In a field we know, only words of that field."""
    if not s.lane:
        return []
    titles = _other_titles(jobs, s)
    out = []
    while titles and len(out) < most:
        count = _phrase_count(titles, s, out)
        word, n = max(count.items(), key=lambda x: (x[1], -len(x[0]), x[0]), default=("", 0))
        if n < least:
            break
        longer = (p for p, c in count.items() if word in p.split() and c >= 0.7 * n)
        word = max(longer, key=lambda p: (len(p.split()), count[p]), default=word)      # "accounts payable", not "accounts"
        out.append((word, count[word]))
        titles = {k: w for k, w in titles.items() if word not in " ".join(w)}
    return out


def _stopped(j, s):
    """Would the listing alone, without the posting's text, keep this job out?"""
    return rules.by_listing(dict(j), s) or not eligible(j, s)[0]


def unopened(lines, before, after, opened=()):
    """Listings that the title, employer or place stopped before they were opened, and that a change lets through."""
    a, b, seen = Settings(before), Settings(after), {}
    for x in lines:
        if x["kind"] == "job" and x["result"] == "rejected" and x["id"] not in opened:
            j = {**x, "link": x.get("link", "")}
            if _stopped(j, a) and not _stopped(j, b):
                seen[x["id"]] = x
    return list(seen.values())


def _described(p):
    return f"{p['title']} - {p['company']} ({p['location'] or 'place unknown'})"


def _changes_a_search(edit):
    key = re.match(r"\s*(\w+)", edit)
    return bool(key) and key.group(1) in SEARCH


def _try_problems(before, after, edits):
    """What to warn about before the results of a tried change."""
    known = {*Settings(before).problems, *unknown_settings(before)}
    out = [f"PROBLEM: {p}" for p in (*Settings(after).problems, *unknown_settings(after)) if p not in known]
    searched = [e for e in edits if _changes_a_search(e)]
    if searched:
        out.append(f"PROBLEM: {searched[0]} changes what is searched, and only a new search can show that. Change it, then run --dry.")
    elif after == standard(before):
        out.append("PROBLEM: this changes nothing. Check the spelling against your settings file.")
    return out


def show_try(postings: list[dict], lines: list[dict], before: dict, edits: list[str]) -> str:
    after = change(before, edits)
    problems = _try_problems(before, after, edits)
    gained, lost = compare(postings, before, after)
    extra = unopened(lines, before, after, {p["id"] for p in postings})
    out = [f"Trying {', '.join(edits)} on {len(postings)} postings that were opened in the last 30 days. Nothing was changed.", ""]
    out += problems
    out += [f"{len(gained)} more would have been picked:"] + [f"  + {_described(p)}  [was: {why}]" for p, why in gained[:15]]
    out += [f"{len(lost)} would have been left out:"] + [f"  - {_described(p)}  [now: {why}]" for p, why in lost[:15]]
    if extra:
        out += [f"{len(extra)} more listings would be opened and checked, for example:"] + [f"  ? {_described(x)}" for x in extra[:8]]
    return "\n".join(out)


def _a_tenth_less(n):
    return round(n * 0.9, 2) if n < 1000 else int(n * 0.9)


def _one_step_looser(s):
    """-> the changes worth trying, each as {setting: new value}."""
    steps = []
    if s.stack and s.min_hits >= 1:
        steps.append({"min_stack_hits": s.min_hits - 1})
    if s.lane and s.min_hits_off_title > s.min_hits:
        steps.append({"min_stack_hits_offtitle": s.min_hits_off_title - 1})
    floors = (("pay_floor", s.pay_floor), ("contracts.hourly_floor", s.hourly_floor))
    pay = {key: _a_tenth_less(n) for key, n in floors if n}
    if pay:
        steps.append(pay)
    if s.min_months > 1:
        steps.append({"contracts.min_months": max(1, int(s.min_months / 2))})
    return steps


def better(postings: list[dict], raw: dict) -> list[tuple[dict, list[dict]]]:
    """One-step loosenings that would have added jobs, tried on the saved postings. -> [({setting: new value}, jobs)]."""
    out = []
    for step in _one_step_looser(Settings(raw)):
        gained, _ = compare(postings, raw, change(raw, [f"{key}={value}" for key, value in step.items()]))
        if gained:
            out.append((step, [p for p, _ in gained]))
    return out


def ideas(postings, raw):
    """The same in words, for the report."""
    out = []
    for step, jobs in better(postings, raw):
        change_said = " and ".join(f"{shown(key)} at {value}" for key, value in step.items())
        examples = "; ".join(f"{p['title']} - {p['company']}" for p in jobs[:3])
        out.append(f"{change_said} would have added {len(jobs)} job{'s' if len(jobs) > 1 else ''}: {examples}")
    return out


# ---------- advice ----------

# Which setting decides on each reason.
SETTING = {"title too senior": "title_exclude_seniority", "title you don't want": "title_exclude_words",
           "title not on your list": "min_skills_other_titles", "too few of your skills": "min_skills", "a must-have word is missing": "must_mention",
           "job type you don't want": "exclude_types", "under pay floor": "pay_floor", "under hourly floor": "contracts.hourly_floor",
           "location": "location_words", "not remote": "location_words", "short contract": "contracts.min_months", "contract": "contracts.allowed",
           "employer not on include list": "include_companies", "level too senior": "exclude_levels", "no pay posted": "require_pay"}
# The same settings as the questions of the start script, for people who never see the settings file.
QUESTION = {"title_exclude_seniority": "The title words you don't want", "title_exclude_words": "The title words you don't want",
            "min_skills_other_titles": "The rule that another title needs some of your skills", "min_skills": "The number of skills an ad must name",
            "exclude_types": "Your answer about full-time, part-time or volunteering", "pay_floor": "The least you would work for",
            "contracts.hourly_floor": "The least you would work for", "location_words": "The place and distance",
            "contracts.allowed": "Your no to temporary jobs", "contracts.min_months": "The shortest contract you take",
            "include_companies": "Your list of the only employers to show from LinkedIn",
            "exclude_levels": "The job levels you don't want", "require_pay": "Your rule that an ad must show its pay"}
# Loosening one of these by a step can make sense. The words, employers and levels that a user rules out are their own choice.
DEGREE = {"title not on your list", "too few of your skills", "under pay floor", "under hourly floor", "short contract"}
# A change of these doesn't say whether the rules got better.
RECORDS = {"exclude_postings", "exclude_companies", "watchlist", "flag_companies", "connections_file", "_answers"}
SEARCH = {"keywords", "linkedin", "job_banks", "job_alerts", "watchlist", "max_age_hours", "first_scan_days", "catch_up_days"}
COMMON = {"and", "the", "for", "with", "of", "in", "to", "at", "a", "full", "time", "part", "remote", "hybrid"}


def listed_before(j: dict, history: list[dict], now: dt.datetime, days: int = 7) -> str | None:
    """The day an earlier copy of this job was first seen (same employer, title and city, another id), if that is at least
    a week ago. -> 'YYYY-MM-DD' or None."""
    key, limit = job_key(j), (now - dt.timedelta(days=days)).isoformat()
    first = min((x["at"] for x in history if x["kind"] == "job" and x["id"] != j["id"] and job_key(x) == key), default=None)
    return first[:10] if first and first < limit else None


def _received(run, source):
    return ((run.get("sources") or {}).get(source) or {}).get("received", 0)


def silent_sources(runs):
    """Sources that used to return jobs and returned none in the last 3 scans."""
    if len(runs) < 6:
        return []
    names = {n for r in runs for n in r.get("sources") or {}}
    before, lately = runs[:-3], runs[-3:]
    return sorted(n for n in names if any(_received(r, n) for r in before) and not any(_received(r, n) for r in lately))


def idle_searches(d, least=10):
    """LinkedIn and job bank searches without any pick in at least 10 scans, the busiest first. Employers that the user picked by hand
    are never called useless: an empty month at a good employer is normal."""
    idle = []
    for name, c in d["searches"].items():
        by_hand = name.startswith(("watchlist:", "job alert", "employers "))
        if c["runs"] >= least and not c["picks"] and not c["liked"] and not by_hand:
            idle.append((name, c))
    return sorted(idle, key=lambda x: -x[1]["found"])


def useless_skills(d, least=15):
    """Skill words that nearly every opened posting has, so they don't help to choose ("communication")."""
    skill_reasons = ("too few of your skills", "title not on your list")
    opened = [j for j in d["jobs"].values() if j.get("skills") is not None or j.get("why") in skill_reasons]
    count = Counter(x for j in opened for x in j.get("skills") or [])
    return [w for w, n in count.most_common(3) if len(opened) >= least and n >= 0.9 * len(opened)]


def hidden_alone(d, s):
    """For each setting: the jobs with a title from the user's list that only this setting kept out."""
    out = defaultdict(list)
    for j in d["jobs"].values():
        if j["result"] == "rejected" and not j.get("also") and j.get("why") in SETTING and (s.lane is None or s.lane.search(j["title"])):
            out[j["why"]].append(j)
    return sorted(out.items(), key=lambda x: -len(x[1]))


def _title_words(answer):
    return {w for w in re.findall(r"[^\W\d_]{3,}", str(answer.get("title", "")).lower()) if w not in COMMON}


def disliked_words(d, s, least=3):
    """Title words in at least 3 picks the user said no to, and in none they liked."""
    no = Counter(w for a in d["answers"].values() if a["answer"] == "no" for w in _title_words(a))
    good = {w for a in d["answers"].values() if a["answer"] != "no" for w in _title_words(a)}
    own = {w for term in (*s.keywords, *s._list("lane_title_words")) for w in str(term).lower().split()}
    return [(w, n) for w, n in no.most_common() if n >= least and w not in good | own]


def _picks_per_scan(lines):
    """-> the average over the scans in these lines, or None for fewer than 3 of them."""
    runs = [r for r in lines if r["kind"] == "run"]
    return sum(r.get("picks", 0) for r in runs) / len(runs) if len(runs) >= 3 else None


def last_change(lines):
    """-> (day, {setting: [old, new]}, picks per scan before, after), or None. Needs 3 scans on both sides."""
    changes = [(i, x) for i, x in enumerate(lines) if x["kind"] == "settings" and set(x["changed"]) - RECORDS]
    if not changes:
        return None
    i, x = changes[-1]
    before, after = _picks_per_scan(lines[:i]), _picks_per_scan(lines[i:])
    return None if before is None or after is None else (x["at"][:10], x["changed"], before, after)


def advice(lines: list[dict], s: Settings, plain: bool = False) -> list[str]:
    """What would help most, as sentences with the proof and with what to tell the assistant. The most useful first. plain: as in report()."""
    d, out = summary(lines), []
    for name in silent_sources(d["runs"]):
        out.append(f"{name} returned nothing in the last 3 scans, and it did before. Say: \"Check my daily scan.\"")
    for word, n in disliked_words(d, s)[:1]:
        out.append(f"You said no to {n} jobs with '{word}' in the title and yes to none. Say: \"Show me what skipping '{word}' would change.\"")
    for word in useless_skills(d)[:1]:
        out.append(f"The skill '{word}' is in nearly every posting, so it doesn't help to choose. Say: \"Take '{word}' off my skills.\"")
    loosen = [x for x in hidden_alone(d, s) if x[0] in DEGREE and not plain]      # plain: part 3 of the report says it
    for why, jobs in loosen[:1]:
        if len(jobs) >= 3:
            some = "; ".join(f"{j['title']} at {j['company']}" for j in jobs[-2:])
            out.append(f"One setting alone ({SETTING[why]}) kept out {len(jobs)} jobs with a title you want, such as {some}. "
                       "Say: \"Show me what loosening that would add.\"")
    for name, c in idle_searches(d)[:1]:
        out.append(f"The search '{name}' went through {c['found']} listings in {c['runs']} scans without a single pick. "
                   "Say: \"Replace that search.\"")
    changed = last_change(lines)
    if changed:
        day, what, before, after = changed
        what = [k for k in what if k not in RECORDS]      # the names only: this goes into an email, and a pay floor is nobody's business
        changed_said = "your settings" if plain else ", ".join(map(shown, list(what)[:3]))
        out.append(f"Since you changed {changed_said} on {day} there are {after:.1f} picks a scan instead of {before:.1f}."
                   + ("" if after >= before else " Say: \"Undo my last change.\""))
    return out


def weekly(history: list[dict], store, s: Settings, now: dt.datetime, most: int = 3) -> list[str]:
    """At most three sentences for the digest, once a week, and only when there is enough to go on."""
    last = store.status().get("last_advice")
    if last and (now.astimezone().date() - dt.date.fromisoformat(last)).days < 7:
        return []
    recent = [x for x in history if x["at"] >= (now - dt.timedelta(days=30)).isoformat()]
    return advice(recent, s)[:most] if sum(x["kind"] == "run" for x in recent) >= 5 else []


# ---------- the report ----------

def summary(lines: list[dict]) -> dict:
    """The numbers behind the report."""
    runs = [x for x in lines if x["kind"] == "run"]
    jobs = {x["id"]: x for x in lines if x["kind"] == "job"}
    answers = {x["id"]: x for x in lines if x["kind"] == "answer"}
    searches = defaultdict(Counter)
    for x in lines:
        if x["kind"] == "search":       # a search that was refused says nothing about the search, so only the ones that worked count
            fine = x.get("status") == 200
            searches[x["search"]].update(runs=fine, found=x.get("found", 0), picks=x.get("picks", 0), only=x.get("only", x.get("picks", 0)),
                                         failed=not fine)
    for a in answers.values():
        for name in str(a.get("found_by", "")).split(" + "):
            if name in searches and a["answer"] in ("yes", "applied"):
                searches[name]["liked"] += 1
    hidden = Counter(j.get("why") for j in jobs.values() if j["result"] == "rejected")      # jobs, not rows: each counts once
    return {"runs": runs, "jobs": jobs, "answers": answers, "searches": dict(searches), "hidden": hidden}


def _count(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _is_it_running(d):
    runs = d["runs"]
    dates = {r["at"][:10] for r in runs}
    opened, refused, asked = (sum(r.get(k, 0) for r in runs) for k in ("opened", "refused", "requests"))
    waiting = sum(j["result"] == "unread" and str(j.get("why", "")).startswith("not opened") for j in d["jobs"].values())
    unread = sum(j["result"] == "unread" for j in d["jobs"].values()) - waiting
    picks = sum(r.get("picks", 0) for r in runs)
    out = ["1. Is it running?",
           f"   {_count(len(runs), 'scan')} on {_count(len(dates), 'day')}. {_count(picks, 'pick')}. {_count(opened, 'posting')} opened, "
           f"{unread} could not be opened, {waiting} still waiting for their turn."]
    if asked and refused / asked > 0.2:
        out.append(f"   LinkedIn refused {refused} of {asked} requests. Fewer keywords or pages would get more postings opened.")
    common = Counter(p for r in runs for p in r.get("problems", []))
    out += [f"   Keeps happening ({n} scans): {p}" for p, n in common.most_common(3) if n >= max(2, len(runs) / 3)]
    return out


def _which_searches(d, lines, plain):
    out = ["2. Which searches work?"]
    ranked = sorted(d["searches"].items(), key=lambda x: (-x[1]["liked"], -x[1]["picks"], x[1]["found"]))
    gave_picks = []
    for name, c in ranked:
        if c["picks"]:
            liked = f", you liked {c['liked']}" if c["liked"] else ""
            gave_picks.append(f"   {name}: {c['picks']} picks from {c['found']} listings{liked}")
    out += gave_picks[:8] or ["   None has given a pick yet."]
    idle = idle_searches(d, 5)
    if idle:
        out.append("   No pick in at least 5 scans, so change or drop these first: "
                   + "; ".join(f"{n} ({c['found']} listings)" for n, c in idle[:6]))
    more = sorted({x["search"] for x in lines if x["kind"] == "search" and x.get("more")})
    if more:
        out.append(f"   {_count(len(more), 'search').replace('searchs', 'searches')} had more jobs than were read, for example '{more[0]}'. "
                   "Narrower words or a smaller distance show more of them" +
                   ("." if plain else ", and so does linkedin.pages at 12 (two pages of 60)."))
    return out


def _kept_out(d, s, plain):
    out = ["3. What is being kept out?", "   " + (", ".join(f"{n} {why}" for why, n in d["hidden"].most_common(6)) or "nothing")]
    for why, jobs in hidden_alone(d, s)[:3]:
        name = QUESTION.get(SETTING[why], SETTING[why]) if plain else SETTING[why]
        out.append(f"   {name} alone kept out {len(jobs)} with a title from your list." + (" Too strict?" if why in DEGREE | {"location"} else ""))
        out += [f"   - {j['title']} - {j['company']}: {j.get('close') or why}" for j in jobs[-3:]]
    return out


def _opinions(d, plain):
    out = ["4. What did you think of the picks?"]
    votes = Counter(a["answer"] for a in d["answers"].values())
    if not votes:
        return [*out, "   No answers yet. After a list, say for example: 1 yes, 2 no, too junior."]
    said_no = [a for a in d["answers"].values() if a["answer"] == "no"]
    reasons = Counter(a["reason"].lower() for a in said_no if a.get("reason"))
    why_not = " Why not: " + ", ".join(f"{r} ({n})" for r, n in reasons.most_common(5)) if reasons else ""
    out.append(f"   {votes['yes'] + votes['applied']} yes, {votes['no']} no.{why_not}")
    again = Counter(a["company"] for a in said_no)
    hide = "Choose 3 to leave it out." if plain else "exclude_companies would hide it."
    out += [f"   You said no to {c} {n} times. {hide}" for c, n in again.items() if n >= 2]
    return out


def report(lines: list[dict], postings: list[dict], raw: dict, days: int, plain: bool = False) -> str:
    """plain: for somebody who only knows the start script. No names of settings, and no commands to type."""
    d, s = summary(lines), Settings(raw)
    out = [f"HOW YOUR JOB SEARCH IS DOING (last {days} days)", ""]
    if not d["runs"]:
        return "\n".join([*out, "No scans yet. Run one first, then come back in a few days."])
    out += _is_it_running(d)
    out += ["", *_which_searches(d, lines, plain)]
    out += ["", *_kept_out(d, s, plain)]
    out += ["", *_opinions(d, plain)]
    out += ["", "5. What could change?"]
    if plain:       # the start script offers the changes itself
        return "\n".join([*out, *(f"   - {re.sub(chr(32) + 'Say: .*$', '', t)}" for t in advice(lines, s, plain=True))])
    tips = advice(lines, s) + ideas(postings, raw)
    out += [f"   - {t}" for t in tips] or ["   Loosening one setting by a step would not have added a job. "
                                          "The searches matter more than the filters."]
    out.append("   See any change before you make it: jobscan.py --try min_skills=2")
    return "\n".join(out)


def bug_report(lines: list[dict], status: dict, raw: dict, version: str) -> str:
    """What a maintainer needs, and nothing else. Only fixed codes, counts and names of settings go in, never a title, employer,
    place, keyword or address."""
    runs = [x for x in lines if x["kind"] == "run"]
    failure = str((status.get("last_failure") or {}).get("reason", ""))
    facts = ("at", "minutes", "listings", "opened", "picks", "requests", "refused", "rejected", "error")
    codes = r"\b[45]\d\d(?: \d\.\d\.\d+)?\b|exit \d+|timed? ?out|refused|password|scan failed"
    return json.dumps({
        "version": version, "python": platform.python_version(), "system": f"{platform.system()} {platform.release()}",
        "settings used": sorted(k for k in raw if k in KNOWN or k in PLAIN),
        "job systems": sorted({w.get("ats") for w in raw.get("watchlist") or [] if isinstance(w, dict) and w.get("ats") in BOARDS}),
        "last runs": [{**{k: r.get(k) for k in facts}, "problems": r.get("codes") or []} for r in runs[-5:]],
        "last failure": re.findall(codes, failure, re.I)}, indent=1)
