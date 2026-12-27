"""Shared by the tests: a pretend internet, a clock that never waits, and made-up jobs. Nothing goes online."""
import contextlib
import datetime as dt
import html
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent, HERE.parent.parent / "tools"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from engine import scan as scan_module  # noqa: E402
from engine.jobs import make_job  # noqa: E402
from engine.scan import Scan  # noqa: E402
from engine.settings import Settings  # noqa: E402
from engine.store import Store  # noqa: E402
from linkedin_jobs import PoliteClient  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2027, 2, 10, 15, 0, tzinfo=UTC)
BASE = {
    "keywords": ["line cook"], "linkedin": {"enabled": False}, "currency": "USD",
    "check_updates": False, "stack_terms": ["grill", "pastry", "sauces", "c++", "baking"], "core_terms": ["grill"],
    "min_stack_hits": 2, "min_stack_hits_offtitle": 4,
    "location_words": ["chicago"], "allow_remote": True, "remote_country": "United States",
    "pay_floor": 100000, "pay_ceiling": 300000, "max_age_hours": 48, "max_picks": 2,
    "contracts": {"allowed": True, "min_months": 12, "hourly_floor": 0, "contract_to_perm_only": False},
    "lane_title_words": ["cook"],
}


def settings(**over):
    return Settings({**BASE, **over})


def job(title="Line Cook", company="Acme", location="Chicago, IL", desc="Grill and Pastry and Sauces",
        src="greenhouse", jid="1", published=None, **extra):
    published = NOW.isoformat() if published is None else published
    return make_job(src, "" if src == "linkedin" else "acme", jid, title, company, location, published,
                    f"https://jobs.example.com/{src}/{jid}", desc, **extra)


class Clock:
    """time.sleep and time.monotonic in one: sleeping only moves the hands."""

    def __init__(self):
        self.now, self.slept = 0.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(round(seconds, 1))
        self.now += seconds


class Web:
    """Answers by a piece of the address. refuse(n) turns the next n requests away with HTTP 429."""

    def __init__(self):
        self.pages, self.asked, self.refusing = [], [], 0

    def add(self, piece, body, status=200):
        self.pages.append((piece, body if isinstance(body, str) else json.dumps(body), status))
        return self

    def refuse(self, times):
        self.refusing = times

    def __call__(self, request, timeout=None):
        url = request.full_url
        self.asked.append(url)
        if self.refusing:
            self.refusing -= 1
            raise urllib.error.HTTPError(url, 429, "Too many", {}, None)
        for piece, body, status in reversed(self.pages):    # the page added last wins
            if piece in url:
                if status != 200:
                    raise urllib.error.HTTPError(url, status, "x", {}, None)
                return _Answer(body)
        raise urllib.error.HTTPError(url, 404, "Not found", {}, None)


class _Answer(io.BytesIO):
    status = 200

    def __init__(self, body):
        super().__init__(body.encode("utf-8"))


def client(web=None, clock=None, **over):
    clock = clock or Clock()
    return PoliteClient(**{"pace": 1.0, "opener": web or Web(), "sleep": clock.sleep, "clock": clock, **over})


def card(job_id, title="Line Cook", company="Acme", location="Chicago, IL", day="2027-02-10"):
    e = html.escape
    return f"""<li><div class="base-card" data-entity-urn="urn:li:jobPosting:{job_id}">
      <h3 class="base-search-card__title">\n {e(title)} \n</h3><h4 class="base-search-card__subtitle"><a href="#">{e(company)}</a></h4>
      <span class="job-search-card__location"> {e(location)} </span>
      <time class="job-search-card__listdate" datetime="{day}">1 day ago</time></div></li>"""


def posting(description="<p>Grill and Pastry</p><ul><li>Sauces</li></ul>", level="Associate", kind="Full-time", pay="", extra=""):
    return f"""{extra}<div class="salary compensation__salary">{pay}</div>
      <section class="show-more-less-html"><div class="description__text description__text--rich">{description}</div></section>
      <ul><li><h3 class="description__job-criteria-subheader">Seniority level</h3>
      <span class="description__job-criteria-text">{level}</span></li>
      <li><h3 class="description__job-criteria-subheader">Employment type</h3>
      <span class="description__job-criteria-text">{kind}</span></li></ul>"""


class Case(unittest.TestCase):
    """A test with its own empty memory folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.store = Store(self.folder)

    def scan(self, jobs=(), s=None, now=NOW, web=None, dry=False, **over):
        """Run a scan on made-up listings (jobs), or against a pretend internet (web). -> (digest, batch id, path)."""
        self.last = Scan(s or settings(**over), self.store, client(web), now=now, dry=dry)
        with contextlib.ExitStack() as stack:
            if web is None:
                original = scan_module.find_jobs
                scan_module.find_jobs = lambda ctx, hours_for=None: [dict(j) for j in jobs]
                stack.callback(setattr, scan_module, "find_jobs", original)
            return self.last.run()

    def log(self, kind=None, now=NOW):
        from engine.runlog import RunLog
        return [x for x in RunLog(self.store.log).lines(400, now + dt.timedelta(days=1)) if kind in (None, x["kind"])]
