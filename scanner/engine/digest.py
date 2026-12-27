"""The daily email, as plain text."""
from __future__ import annotations

from .occupations import roles
from .rules import related

SHOWN_UNREAD, SHOWN_WAITING, SHOWN_NAMED = 10, 20, 15


def _pick(n, j, s, today):
    flags = [*j.get("concerns", []), *j.get("flags", [])]
    if s.flag_companies and s.flag_companies.search(j["company"]):
        flags.append("Check first: on your flag list.")
    if s.agencies and s.agencies.search(j["company"]):
        flags.append("A staffing agency: ask who the employer is and what it pays before you send a resume.")
    known = [f"Good news: {j['knows']}"] if j.get("knows") else []
    if j.get("fit"):
        f = j["fit"]
        known.append(f"Your local AI: {f['fit']}. {f['why']}" + (f' ("{f["quote"]}")' if f["checked"] else " (not backed by the posting's own words)"))
    fresh = ", ".join(x for x in (j.get("ago"), j.get("applicants")) if x)
    fresh = f" ({fresh})" if fresh else ""
    carried = f"  [carried over from {j['queued_at'][:10]}]" if j.get("queued_at", today)[:10] < today else ""
    return [f"{n}. {j['title']} - {j['company']}{carried}",
            f"Where: {j['location']}" + (" (remote)" if j.get("remote_search") and "remote" not in j["location"].lower() else ""),
            f"Posted: {j['posted']}{fresh}  (source: {j['source']})",
            "Pay: " + (j.get("pay") or (f"the ad says {j['salary_box'][:80]}" if j.get("salary_box") else "none found in the ad, so ask first")),
            "Type: " + "; ".join([j.get("type") or "unknown"] + ([f"level: {j['seniority']}"] if j.get("seniority") not in (None, "", "Not Applicable") else [])),
            *([f"Matches: {', '.join(j['stack_hits'][:8])}"] if j.get("stack_hits") else []),
            *([f"Asks for: {' | '.join(j['asks'])}"] if j.get("asks") else []),
            f"Link: {j['link']}", *known, *(f"Flag: {f}" for f in flags), ""]


def _more_at_named(near, s):
    """What else is open at the employers that the user named, the closest to their own titles first."""
    rest = [j for j in near if j.get("chosen") and j["reject"] == "title not on your list" and (j["gap"] <= 1 or related(j, s))] if s.near_misses else []
    rest.sort(key=lambda j: (not roles(j["title"]) & s.roles, not related(j, s), j["gap"], j["age_hours"]))      # for an office assistant, the assistants first
    return [f"MORE AT THE EMPLOYERS YOU NAMED ({len(rest)}, with another title than yours):", *_some(rest, SHOWN_NAMED), ""] if rest else []


def _close(near, picks, limit):
    """The jobs that just missed. On a day without picks, show more of them."""
    near = sorted((j for j in near if j.get("gap", 9) <= (1 if picks else 2)), key=lambda j: (not j.get("chosen"), j["gap"], j["age_hours"]))
    near = near[:limit if picks else max(limit, 5) if limit else 0]
    if not near:
        return []
    lines = ["JUST MISSED (one of your settings kept these out. Want jobs like one of them? Say so, and the setting can change):"]
    for j in near:
        lines += [f"- {j['title']} - {j['company']} ({j['location'] or 'location unknown'}): {j['near_miss']}", f"  {j['link']}"]
    return [*lines, ""]


def _line(j):
    return f"- {j['title']} - {j['company']} ({j['location'] or 'location unknown'}): {j['link']}"


def _some(jobs, most):
    return [_line(j) + (f"  [{j['uncertain']}]" if j.get("uncertain") else "") for j in jobs[:most]] + ([f"- ...and {len(jobs) - most} more"] if len(jobs) > most else [])


def _unread(jobs, s):
    """Postings that would not open (shown once), and how many are still waiting for their turn."""
    wanted = lambda j: not s.lane or s.lane.search(j["title"])
    failed = [j for j in jobs if j.get("tries") == 1 and wanted(j)]
    later = [j for j in jobs if not j.get("tries")]
    lines = []
    if failed:
        lines += ["COULD NOT CHECK (not rejected: the posting would not open. The next scan tries again, or follow the link):",
                  *_some(failed, SHOWN_UNREAD), ""]
    if later:
        good = sum(bool(wanted(j)) for j in later) if s.lane else 0
        lines += [f"{len(later)} more listings are waiting to be opened" + (f", {good} with a title from your list" if good else "") +
                  ". The next scans do that, the best titles first.", ""]
    return lines


def _waiting(jobs, s):
    if not jobs:
        return []
    return [f"ALSO A MATCH ({len(jobs)}, in full in the next emails. max_picks decides how many come at a time):", *_some(jobs, SHOWN_WAITING), ""]


def digest(day, batch_id, picks, near, unread, counts, total, report, s, waiting=(), hours=None, tips=(), first=False, expired=0, update="", changed=False):
    lines = []
    if report.problems:
        lines += ["SCAN PROBLEMS (fix these, the results below may be incomplete):", *(f"- {p}" for p in report.problems), ""]
    if update:
        lines += [update, ""]
    lines += [f"Job scan {day}: {len(picks)} pick{'' if len(picks) == 1 else 's'}.", ""]
    if hours and hours > s.max_age_hours + 12:
        lines += [f"{'This is the first scan' if first else 'You changed what you look for' if changed else 'Some of your sources were not read for a while'}, so this one looked back "
                  f"{hours / 24:.0f} days.", ""]
    if picks:
        lines += ["Each pick is a first match on your settings. Read the full posting before you act.", ""]
    elif total == 0 and report.problems:
        lines += ["NO RESULTS BECAUSE THE SOURCES FAILED (see the problems above). This does not mean nothing was posted.", ""]
    else:
        lines += [f"Nothing new cleared every filter today ({total} listings checked).", ""]
    if expired:
        lines += [f"{expired} earlier match{'' if expired == 1 else 'es'} waited {s.outbox_days:g} days for a turn and "
                  f"{'was' if expired == 1 else 'were'} dropped. A higher max_picks shows more a day.", ""]
    for n, j in enumerate(picks, 1):
        lines += _pick(n, j, s, day)
    lines += _waiting(list(waiting), s)
    named = _more_at_named(near, s)
    lines += named + _close([j for j in near if not (named and j.get("chosen") and j["reject"] == "title not on your list")], picks, s.near_misses)
    lines += _unread(unread, s)
    if picks:
        lines += ["What do you think? For example: \"1 yes, 2 no, too junior\". Tell your assistant, or the start script when it asks. Your answers "
                  "make the next lists better.", ""]
    if tips:
        lines += ["ONCE A WEEK: WHAT WOULD MAKE THIS LIST BETTER", *(f"- {t}" for t in tips), ""]
    why = ", ".join(f"{n} {reason}" for reason, n in sorted(counts.items(), key=lambda x: -x[1]))
    places = [f"{name} {row['received']}" for name, row in sorted(report.sources.items(), key=lambda x: -x[1]["received"])]
    if places:
        lines.append(f"Looked at: {', '.join(places[:12])}" + (f" and {len(places) - 12} more places." if len(places) > 12 else "."))
    return "\n".join([*lines, f"{total} listings checked; rejected: {why or 'none'}.", f"Batch: {batch_id}"])
