"""One scan from start to finish: find, filter, open, judge, write the digest, remember."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from itertools import zip_longest
from pathlib import Path

from linkedin_jobs import says_remote

from . import insights, network, newer, opinion, rules
from .digest import digest
from .jobs import UTC, absorb, job_key, look_alike, merge_duplicates, norm_company, parse_when, resolve_dates, same_text, text_mark, title_key
from .page import page
from .places import REMOTE_RE, area_of, mark_near
from .report import Report
from .runlog import RunLog
from .settings import Settings
from .sources import SOURCES, Context, SourceError, rank, source_for
from .store import READ_DAYS, Store, sent_note, write_json, write_text

ROUTINE = {"already sent", "already queued", "already applied", "found twice", "too old", "dropped from queue",
           "read before"}
LINKEDIN, LINKEDIN_PACE = "www.linkedin.com", 5.0
NOT_YET = "not opened: the scan's limit was reached"
QUIET_DAYS = 6          # with email.skip_empty, an email still comes at least this often, so silence never means "broken"


def look_back(s: Settings, status: dict, now: dt.datetime, source: str = "") -> int:
    """How many hours back to search. Far back on the first scan, because a job from last week is still open. Further than
    usual when this source could not be read, or the computer was off, for a few days."""
    searched = status.get("searched")
    old = str(status.get("last_scan_utc") or status.get("last_scan") or "").replace(" ", "T")      # versions before 2.0
    last = parse_when(searched.get(source) if isinstance(searched, dict) else old)[0]
    if not last:
        first = max(s.first_scan_days, 30) if source.startswith("watchlist: ") and s.first_scan_days else s.first_scan_days
        return int(max(s.max_age_hours, first * 24))
    if not s.catch_up_days:
        return s.max_age_hours
    since = (now - last).total_seconds() / 3600 + 12
    return int(min(max(s.max_age_hours, since), max(s.max_age_hours, s.catch_up_days * 24)))


def search_mark(s: Settings, old: bool = False) -> str:
    """What is searched for, and where. After a change here the last scan says nothing about what was missed.
    old: as version 2.1 wrote it, without titles and employers, so an update is not taken for a change."""
    asked = [sorted(map(str, x)) for x in (s.keywords, s._list("lane_title_words"), s.linkedin.get("employers") or [])]
    return hashlib.sha1(json.dumps([asked[0] if old else asked, s.searches()], sort_keys=True).encode()).hexdigest()[:10]


def set_pace(client, s: Settings) -> None:
    """LinkedIn refuses fast readers, so 5 seconds is the least."""
    client.host_pace[LINKEDIN] = max(LINKEDIN_PACE, float(s.pace or 0))
    client.language = s.language


def find_jobs(ctx: Context, hours_for=None) -> list[dict]:
    """Ask every source that is set up. One that fails is reported, what it had is kept, and the others still count."""
    jobs = {}
    for source in SOURCES.values():
        if not source.active(ctx.settings):
            continue
        if hours_for:
            ctx.hours = hours_for(source.name)
        try:
            found = source.find(ctx)
        except SourceError as e:
            found = e.jobs
            ctx.report.incomplete.add(source.name)
            kept = f" The {len(found)} jobs it gave before that are in." if found else ""
            ctx.report.problem(f"{source.label}: {e}.{kept}", f"{source.name}: could not be read")
        except Exception as e:
            found = []
            ctx.report.incomplete.add(source.name)
            ctx.report.problem(f"{source.label} failed: {type(e).__name__}: {e}", f"{source.name}: {type(e).__name__}")
        for j in found:
            j["look_back"] = j.get("look_back") or ctx.hours
            absorb(jobs.setdefault(j["id"], j), j)
    return list(jobs.values())


def _unproven(j, s):
    """LinkedIn's "remote" results are mostly not remote, so those wait until the jobs in the right place are opened."""
    if not j.get("maybe_remote") or j.get("in_range") or (s.places and s.places.search(j["location"])):
        return False
    return not REMOTE_RE.search(f"{j['title']} {j['location']}")


