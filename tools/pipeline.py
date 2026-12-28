"""What is due today, and how the search is going. Reads <data folder>/PIPELINE.md and changes nothing.

  <python> tools/pipeline.py                      # today
  <python> tools/pipeline.py --today 2027-02-15   # as if it were that day
  <python> tools/pipeline.py --file other.md

It follows the rules in docs/08-outreach.md: a date in "Next step" is the day to act, an application without one is
looked at after 10 working days, and 15 applications with fewer than 2 calls means stop and look first.
A day with two readings, or a deadline without a date such as "by Friday", is asked about and never guessed."""
import argparse
import datetime as dt
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH = (r"(?P<m>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
         r"nov(?:ember)?|dec(?:ember)?)\b\.?")

NTH = r"(?P<d>\d\d?)(?:st|nd|rd|th)?(?![\d:])"
YEAR = r"[ ,-]{1,2}(?P<y>20\d\d)(?!\d)"
FORMS = [re.compile(x, re.I) for x in (         # in this order: what one of them has read is gone for the next
    r"(?<!\d)(?P<y>20\d\d)([-/.])(?P<m>\d\d?)\2(?P<d>\d\d?)(?!\d)",                                     # 2027-01-08, also with a time after it
    r"(?<![\d/.-])(?P<a>\d\d?)([/.-])(?P<b>\d\d?)\2(?P<y>(?:20)?\d\d)(?![/.-]?\d)",                     # 27/12/2026 or 12/27/2026
    rf"\b{MONTH}[ -]?{NTH}{YEAR}",                                                                      # Dec 27, 2026
    rf"(?<![\d:.]){NTH}(?:\.| of)?[ -]?{MONTH}(?:{YEAR})?",                                             # 27 Dec 2026, or without the year
    rf"\b{MONTH}[ -]?{NTH}",                                                                            # Dec 27
    r"\b\d\d?(?:\.|er)? (?:de )?[^\W\d_]{3,}\.? (?:de )?20\d\d(?![-\w])")]                                 # a month in another language
BY = (r"\b(?:by|before|until|within|due|deadline(?: is)?|expires|closes):? "
      r"(?:(?:next|this|on|at|noon|midnight|cob|eod|end of day|close of business|\d\d?(?::\d\d)? ?(?:[ap]m)?),? ){0,3}?")
WEEKDAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\b"
GAP = (r"(?:[-:,( ]|the |at |on |noon|midnight|cob|eod|end of day|close of business|['\u2019]s \w+|[ECMP][SD]?T|GMT|BST|CES?T|UTC"
       r"|\d\d?(?::\d\d)?(?!\d)(?: ?[ap]\.?m\.?)?)")           # what may stand between a deadline word and its date
SOON = re.compile(      # "by Friday", "due 5/6": a deadline with no date right after it (\0 is a date already read)
    BY + rf"({WEEKDAY}|today\b|tomorrow\b|tonight\b|(?:next |this )?(?:week|month)\b|(?:the )?end of (?:the |next |this )?(?:week|month)\b"
    r"|the \d\d?(?:st|nd|rd|th)(?=[.,;)]| at\b|$)|\d+ (?:working |business )?(?:days?|weeks?)\b|\d\d?/\d\d?(?![/\d]))"
    rf"(?!{GAP}*\0)", re.I)
DEADLINE = re.compile(BY + rf"(?:{WEEKDAY}|{GAP})*$", re.I)
PRESSING = re.compile(r"\b(?:assessment|deadline|(?:expires in|within) \d+ (?:hours?|days?)"
                      r"|(?:interview|phone screen|call)\b(?:\.m\.|[^.;!?])*\b(?:today|tonight|tomorrow|(?:mon|tues|wednes|thurs|fri)day)"
                      r"|(?:reply|respond|answer|accept|apply|submit|finish|complete|due) (?:by|before))\b", re.I)
PARTS = re.compile(rf"[.;!?](?=\s|$)|,(?!{GAP}*\0)|\b(?:and|then)\b", re.I)            # \0 is a date already read
SENT = ("APPLIED", "INTERVIEW", "OFFER", "REJECTED", "NO REPLY", "CALL")
ANSWERED = ("INTERVIEW", "OFFER", "CALL")
CLOSED = ("REJECTED", "NO REPLY", "WITHDRAWN", "CLOSED", "DECLINED", "SKIP")
WAIT_DAYS, CHECK_AT, CALLS_WANTED = 10, 15, 2


