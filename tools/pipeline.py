"""What is due today, and how the search is going. Reads <data folder>/PIPELINE.md and changes nothing.

  <python> tools/pipeline.py                      # today
  <python> tools/pipeline.py --today 2027-02-15   # as if it were that day
  <python> tools/pipeline.py --file other.md

It follows the rules in docs/08-outreach.md: a date in "Next step" is the day to act, an application without one is
looked at after 10 working days, and 15 applications with fewer than 2 calls means stop and look first."""
import argparse
import datetime as dt
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
SENT = ("APPLIED", "INTERVIEW", "OFFER", "REJECTED", "NO REPLY", "CALL")
ANSWERED = ("INTERVIEW", "OFFER", "CALL")
CLOSED = ("REJECTED", "NO REPLY", "WITHDRAWN", "CLOSED", "DECLINED", "SKIP")
WAIT_DAYS, CHECK_AT, CALLS_WANTED = 10, 15, 2


def dates_in(text):
    out = []
    for y, m, d in DATE.findall(text or ""):
        try:
            out.append(dt.date(int(y), int(m), int(d)))
        except ValueError:
            continue
    return out


def working_days(start, end):
    """Weekdays after start, up to and including end."""
    return sum((start + dt.timedelta(days=i)).weekday() < 5 for i in range(1, (end - start).days + 1))


def read(text):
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
    if re.search(r"\bafter (?:\w+ ){0,2}(?:interview|phone screen|call|offer)", row.get("status", ""), re.I):
        return True
    return status(row) in ANSWERED or bool(re.search(r"\b(?:interview|phone screen|call|offer)", row.get("status", ""), re.I)
                                           and not re.search(r"\b(?:no|without|before(?: the| an| a)?) (?:interview|call|phone|offer)", row.get("status", ""), re.I))


def source(row):
    m = re.search(r"source:\s*([^.|;]+)", row.get("sent", ""), re.I)
    return m.group(1).strip().lower() if m else "not recorded"


def look(rows, today):
    """-> (due, coming, quiet): lines for the user."""
    due, coming, quiet = [], [], []
    for r in rows:
        if status(r) in CLOSED:
            continue
        name = f"{r.get('company', '?')}, {r.get('role / req', '?')} ({status(r).lower()})"
        step, when = r.get("next step", ""), dates_in(r.get("next step", ""))
        began = (dates_in(r.get("date", "")) or [None])[0]
        if when:
            day = min((d for d in when if d >= today), default=max(when))
            if day < today:
                due.append((day, f"{name}: was due {day}. {step}"))
            elif day == today:
                due.append((day, f"{name}: today. {step}"))
            elif (day - today).days <= 7:
                coming.append((day, f"{day} {name}: {step}"))
        elif status(r) == "APPLIED" and began and working_days(began, today) >= WAIT_DAYS:
            quiet.append((began, f"{name}: {working_days(began, today)} working days without news. Follow up once if there is a named "
                                 "contact, else mark it NO REPLY."))
        elif status(r).startswith("SUBMITTED"):
            due.append((began or today, f"{name}: find out whether it really went out (docs/07). {step}".strip()))
        elif status(r) in ("READY", "PAY CHECK", "RATE-FIRST", "OUTREACH"):
            due.append((began or today, f"{name}: {step or 'decide the next step'}"))
    return tuple([line for _, line in sorted(x)] for x in (due, coming, quiet))


def numbers(rows):
    """-> (applications sent, answers, {source: (sent, answers)})."""
    sent = [r for r in rows if status(r) in SENT or (status(r) == "WITHDRAWN" and answered(r))]
    by, good = Counter(source(r) for r in sent), Counter(source(r) for r in sent if answered(r))
    return len(sent), sum(good.values()), {s: (n, good[s]) for s, n in by.most_common()}


def report(rows, today):
    if not rows:
        return "PIPELINE.md has no rows yet. Every application and every contact gets one (docs/07 and docs/08)."
    due, coming, quiet = look(rows, today)
    first = [x for x in coming if re.search(r"\b(?:interview|phone screen|call|offer|deadline)\b", x, re.I)]       # an interview on Tuesday beats an old application
    coming = [x for x in coming if x not in first]
    out = ["FIRST", *(f"- {x}" for x in first), ""] if first else []
    out += [f"TO DO ({today})"] + [f"- {x}" for x in due or ["Nothing is due."]]
    out += ["", "THIS WEEK"] + [f"- {x}" for x in coming] if coming else []
    out += ["", "GONE QUIET"] + [f"- {x}" for x in quiet] if quiet else []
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
