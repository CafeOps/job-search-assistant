"""Everything the scan remembers between runs, in <data folder>/scan/. Every write goes to a temporary file first,
so a crash never leaves half a file.
A broken file is set aside as <name>.broken-<time>, and starts empty. A test run reads it as empty and leaves it where it is.

  out/YYYY-MM-DD.txt     the digest that gets emailed (contains "Batch: <id>"). After a second scan that day the first one is in
                         out/YYYY-MM-DD-HHMMSS.txt
  out/YYYY-MM-DD.html    the same words as a page, with links to click
  out/YYYY-MM-DD.json    every listing of that run with its reject reason (30 days)
  out/YYYY-MM-DD.log     the messages of a daily run (30 days)
  out/preview-<date>.*   what --dry shows, never emailed. .ads.txt has the full text of its picks, .jsonl.gz the opened postings for
                         --try. These two and .json are kept 30 days. A dry run writes nothing else
  outbox.json            picks not yet confirmed as sent, and the batch ids handed to the mail step
  seen.json              picks already sent: ids for good, employer|title|city for 60 days
  firstseen.json         when a posting with no date was first seen
  read.json              postings already opened and rejected, so they aren't opened again
  unread.json            postings that were found but not opened yet. The next scans open them
  lookups.json           LinkedIn's numbers for places and employers
  status.json            last scan, last delivery, problems
  log/YYYY-MM.jsonl      the run log (engine/runlog.py)
  postings/*.jsonl.gz    the postings that were opened, for --try (30 days)
  picks/*.txt            the full text of every pick, kept for interview preparation: job pages disappear
  alerts/                job alert emails saved as files, if the user saves them there
  run.lock               exists only while a scan is running, and names its owner"""
from __future__ import annotations

import contextlib
import datetime as dt
import errno
import gzip
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None        # on Windows, where nobody can delete a file that a program has open

from linkedin_jobs import marked

from .digest import _address
from .jobs import job_key
from .rules import KEY_DAYS

UTC = dt.timezone.utc
LOCK_STALE_HOURS = 3
POSTING_DAYS = 30
READ_DAYS = 30


class Busy(Exception):
    """Another scan is running, or another program holds one of its files."""


class NotNoted(Exception):
    """Files that belong together could not all be written. The words say what did and what didn't happen."""


def patiently(action):
    """Try again: on Windows, OneDrive and virus scanners hold a file for a moment."""
    for wait in (0.1, 0.3, 0.6, 1.0):
        try:
            return action()
        except PermissionError:
            time.sleep(wait)
    return action()


def load(path, default, broken=None):
    """-> the file's content, or default when there is no file. One that can't be read is never taken for an empty one:
    the next write would wipe what it remembers. broken: a set, for a test run, which writes none of these files. A damaged
    one is then read as empty, stays where it is, and its name goes into the set."""
    path = Path(path)
    try:
        value = json.loads(patiently(lambda: path.read_text(encoding="utf-8-sig")))
        if isinstance(value, type(default)):
            return value
    except FileNotFoundError:
        return default
    except OSError as e:
        raise Busy(f"{path} can't be read ({e.strerror}). Try again in a minute.") from None
    except ValueError:
        pass
    if broken is not None:
        broken.add(path.name)
        return default
    kept = path.with_name(f"{path.name}.broken-{dt.datetime.now():%Y%m%d-%H%M%S}")
    try:
        patiently(lambda: os.replace(path, kept))
    except OSError as e:
        raise Busy(f"{path} is broken and can't be set aside ({e.strerror}). Try again in a minute.") from None
    print(f"{path.name} is broken, so it starts empty. The broken one is kept as {kept}", file=sys.stderr)
    return default


def write_text(path, body):
    write_bytes(path, body.replace("\n", os.linesep).encode("utf-8"))


def write_bytes(path, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())        # or a power cut can leave the new file empty
        patiently(lambda: os.replace(tmp, path))
    except OSError:
        with contextlib.suppress(OSError):      # half a file takes room on a full disk
            tmp.unlink()
        raise


def disk_is_full(error):
    return isinstance(error, OSError) and error.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC))


def why_not(error):
    """Why a file could not be written, and what the user can do."""
    if disk_is_full(error):
        return "The disk is full. Make some room, and try again."
    return "Is one of your files open in another program, like Excel? Close it there, and try again."