def a_day(year, month, day):
    try:
        return dt.date(int(year), int(month), int(day))
    except ValueError:
        return None


def dates_in(text):
    """-> (the days with one reading, what to ask about, the days that are a deadline, the text with each day cut out as \\0)."""
    text = re.sub(r"https?://\S+", " ", text or "")
    found, ask, firm = [], [], set()

    def take(m):
        g = m.groupdict()
        month, year = g.get("m") or "", g.get("y") or ""
        if month == "may" and not year:         # "round 2 may follow"
            return m[0]
        if month.isalpha():
            month = MONTHS.index(month[:3].lower()) + 1
        pairs = [(g["b"], g["a"]), (g["a"], g["b"])] if g.get("a") else [(month, g.get("d"))]
        days = {a_day(year, mm, dd) for mm, dd in pairs} - {None} if len(year) == 4 else set()
        if len(days) == 1:
            found.append(days.pop())
            if DEADLINE.search(m.string[:m.start()]):
                firm.add(found[-1])
        else:
            ask.append(m[0])
        return " \0 "

    for form in FORMS:
        text = form.sub(take, text)
    return found, ask + [m[1] for m in SOON.finditer(text)], firm, text


def working_days(start, end):
    """Weekdays after start, up to and including end."""
    return sum((start + dt.timedelta(days=i)).weekday() < 5 for i in range(1, (end - start).days + 1))


def read(text: str) -> list[dict]:
    """The table in PIPELINE.md -> list of {column: text}, column names in lower case."""
    head, rows = None, []
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if head is None:
            head = [c.lower() for c in cells]
        elif not set("".join(cells)) <= set("-: "):
            rows.append(dict(zip(head, cells)))
    return rows



def status(row):
    s = row.get("status", "").upper()
    return next((x for x in (*SENT, *CLOSED, "OUTREACH", "READY", "RATE-FIRST", "PAY CHECK") if s.startswith(x)), s.split(",")[0])


def answered(row):
    """Did this application lead to a call or an interview? A later no doesn't undo that: "REJECTED after interview, no offer" counts."""
    text = row.get("status", "")
    if re.search(r"\bafter (?:\w+ ){0,2}(?:interview|phone screen|call|offer)", text, re.I):
        return True
    if status(row) in ANSWERED:
        return True
    names_one = re.search(r"\b(?:interview|phone screen|call|offer)", text, re.I)
    says_none = re.search(r"\b(?:no|without|before(?: the| an| a)?) (?:interview|call|phone|offer)", text, re.I)
    return bool(names_one and not says_none)



def pressing(row):
    """An offer, a test or an interview that still waits for something."""
    if re.search(r"^(?:offer|interview|call|assessment|test)?\W*(?:(?:verbally|formally) )?(?:accepted|declined)\b", row.get("status", ""), re.I):
        return False
    return status(row).startswith(("OFFER", "INTERVIEW", "CALL", "ASSESSMENT", "TEST")) or bool(PRESSING.search(row.get("next step", "")))


def source(row):
    m = re.search(r"source:\s*([^.|;]+)", row.get("sent", ""), re.I)
    return m.group(1).strip().lower() if m else "not recorded"


def _urgent_without_a_day(rest):
    """The first part of "Next step" that is urgent and has no day of its own, or None. rest: the step with each day cut out as \\0."""
    parts = PARTS.split(re.sub(r"\.m\.(?=\s*(?:on\s+)?\0)", "m", rest))      # "10 a.m. on <day>" is one part
    return next((x.strip() for x in parts if "\0" not in x and PRESSING.search(x)), None)