def _take_turns(group, s, waited):
    """Sources take turns, and so do new jobs and the ones left from earlier scans. In each row the closest titles are first."""
    rows = {}
    for j in sorted(group, key=lambda j: (_unproven(j, s), rules.closeness(j["title"], s), not j.get("chosen"), j["age_hours"])):
        rows.setdefault((j["source"], j["id"] in waited), []).append(j)
    rows = list(rows.values())
    return [row[i] for i in range(max(map(len, rows), default=0)) for row in rows if i < len(row)]


def _reading_group(j, s):
    """0: a title from the list at a named employer. 1: related work at a named employer. 2: a title from the list. 3: the rest."""
    wanted = bool(s.lane and s.lane.search(j["title"]))
    if wanted and j.get("chosen"):
        return 0
    if rules.related(j, s):
        return 1
    return 2 if wanted else 3


def reading_order(jobs: list[dict], s: Settings, waited: set[str]) -> list[dict]:
    """The most promising first: the employers that the user named take turns with the titles from their list, then the rest,
    the closest titles first. Sources take turns, and so do new jobs and the ones left from earlier scans, so nothing can use up
    the whole budget."""
    groups = [_take_turns([j for j in jobs if _reading_group(j, s) == n], s, waited) for n in range(4)]
    named, wanted, rest = groups[0] + groups[1], groups[2], groups[3]
    both = [j for pair in zip_longest(named, wanted) for j in pair if j]        # a hospital with 200 openings must not use up all the reading time
    return both + rest