def put_back(path, before):
    """before: what was in the file, or None when there was none. -> True when it is like that again"""
    try:
        now = path.read_bytes() if path.exists() else None
        if now == before:
            return True
        if before is None:
            patiently(path.unlink)
        elif now is not None and now.startswith(before):
            patiently(lambda: os.truncate(path, len(before)))       # only the new end goes, which needs no room on a full disk
        else:
            write_bytes(path, before)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def together(*files):
    """For steps that change several files that belong together. When one step fails, what was there before is put back.
    Raises NotNoted then, with a sentence for the user."""
    before = {}
    try:
        for file in files:
            before[file] = patiently(file.read_bytes) if file.exists() else None
        yield
    except BaseException as e:
        changed = [file.name for file, was in before.items() if not put_back(file, was)]
        if changed:
            why = why_not(e) if isinstance(e, OSError) else "Try again."
            raise NotNoted(f"This was noted only in part. Changed already: {', '.join(changed)}. {why} Doing it again puts it right.") from e
        if isinstance(e, OSError):
            raise NotNoted(f"Nothing was noted, and nothing has changed. {why_not(e)}") from e
        raise


def write_json(path, obj):
    write_text(path, json.dumps(obj, indent=1))


def sent_note(j, day):
    """What is remembered about a job that was sent or is waiting: 'day|source|text mark' (rules.same_opening reads it)."""
    return f"{day}|{j['source']}|{j.get('mark') or ''}"


def ad_text(j):
    """A saved ad as text. Its title, employer, place, pay and link are a stranger's words too."""
    link = _address(j) or "(no public address)"
    return "\n".join(marked(j["desc"], j["title"], j["company"], j["location"], f"Pay: {j.get('pay', 'not posted')}", link))


def add_postings(file, jobs):
    file.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(file, "at", encoding="utf-8") as f:
        for j in jobs:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")


def day_of(file):
    """'2027-02-10.jsonl.gz' or 'preview-2027-02-10-070000.jsonl.gz' -> '2027-02-10'."""
    return file.name.replace("preview-", "")[:10]