def _look_at(row, today, due, coming, quiet):
    """One open row: adds (the day that it sorts by, the line for the user) to what is due, what is coming or what has gone quiet."""
    name = f"{row.get('company', '?')}, {row.get('role / req', '?')} ({status(row).lower()})"
    step = row.get("next step", "")
    when, ask, firm, rest = dates_in(step)
    began = (dates_in(row.get("date", ""))[0] or [None])[0]
    if not ask and pressing(row):         # in a file "tomorrow" means another day every day
        ask = [m.group() for m in re.finditer(rf"\b(?:today|tonight|tomorrow)\b(?!{GAP}*\0)", rest, re.I)][:1]
    if ask:
        asked = '" and "'.join(ask)
        due.append((dt.date.min, f'{name}: which day is "{asked}"? Write it as YYYY-MM-DD in "Next step". {step}'))
    past, later = [d for d in when if d <= today], [d for d in when if d > today]
    if later:       # an older day is then only a note ("applied 2027-01-04"), unless it was a deadline
        past = [d for d in past if d == today or d in firm]
    if past:
        day = max(past)
        due.append((day, f"{name}: {'today' if day == today else f'was due {day}'}. {step}"))
    if later and (min(later) - today).days <= 7:
        coming.append((min(later), f"{min(later)} {name}: {step}"))
    if when:        # a day for something else doesn't cover an urgent part that has none
        bare = _urgent_without_a_day(rest)
        if bare and pressing(row) and not ask:
            due.append((dt.date.min, f'{name}: no day to act for "{bare}". Put one in "Next step" as YYYY-MM-DD. {step}'))
        return
    if status(row).startswith("SUBMITTED"):
        due.append((began or today, f"{name}: find out whether it really went out (docs/07). {step}".strip()))
    elif ask and status(row) != "APPLIED":
        return
    elif status(row) in ("READY", "PAY CHECK", "RATE-FIRST", "OUTREACH"):
        due.append((began or today, f"{name}: {step or 'decide the next step'}"))
    elif pressing(row) and not ask:
        due.append((dt.date.min, f'{name}: no day to act. Put one in "Next step" as YYYY-MM-DD. {step}'.strip()))
    elif status(row) == "APPLIED" and began and working_days(began, today) >= WAIT_DAYS:
        quiet.append((began, f"{name}: {working_days(began, today)} working days without news. Follow up once if there is a named "
                             "contact, else mark it NO REPLY."))


def look(rows, today):
    """-> (due, coming, quiet): lines for the user."""
    due, coming, quiet = [], [], []
    for r in rows:
        if status(r) not in CLOSED:
            _look_at(r, today, due, coming, quiet)
    return tuple([line for _, line in sorted(x)] for x in (due, coming, quiet))



def numbers(rows):
    """-> (applications sent, answers, {source: (sent, answers)})."""
    sent = [r for r in rows if status(r) in SENT or (status(r) == "WITHDRAWN" and answered(r))]
    by, good = Counter(source(r) for r in sent), Counter(source(r) for r in sent if answered(r))
    return len(sent), sum(good.values()), {s: (n, good[s]) for s, n in by.most_common()}


def report(rows: list[dict], today: dt.date) -> str:
    """What is due, what is coming, and how the search is going, as text for the user."""
    if not rows:
        return "PIPELINE.md has no rows yet. Every application and every contact gets one (docs/07 and docs/08)."
    due, coming, quiet = look(rows, today)
    # an interview on Tuesday beats an old application
    first = [x for x in coming if re.search(r"\b(?:interview|phone screen|call|offer|deadline)\b", x, re.I)]
    coming = [x for x in coming if x not in first]
    out = ["FIRST", *(f"- {x}" for x in first), ""] if first else []
    out += [f"TO DO ({today})"] + [f"- {x}" for x in due or ["Nothing is due."]]
    if coming:
        out += ["", "THIS WEEK"] + [f"- {x}" for x in coming]
    if quiet:
        out += ["", "GONE QUIET"] + [f"- {x}" for x in quiet]
    sent, answers, by = numbers(rows)
    out += ["", "HOW IT IS GOING", f"- {sent} applications sent, {answers} led to a call or interview."]
    out += [f"- From {s}: {n} sent, {good} answered" for s, (n, good) in by.items()]
    if sent >= CHECK_AT and answers < CALLS_WANTED:
        out.append(f"- STOP AND LOOK: {sent} applications and fewer than {CALLS_WANTED} calls. Before sending more, check how old the postings "
                   "were, whether they fit the lane and level, and the top third of the resume. Change ONE thing (docs/08).")
    elif sent < CHECK_AT:
        out.append(f"- The first review comes at {CHECK_AT} applications.")
    return "\n".join(out)



def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    ap.add_argument("--file", type=Path)
    a = ap.parse_args(argv)
    file = a.file or paths.data_dir() / "PIPELINE.md"
    if not file.exists():
        sys.exit(f"No {file}. Copy templates/profile/PIPELINE.md there first.")
    print(report(read(file.read_text(encoding="utf-8")), a.today))
    return 0


if __name__ == "__main__":
    sys.exit(main())