def spread(jobs: list[dict], page: int) -> list[dict]:
    """At most half of a list from one employer, as long as others have something too. For the rest the order stays."""
    front, held, seen = [], [], {}
    for j in jobs:
        name = norm_company(j["company"])
        if len(front) < page and seen.get(name, 0) < max(1, page // 2):
            front.append(j)
            seen[name] = seen.get(name, 0) + 1
        else:
            held.append(j)
    return front + held


def one_reason_dominates(counts: dict, total: int, picks: int, wanted: int = 0) -> str | None:
    """A day without picks where one filter threw out at least 80% of the listings means the searches are finding
    the wrong jobs, or that one setting throws out the right ones. Say so, or the digest looks healthy every day.
    wanted: how many of the rejected jobs have a title from the user's list. -> warning or None."""
    if picks or total < 20:
        return None
    why, n = max(((k, v) for k, v in counts.items() if k not in ROUTINE), key=lambda x: x[1], default=(None, 0))
    if not why or n < 0.8 * total:
        return None
    if wanted > n / 2 and why in insights.SETTING:
        return (f"{n} of {total} listings were rejected for one reason ('{why}'), and most of them have a title you want. "
                f"The setting {insights.SETTING[why]} is probably too strict.")
    return (f"{n} of {total} listings were rejected for one reason ('{why}'). The searches are probably finding the "
            "wrong jobs: change keywords, linkedin.searches or linkedin.employers (docs/06-daily-scan.md), not the filters.")


def _job_line(j, batch_id):
    """What every log line about a job begins with."""
    return {"kind": "job", "run": batch_id, "id": j["id"], "title": j["title"], "company": j["company"],
            "location": j["location"], "source": j["source"], "found_by": j.get("found_by", ""), "link": j["link"]}


def _log_details(j, number):
    """What a job's log line says only when there is something to say. number: its number in the list."""
    details = [("why", j["reject"] or j.get("uncertain")), ("also", j.get("also") if j["reject"] else None), ("close", j.get("near_miss")),
               ("skills", j.get("stack_hits")), ("pay", j.get("pay")), ("notes", j.get("concerns"))]
    details += [(k, j.get(k)) for k in ("remote_search", "maybe_remote", "in_range", "country_hint", "extra_loc")]
    details += [("fit", (j.get("fit") or {}).get("fit")), ("number", number), ("no_link", j.get("no_link"))]
    return {key: value for key, value in details if value}


class Scan:
    def __init__(self, settings: Settings, store, client, now=None, dry=False, progress=lambda line: None, people=None, ask_ai=None):
        self.s, self.client, self.dry, self.progress = settings, client, dry, progress
        self.store = Store(store.folder, test_run=True) if dry else store        # a test run sets no damaged file aside
        self.people, self.ask_ai = people or {}, ask_ai     # employer -> who the user knows there (engine/network.py)
        self.now = now or dt.datetime.now(UTC)
        self.day = self.now.astimezone().date()
        self.report, self.counts, self.rows, self.opened, self.quiet = Report(), {}, [], [], False

    def reject(self, j, why):
        """Write down what happened to a listing. why is None for one that passed."""
        if why:
            self.counts[why] = self.counts.get(why, 0) + 1
        j["reject"] = why
        self.rows.append(j)

    # ---------- the steps ----------

    def with_leftovers(self, jobs, changed=False):
        """Add the listings that earlier scans found but did not get to. They don't have to be found again.
        After a changed search only the titles that are still wanted stay, and their place is judged anew."""
        found, self.waited = {j["id"]: j for j in jobs}, set()
        for old in self.store.unread():
            if changed:
                old = {**old, "in_range": False}
                if self.s.lane and not self.s.lane.search(old["title"]):
                    continue
            self.waited.add(old["id"])
            j = found.get(old["id"])
            if j is None:
                jobs.append({**old, "desc": "", "flags": [], "uncertain": None, "reject": None, "look_back": 24 * 90})
            else:
                j.update({k: old[k] for k in ("tries", "waiting_since") if k in old}, look_back=24 * 90)
        return jobs

    def filter_listings(self, jobs, queued):
        """Everything that can be settled without opening the posting. -> the jobs left."""
        seen, left = self.store.seen(), []
        for j in jobs:
            why = rules.early(j, self.s, seen, queued, self.day)
            if why:
                self.reject(j, why)
            else:
                left.append(j)
        firstseen, known, mark = self.store.load(self.store.firstseen_file, {}), self.store.load(self.store.read_file, {}), self.s.fingerprint()
        recent = []
        for j in left:              # age first: an old opening must not swallow a new one with the same title
            resolve_dates(j, self.now, firstseen)
            if rules.too_old(j, self.s):
                self.reject(j, "too old")
            else:
                recent.append(j)
        left, twins = merge_duplicates(recent, rank)
        for j in twins:
            self.reject(j, "found twice")
        out = []
        for j in left:
            resolve_dates(j, self.now, firstseen)       # a twin may have brought the date
            if j["desc"] and not j.get("remote_search") and says_remote(j["title"], j["location"], j["desc"]):
                j["remote_search"] = True       # the place is often only the head office
            before = known.get(j["id"]) or {}
            why = rules.late(j, self.s) or ("read before" if before.get("settings") == mark else None)
            if why:
                self.reject(j, why)
            else:
                out.append(j)
        self.firstseen, self.known, self.mark = firstseen, known, mark
        return out

    def _opening_order(self, jobs):
        """The order of reading_order, with copies of an ad whose text is already here moved to the end."""
        todo = reading_order(jobs, self.s, self.waited)
        texts = {}
        for j in jobs:
            if j["desc"]:
                texts.setdefault(title_key(j), []).append(j)

        def copy_of_one_here(j):
            return not j["desc"] and any(rank(k["source"]) < rank(j["source"]) and look_alike(j, k) for k in texts.get(title_key(j), ()))
        # Another site's copy of an ad whose text is here is read last: most are thrown away, and new jobs need the reading time.
        todo.sort(key=copy_of_one_here)
        return todo

    def _open(self, j, source, ctx, waiting):
        """Read the full posting, unless the limit or the time is used up. waiting: how many listings are in line."""
        near = rules.closeness(j["title"], self.s)
        off_list = near > 1         # a title from the same field may use half of the reading time, any other title a quarter
        share = max(3, self.s.max_reads // 4) * (2 if near == 2 else 1)
        if self.read >= self.s.max_reads or self.client.out_of_time() or (off_list and self.off_list_read >= share):
            j["uncertain"] = NOT_YET
            return
        self.read += 1
        self.off_list_read += off_list
        self.progress(f"Opening posting {self.read} of up to {min(waiting, self.s.max_reads)}: {j['title']}")
        state = source.read(j, ctx)
        j["closed"] = state == "closed"
        if state == "failed":
            j["uncertain"] = "the full posting could not be opened"

    def _judge(self, j, shown):
        """-> why it is left out, or None. shown: the postings that passed so far, to see one that has several numbers."""
        j["mark"] = text_mark(j["desc"])
        why = rules.by_listing(j, self.s) or rules.judge(j, self.s)
        if why is None and j["mark"] and j["source"] == "linkedin":      # the same posting under several numbers
            why = "found twice" if (job_key(j), j["mark"]) in shown else None
            shown.add((job_key(j), j["mark"]))
        return why

    def open_and_judge(self, jobs, ctx):
        """-> (picks, unread). Opens postings until the limit or the time runs out."""
        picks, unread, shown, self.read, self.off_list_read = [], [], set(), 0, 0
        self.client.second_chance(f"https://{LINKEDIN}/")       # reading a few postings can work when searching no longer did
        todo = self._opening_order(jobs)
        for j in todo:
            source = source_for(j["source"])
            try:
                if source and source.needs_reading and not j["desc"]:
                    self._open(j, source, ctx, len(todo))
                why = self._judge(j, shown)
            except Exception as e:      # a posting that breaks a rule is shown, never lost, and never stops the scan
                why, j["uncertain"] = None, f"could not be judged ({type(e).__name__})"
            if j.get("uncertain") and j["uncertain"] != NOT_YET:
                j["tries"] = j.get("tries", 0) + 1
            self.reject(j, why)
            if j["desc"] and not j.get("uncertain"):
                self.opened.append(j)
            if why is None:
                (unread if j.get("uncertain") else picks).append(j)
        return self.compare_copies(picks, unread)

    def compare_copies(self, picks, unread):
        """A copy from another site is often only text once it was opened. -> (picks, unread) without the copies.
        A job that was left out or applied for hides none that passed."""
        left_out = [k for k in self.rows if k["reject"] not in (None, *ROUTINE)]
        dropped = {}        # a pick's id -> why the copy of its ad on another site was left out
        for j in picks:
            for k in left_out:
                if look_alike(j, k) and same_text(j["desc"], k["desc"]):
                    dropped[j["id"]] = k["reject"]
        self._count_copies_once(picks, unread)
        picks = [j for j in picks if not j["reject"]]
        unread = [j for j in unread if not j["reject"]]
        self._flag_look_alikes(picks, unread, dropped)
        return picks, unread

    def _count_copies_once(self, picks, unread):
        """A second copy of the same ad gets "found twice", in its row and in the counts."""
        # What was sent or waits already counts too, but only for two weeks and in the very same town: later or elsewhere it is news.
        have, here = {*self.store.seen()["ids"], *self.queued}, {job_key(j) for j in picks + unread}
        had = [{**p, "reject": "already sent"} for p in self.store.saved_postings(days=14) if p["id"] in have and job_key(p) in here]
        had += [j for j in self.rows if j["reject"] in (None, "already sent", "already queued")]
        had.sort(key=lambda j: (j["reject"] is None, rank(j["source"])))        # what the user has comes first, then the best source
        missed = sorted((j for j in self.rows if j["reject"] and j.get("near_miss")), key=lambda j: rank(j["source"]))
        _, copies = merge_duplicates(had + missed, lambda source: 0)          # the first one stays, and JUST MISSED repeats none
        for j in copies:
            if not j["reject"] or j.get("near_miss"):
                if j["reject"]:
                    self.counts[j["reject"]] -= 1
                j.pop("near_miss", None)
                j["reject"] = "found twice"
                self.counts["found twice"] = self.counts.get("found twice", 0) + 1
        self.counts = {why: n for why, n in self.counts.items() if n}

    def _flag_look_alikes(self, picks, unread, dropped):
        """Tell the user when another site may carry the same job."""
        for j in unread:        # one that would not open is listed by its link, so it needs the word here
            if any(look_alike(j, k) and rank(k["source"]) < rank(j["source"]) for k in self.rows):
                j["concerns"] = ["(it may be the same job as one on another site)"]
        for j in picks:
            if any(look_alike(j, k) and rank(k["source"]) <= rank(j["source"]) for k in picks + unread):
                j["flags"].append("Another site has a job like this one. It may be the same, so check before you apply to both.")
            if j["id"] in dropped:
                j["flags"].append(f"Another site's copy of this ad was left out ({dropped[j['id']]}). Check that before you apply.")

    def annotate(self, picks, history):
        """What the user would want to know about a pick, from what they told us and from earlier scans."""
        applied = {f"{company}|{title}": "" for company, title, ref in self.s.applied if ref is not None}
        applied.update({title_key(x): f" on {x['at'][:10]}" for x in history if x["kind"] == "answer" and x["answer"] == "applied"})
        for j in picks:
            j["queued_at"] = self.now.isoformat()
            j["knows"] = network.note(j, self.people)
            before = insights.listed_before(j, history, self.now)
            if before:
                j["flags"].append(f"Listed before, on {before}. Ask why it is open again.")
            if title_key(j) in applied:
                j["flags"].append(f"You applied to a job with this title here{applied[title_key(j)]}. Check that this is another opening.")
        if self.s.local_ai_on and picks:
            opinion.add(picks, self.s.local_ai, self.store.folder.parent, self.report, self.progress, self.client.clock, self.ask_ai)
        return sorted(picks, key=self.appeal)

    def appeal(self, j):
        """What goes first in the digest: what the user's own AI likes, a title from their list, an employer they named, the title they typed,
        nothing against it, someone they know, a permanent job, their own town, the most matching skills, the newest."""
        near = rules.closeness(j["title"], self.s)
        return (opinion.rank(j), near > 1, not j.get("chosen"), near, len(j.get("concerns", [])), not network.note(j, self.people),
                bool(j.get("temporary")),
                bool(self.s.places and not self.s.places.search(j["location"])), -len(j.get("stack_hits", [])), j["age_hours"])

    def queue_left(self, moved=False):
        """Picks that were not emailed yet, judged again: the settings may have changed. moved: the user searches around another place now.
        -> (outbox, jobs still good)."""
        box, sent = self.store.outbox(self.now, self.s.outbox_days), self.store.seen()["ids"]
        waiting = [{**j, "in_range": False} if moved else j for j in box["jobs"] if j["id"] not in sent]
        texts = {p["id"]: p["desc"] for p in self.store.saved_postings()} if waiting else {}
        carried = [j for j in waiting if not rules.recheck_queued(j, self.s, texts.get(j["id"], ""))]
        if len(waiting) > len(carried):
            self.counts["dropped from queue"] = len(waiting) - len(carried)
        return box, carried

    def _report_trouble(self, status):
        """What is wrong before the scan even starts: the settings, and the last run."""
        for p in self.s.problems:
            self.report.problem(p, "a setting has a wrong value")
        if not self.s.has_sources():
            self.report.problem("There is nothing to search. Fill in keywords and linkedin.searches, a watchlist, or job_alerts "
                                "(run --check-config).", "nothing to search")
        failed = status.get("last_failure")
        if failed:
            self.report.problem(f"The scan or email of {failed['at']} failed ({failed['reason']}). Any picks it had are in this one.",
                                "the last run failed")

    def _find(self, ctx, status):
        """Ask the sources, and add what earlier scans left. -> (jobs, {source: hours it looked back}, has the search changed)."""
        s, windows = self.s, {}
        marks = status.get("searched_for") if isinstance(status.get("searched_for"), dict) else {}
        same = (None, search_mark(s), search_mark(s, old=True))

        def other(name):        # the last good answer of this source was about something else
            return marks.get(name) not in same

        def window(name):
            return windows.setdefault(name, look_back(s, {} if other(name) else status, self.now, name))

        changed = any(map(other, marks))
        ctx.window = window
        jobs = self.with_leftovers(find_jobs(ctx, ctx.window), changed)
        mark_near(jobs, s, ctx.lookups.setdefault("near", {}))
        for j in jobs:
            j["chosen"] = bool(j.get("chosen") or norm_company(j["company"]) in s.named)
        return jobs, windows, changed

    def _warn_if_lopsided(self, total, picks):
        top = max((w for w in self.counts if w not in ROUTINE), key=self.counts.get, default=None)
        wanted = sum(bool(self.s.lane and self.s.lane.search(j["title"])) for j in self.rows if j["reject"] == top)
        lopsided = one_reason_dominates(self.counts, total, picks, wanted)
        if lopsided:
            self.report.problem(lopsided, "one filter rejects nearly everything")

    def _write_list(self, body):
        """The list as text and as a page, and every listing with its reason. -> (file name without ending, path of the text)."""
        name = f"preview-{self.day}" if self.dry else f"{self.day}"
        path = self.store.out / f"{name}.txt"
        self.store.keep_earlier(name)
        write_text(path, body)
        write_text(path.with_suffix(".html"), page(body))
        write_json(self.store.out / f"{name}.json", [{k: v for k, v in j.items() if k != "desc"} for j in self.rows])
        return name, path

    def run(self) -> tuple[str, str, Path]:
        """-> (digest text, batch id, digest path)."""
        s, store, status, started = self.s, self.store, self.store.status(), self.client.clock()
        set_pace(self.client, s)
        self._report_trouble(status)
        lookups = store.load(store.lookups_file, {})
        box, carried = self.queue_left(moved=(lookups.get("near") or {}).get("area") not in (None, area_of(s)))
        ctx = Context(s, self.client, self.report, self.now, None, lookups, self.progress)
        ctx.alerts_folder = store.alerts
        jobs, windows, changed = self._find(ctx, status)
        ours = [h for name, h in windows.items() if name != "watchlist"]
        self.hours, self.first = max(ours, default=s.max_age_hours), not status.get("last_scan")
        queued = {"ids": {j["id"] for j in carried}, "keys": {job_key(j): sent_note(j, self.day) for j in carried}}
        self.queued = queued["ids"]
        picks, unread = self.open_and_judge(self.filter_listings(jobs, queued), ctx)
        history = RunLog(store.log, s.log_days).lines(90, self.now)
        picks = self.annotate(picks, history)

        self.report.finish()
        self._warn_if_lopsided(len(jobs), len(picks) + len(carried))
        queue = spread(carried + picks, s.max_picks)            # earlier unsent jobs go first
        batch, batch_id = queue[:s.max_picks], self.now.strftime("%Y%m%d-%H%M%S")
        near = [j for j in self.rows if j.get("near_miss") and j["reject"]]
        tips = insights.weekly(history, store, s, self.now)
        update = newer.check(self.client, status, self.day) if s.check_updates and not self.dry else status.get("update")
        often = insights.near_titles(self.rows, s) if len(queue) < 5 else []
        for name in sorted(store.broken or ()):
            self.report.problem(f"{name} is broken, so this test run read it as empty. The file stays as it is.", "a broken file in a test run")
        body = digest(self.day.isoformat(), batch_id, batch, near, unread, self.counts, len(jobs), self.report, s, queue[len(batch):],
                      self.hours, tips, first=self.first, expired=box["expired"], update=newer.line(update), changed=changed,
                      often=often, dry=self.dry)
        self.quiet = s.skip_empty and not (batch or near or self.report.problems or tips or self.first) and self.emailed_lately(status)
        name, path = self._write_list(body)
        opened_picks = [j for j in self.opened if j["reject"] is None]
        if self.dry:
            store.save_preview(name, self.opened, opened_picks)      # --try works with them, and an AI reads the ads it recommends
        else:
            # An empty answer can be a bad moment at LinkedIn. Written down, it would never be asked again.
            write_json(store.lookups_file, {k: v for k, v in lookups.items() if v})
            store.save_postings(self.opened, self.day)
            store.save_picks(opened_picks, self.day)
            store.clean_out(self.day)
            store.save_outbox(queue, {**box["batches"], batch_id: [j["id"] for j in batch]})
            self.remember(unread, len(jobs), batch, batch_id, status, self.client.clock() - started, windows)
            store.update_status(update=update, near_titles=often)
            if tips:
                store.update_status(last_advice=self.day.isoformat())
        return body, batch_id, path

    def emailed_lately(self, status):
        last = str((status.get("last_delivery") or {}).get("at") or "")[:10]
        return last > (self.day - dt.timedelta(days=QUIET_DAYS)).isoformat()

    # ---------- memory and log ----------

    def remember(self, unread, total, batch, batch_id, status, seconds, windows):
        store, day = self.store, self.day
        for j in self.opened:
            if j["reject"]:
                self.known[j["id"]] = {"why": j["reject"], "on": day.isoformat(), "settings": self.mark}
        oldest = (day - dt.timedelta(days=READ_DAYS)).isoformat()
        write_json(store.read_file, {k: v for k, v in self.known.items() if v.get("on", "") >= oldest})
        cutoff = (self.now - dt.timedelta(days=90)).isoformat()
        write_json(store.firstseen_file, {k: v for k, v in self.firstseen.items() if v >= cutoff})
        store.save_unread([j for j in unread if getattr(source_for(j["source"]), "needs_reading", False)], self.now)
        rules_now = {k: v for k, v in self.s.raw.items() if k != "email" and not k.startswith("_")}
        log = RunLog(store.log, self.s.log_days)
        log.add(self.log_lines(total, batch, batch_id, status.get("settings"), rules_now, seconds), self.now)
        log.prune(self.now)
        before = status.get("searched") if isinstance(status.get("searched"), dict) else {}
        complete = [n for n in windows if n not in self.report.incomplete]
        store.update_status(last_scan=self.now.astimezone().strftime("%Y-%m-%d %H:%M"), last_scan_utc=self.now.isoformat(),
                            picks=len(batch), total=total, health=list(self.report.problems), last_batch=batch_id,
                            unread=len(unread), settings=rules_now,
                            searched_for={**(status.get("searched_for") or {}), **dict.fromkeys(complete, search_mark(self.s))},
                            searched={**before, **dict.fromkeys(complete, self.now.isoformat())})

    def log_lines(self, total, batch, batch_id, old_rules, new_rules, seconds):
        if isinstance(old_rules, dict):
            names = {*old_rules, *new_rules}
            changed = {k: [old_rules.get(k), new_rules.get(k)] for k in names if old_rules.get(k) != new_rules.get(k)}
            if changed:
                yield {"kind": "settings", "changed": json.loads(json.dumps(changed))}
        yield {"kind": "run", "run": batch_id, "minutes": round(seconds / 60, 1), "hours_back": self.hours, "listings": total,
               "opened": self.read, "picks": len(batch), "requests": self.client.requests, "refused": self.client.refusals,
               "rejected": dict(self.counts), "sources": self.report.sources, "problems": list(self.report.problems),
               "codes": list(self.report.codes)}
        passed = [str(j.get("found_by", "")).split(" + ") for j in self.rows if j["reject"] is None and not j.get("uncertain")]
        for search in self.report.searches:
            yield {"kind": "search", "run": batch_id, **search, "picks": sum(search["search"] in by for by in passed),
                   "only": sum(by == [search["search"]] for by in passed)}
        number = {j["id"]: n for n, j in enumerate(batch, 1)}
        for j in self.rows:
            if j["reject"] in ROUTINE:
                continue
            result = "unread" if j.get("uncertain") else "rejected" if j["reject"] else "picked"
            yield {**_job_line(j, batch_id), "result": result, **_log_details(j, number.get(j["id"]))}
        for j in batch:     # carried over from an earlier day: it needs its number in today's email
            if "reject" not in j or j not in self.rows:
                line = {**_job_line(j, batch_id), "result": "picked", "again": True, "number": number[j["id"]]}
                for key, value in (("no_link", j.get("no_link")), ("notes", j.get("concerns"))):
                    if value:
                        line[key] = value
                yield line