class Store:
    def __init__(self, folder, test_run=False):
        self.folder = f = Path(folder)
        self.broken = set() if test_run else None       # see load()
        self.out, self.log, self.postings, self.alerts, self.picks = (f / x for x in ("out", "log", "postings", "alerts", "picks"))
        self.seen_file, self.outbox_file, self.status_file = f / "seen.json", f / "outbox.json", f / "status.json"
        self.firstseen_file, self.read_file, self.lookups_file = f / "firstseen.json", f / "read.json", f / "lookups.json"
        self.unread_file, self.lock_file = f / "unread.json", f / "run.lock"
        self.held = None        # the open lock file and its mark, while this store has the lock

    def load(self, path, default):
        return load(path, default, self.broken)

    def keep_earlier(self, name):
        """A second scan on one day must not wipe the first list: its jobs count as shown, so they would never come back."""
        for kind in (".txt", ".html", ".json", ".ads.txt", ".jsonl.gz"):
            f = self.out / f"{name}{kind}"
            if f.exists():
                os.replace(f, f.with_name(f"{name}-{dt.datetime.fromtimestamp(f.stat().st_mtime):%H%M%S}{kind}"))

    @contextlib.contextmanager
    def lock(self):
        """One program at a time. The file names its owner with a random mark, and only the owner takes it away again."""
        self.folder.mkdir(parents=True, exist_ok=True)

        def make():
            return os.open(self.lock_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY)

        try:
            try:
                fd = make()
            except FileExistsError:
                if not self.clear_old_lock():
                    raise
                fd = make()
        except FileExistsError:
            raise Busy(f"Another scan is running (lock file {self.lock_file}). Try again later.") from None
        self.held = fd, secrets.token_hex(8)
        try:
            if fcntl:
                with contextlib.suppress(OSError):      # some network folders can't do this
                    fcntl.flock(fd, fcntl.LOCK_EX)
            os.write(fd, f"{os.getpid()} {dt.datetime.now(UTC).isoformat()} {self.held[1]}".encode())
            yield
        finally:
            self.unlock()

    def unlock(self):
        """Take away the lock file that this store made, and no other one."""
        held, self.held = self.held, None
        if not held:
            return
        fd, mark = held
        ours = os.fstat(fd).st_size == 0        # the disk was full before the mark was in it
        os.close(fd)                            # first, or Windows keeps the file
        with contextlib.suppress(FileNotFoundError):
            if ours or patiently(self.lock_file.read_text).endswith(mark):
                patiently(self.lock_file.unlink)

    def clear_old_lock(self):
        """Take away the lock of a program that crashed. -> True when the way is free. One that still runs has the file open, also when
        the computer slept for hours. Then Windows doesn't delete it, and elsewhere flock() says so."""
        try:
            with open(self.lock_file, "r+b") as f:
                if (time.time() - os.fstat(f.fileno()).st_mtime) / 3600 < LOCK_STALE_HOURS and not self.killed():
                    return False
                if fcntl:
                    with contextlib.suppress(OSError):          # some network folders can't do this
                        try:
                            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except BlockingIOError:
                            return False
                    if os.path.samestat(os.fstat(f.fileno()), os.stat(self.lock_file)):     # or somebody else was faster
                        self.lock_file.unlink()
            if not fcntl:
                self.lock_file.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def killed(self):
        """The scan that made the lock file is gone without a goodbye. launchd ends one like that when the schedule changes. Not on Windows:
        there os.kill is no question, it ends the program."""
        try:
            if os.name != "nt":
                os.kill(int(self.lock_file.read_text().split()[0]), 0)
        except ProcessLookupError:
            return True
        except (OSError, ValueError, IndexError):
            pass
        return False

    # ---------- what was sent, and what is waiting ----------

    def seen(self):
        seen, today = self.load(self.seen_file, {}), dt.date.today().isoformat()
        ids, keys = seen.get("ids", {}), seen.get("keys", {})
        return {"ids": dict.fromkeys(ids, today) if isinstance(ids, list) else ids,       # the oldest format had lists
                "keys": dict.fromkeys(keys, today) if isinstance(keys, list) else keys}

    def outbox(self, now=None, days=None):
        ob = self.load(self.outbox_file, {})
        jobs, cutoff = ob.get("jobs") or [], ""
        if now is not None and days:
            cutoff = (now - dt.timedelta(days=days)).isoformat()
        fresh = [j for j in jobs if j.get("queued_at", cutoff) >= cutoff]
        return {"jobs": fresh, "batches": ob.get("batches") or {}, "expired": len(jobs) - len(fresh)}

    def save_outbox(self, queue, batches):
        slim = [{k: v for k, v in j.items() if k != "desc"} for j in queue]
        write_json(self.outbox_file, {"jobs": slim, "batches": dict(sorted(batches.items())[-10:])})

    def status(self):
        return self.load(self.status_file, {})

    def update_status(self, **changes):
        write_json(self.status_file, {**self.status(), **changes})

    def mark_sent(self, batch_id, now=None):
        """The email with this batch went out: move exactly its jobs from the outbox to seen. -> (ok, message)."""
        now = now or dt.datetime.now(UTC)
        ob, today = self.outbox(), now.astimezone().date()
        if batch_id not in ob["batches"]:
            if (self.status().get("last_delivery") or {}).get("batch") == batch_id:
                return True, f"Batch {batch_id} was already acknowledged."
            return False, f"Unknown batch {batch_id}. Nothing was marked as sent."
        ids = set(ob["batches"].pop(batch_id))
        seen = self.seen()
        sent = [j for j in ob["jobs"] if j["id"] in ids]
        for j in sent:
            seen["ids"][j["id"]] = today.isoformat()
            seen["keys"][job_key(j)] = sent_note(j, today)
        cutoff = (today - dt.timedelta(days=KEY_DAYS)).isoformat()
        seen["keys"] = {k: v for k, v in seen["keys"].items() if v >= cutoff}
        self.status()       # a held status.json has to stop it before anything is written
        write_json(self.seen_file, seen)        # seen first: a crash here only leaves a harmless copy in the outbox
        left = [j for j in ob["jobs"] if j["id"] not in ids]
        waiting = {j["id"] for j in left}
        self.save_outbox(left, {b: x for b, x in ob["batches"].items() if waiting & set(x)})
        self.update_status(last_delivery={"batch": batch_id, "at": now.astimezone().strftime("%Y-%m-%d %H:%M"),
                                          "count": len(sent)}, last_failure=None)
        return True, f"Marked {len(sent)} picks as sent (batch {batch_id}); {len(left)} still queued."

    def mark_latest(self, now=None):
        """Digest-only mode: the user has read the newest digest."""
        newest = max(self.outbox()["batches"], default="")
        if not newest or newest <= (self.status().get("last_delivery") or {}).get("batch", ""):
            return True, "No unacknowledged batch. Nothing to do."
        return self.mark_sent(newest, now)

    def mark_failed(self, batch_id, reason):
        self.update_status(last_failure={"batch": batch_id, "reason": reason[:300],
                                         "at": dt.datetime.now().strftime("%Y-%m-%d %H:%M")})

    # ---------- postings that still have to be opened ----------

    def unread(self):
        return [j for j in self.load(self.unread_file, []) if isinstance(j, dict) and j.get("id")]

    def save_unread(self, jobs, now, days=14, tries=3, most=400):
        """Listings that no scan got to yet. One that would not open is tried three times."""
        oldest = (now - dt.timedelta(days=days)).isoformat()
        for j in jobs:
            j.setdefault("waiting_since", now.isoformat())
        keep = [j for j in jobs if j["waiting_since"] >= oldest and j.get("tries", 0) < tries]
        write_json(self.unread_file, [{k: v for k, v in j.items() if k != "desc"} for j in keep[:most]])

    # ---------- postings that were opened ----------

    def save_postings(self, jobs, day):
        """Keep what was opened today, so a change of settings can be tried on real postings. The old ones go, also on a day with nothing new."""
        if jobs:
            add_postings(self.postings / f"{day}.jsonl.gz", jobs)
        oldest = (dt.date.fromisoformat(str(day)) - dt.timedelta(days=POSTING_DAYS)).isoformat()
        for old in self.postings.glob("*.jsonl.gz"):
            if old.name[:10] < oldest:
                with contextlib.suppress(OSError):          # held by another program: next time
                    old.unlink()

    def save_preview(self, name, opened, picks):
        """What a dry run opened goes beside its own list, not into picks/ or postings/."""
        write_text(self.out / f"{name}.ads.txt", "\n\n".join(map(ad_text, picks)))
        if opened:
            add_postings(self.out / f"{name}.jsonl.gz", opened)

    def clean_out(self, day):
        """The complete lists with their reject reasons, the messages of the runs, and the ads of the previews are kept for a month. The job
        lists (.txt and .html) belong to the user and stay, like any other file in that folder."""
        oldest = (dt.date.fromisoformat(str(day)) - dt.timedelta(days=POSTING_DAYS)).isoformat()
        for f in self.out.iterdir() if self.out.is_dir() else []:
            written = re.fullmatch(r"(?:preview-)?(\d{4}-\d\d-\d\d)(?:-\d{6})?\.(?:json|log)|"
                                   r"preview-(\d{4}-\d\d-\d\d)(?:-\d{6})?\.(?:ads\.txt|jsonl\.gz)|"
                                   r"mail-(?:send|settings)-\d+\.json", f.name)      # the last kind: a mail run that was killed
            with contextlib.suppress(OSError):
                if written and (written[1] or written[2] or dt.date.fromtimestamp(f.stat().st_mtime).isoformat()) < oldest:
                    f.unlink()

    def save_picks(self, jobs, day):
        """The posting as it was on the day it was found. The page itself is often gone by the interview."""
        for j in jobs:
            town, number = j["location"].split(",")[0][:30], re.sub(r"\W", "", j["id"])[-6:]
            name = re.sub(r"[^\w&+ ().-]+", " ", f"{day} {j['company'][:40]} - {j['title'][:60]} ({town}) {number}")
            write_text(self.picks / f"{' '.join(name.split())}.txt", ad_text(j))

    def saved_postings(self, days=POSTING_DAYS):
        """-> the newest copy of every saved posting, from scans and from previews."""
        oldest, jobs = (dt.date.today() - dt.timedelta(days=days)).isoformat(), {}
        files = [*sorted(self.out.glob("preview-*.jsonl.gz")), *sorted(self.postings.glob("*.jsonl.gz"))]
        for f in sorted(files, key=day_of):         # the newest day wins, and on one day the real scan
            if day_of(f) < oldest:
                continue
            with contextlib.suppress(OSError, EOFError, ValueError), gzip.open(f, "rt", encoding="utf-8") as lines:
                for line in lines:
                    j = json.loads(line)
                    jobs[j["id"]] = j
        return list(jobs.values())
