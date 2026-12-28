"""What a source of jobs has to offer, and the helpers they share."""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET

from linkedin_jobs import NO_CERTIFICATES, NOT_ALLOWED, TOO_BIG, explain, paragraphs

from ..jobs import whole

SOURCES, BOARDS = {}, {}
PROLOG = re.compile(r"(?:\s+|<!--.*?-->|<\?.*?\?>)*", re.S)      # what XML allows before a document type


class SourceError(Exception):
    """This source could not be read, or not to the end. The message is for the user. jobs holds what came before it."""

    def __init__(self, message, jobs=()):
        super().__init__(message)
        self.jobs = list(jobs)


class Context:
    """What a source gets to work with during one run."""

    def __init__(self, settings, client, report, now, hours=None, lookups=None, progress=lambda line: None):
        self.settings, self.client, self.report, self.now = settings, client, report, now
        self.hours = hours or settings.max_age_hours        # how far back to look
        self.lookups = {} if lookups is None else lookups   # kept between runs
        self.progress = progress

    def window(self, name):
        """How far back to look for one employer. The scan puts its own answer here."""
        return self.hours


class Source:
    """Somewhere to find jobs. Subclasses register themselves by having a name."""
    name = ""
    label = ""                  # how it is written in messages
    rank = 1                    # lower wins when the same job comes from two sources
    needs_reading = False       # True when find() returns listings without the full text

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if cls.name:
            (BOARDS if issubclass(cls, Board_) else SOURCES)[cls.name] = cls()

    def active(self, settings):
        """Did the user set this source up?"""
        return True

    def find(self, ctx):
        """-> list of jobs (engine.jobs.make_job). Raises SourceError."""
        raise NotImplementedError

    def read(self, job, ctx):
        """Open the full posting and fill job in. -> 'ok', 'closed' or 'failed'."""
        return "ok"


class Board_(Source):
    """Marker, so Source can tell the two kinds apart while the classes are being created."""


class Board(Board_):
    """An employer's own job system. The user lists the employers in 'watchlist'."""
    rank = 0
    fields = ("slug",)          # what a watchlist entry must have
    links = ()                  # patterns that recognise a careers link. Named groups become the fields
    dns = ""                    # where an employer's own careers address leads, for systems that hide behind one

    def find_at(self, entry, ctx):
        """-> list of jobs at one employer. Raises SourceError."""
        raise NotImplementedError

    @classmethod
    def entry_from(cls, text):
        """The watchlist fields hidden in a careers link or page, or None."""
        for rx in cls.links:
            m = re.search(rx, text, re.I)
            if m:
                return {k: v for k, v in m.groupdict().items() if v}
        return None


def newest_first(ctx, pages, words, cap):
    """Reads a feed that lists the newest jobs first, until the jobs get too old. pages(word) yields one list of jobs at a time,
    with True when the rest is older. A list without a search word finds every new job, whatever it is called. Only when an
    employer has more new jobs than cap are the user's keywords tried too. What was read is kept when a page fails. -> jobs."""
    jobs = {}
    try:
        for word in words or [""]:
            for found, rest_is_old in pages(word):
                jobs.update((j["id"], j) for j in found)
                if rest_is_old or len(jobs) >= cap:
                    break
        if not words and len(jobs) >= cap:
            for word in ctx.settings.keywords[:10]:
                for found, rest_is_old in pages(word):
                    jobs.update((j["id"], j) for j in found)
                    if rest_is_old or len(jobs) >= 3 * cap:
                        break
    except SourceError as e:
        raise SourceError(str(e), jobs.values()) from None
    return list(jobs.values())


def reason(status, what):
    if status in (0, NO_CERTIFICATES, NOT_ALLOWED, TOO_BIG):
        return explain(status)
    return {-1: "skipped, the scan ran out of time", 404: f"not found (HTTP 404), check the {what}"}.get(status, f"HTTP {status}")


def fetch_json(ctx, url, data=None):
    status, body = ctx.client.get(url, data)
    if status != 200:
        raise SourceError(reason(status, "name"))
    try:
        return whole(json.loads(body))
    except ValueError:
        raise SourceError("the answer was not what a job feed looks like") from None


def fetch_xml(ctx, url):
    """-> the root element of a feed."""
    status, body = ctx.client.get(url)
    if status != 200:
        raise SourceError(reason(status, "address"))
    body = body.lstrip("\ufeff")
    start = PROLOG.match(body).end()
    if re.match(r"(?i)<!DOCTYPE\s+html\b", body[start:start + 40]):
        raise SourceError("a web page came back instead of a job feed, so the site may have changed")
    # A feed has no use for a document type, and what one declares can do harm. A NUL means an encoding that would hide it.
    if body.startswith("<!", start) or "\x00" in body:
        raise SourceError("the feed has a form that is not read, for safety")
    try:
        root = ET.fromstring(body.encode("utf-8"))
    except ET.ParseError:
        raise SourceError("the answer was not a job feed") from None
    if root.tag.lower().endswith("html"):
        raise SourceError("a web page came back instead of a job feed, so the site may have changed")
    return root


def page_text(page):
    """The main text of a web page, without its menus."""
    page = re.sub(r"(?is)<(script|style|nav|header|footer|svg|form|noscript)\b.*?</\1>", " ", page or "")
    main = re.search(r"(?is)<main\b.*?</main>", page)
    out = paragraphs(main.group(0) if main else page)
    return paragraphs(html.unescape(out)) if re.search(r"</?(?:p|li|div|ul|h\d)>", out) else out       # some pages escape their HTML twice


def job_data(page):
    """The posting as many sites write it for search engines (schema.org JobPosting), or {}."""
    for block in re.findall(r"""(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>""", page or ""):
        try:
            found = whole(json.loads(html.unescape(block) if "&quot;" in block else block, strict=False))
        except ValueError:
            continue
        todo = found if isinstance(found, list) else [found, *(found.get("@graph") or [])] if isinstance(found, dict) else []
        for x in todo:
            if isinstance(x, dict) and "JobPosting" in str(x.get("@type")):
                return x
    return {}


def read_page(job, ctx, label, address=None):
    """read() for a site whose postings are plain web pages."""
    status, page = ctx.client.get(address or job["link"])
    if status in (404, 410):
        return "closed"
    if status == NOT_ALLOWED:       # an address that is not opened is not one to click either
        job["no_link"] = True
    facts = job_data(page) if status == 200 else {}
    text = paragraphs(html.unescape(str(facts.get("description") or "")))
    job["desc"] = text if len(text) > 200 else page_text(page) if status == 200 else ""
    pay = facts.get("baseSalary") if isinstance(facts.get("baseSalary"), dict) else {}
    value = pay.get("value") if isinstance(pay.get("value"), dict) else {}
    if value.get("minValue") and not job.get("salary_box") and not job.get("salary_struct"):
        job["salary_struct"] = {"min": value["minValue"], "max": value.get("maxValue"), "currency": pay.get("currency"),
                                "interval": value.get("unitText")}
    if facts.get("employmentType") and not job.get("type"):
        kinds = facts["employmentType"] if isinstance(facts["employmentType"], list) else [facts["employmentType"]]
        job["type"] = ", ".join(str(k).replace("_", "-").lower() for k in kinds)
    if len(job["desc"]) > 200:
        return "ok"
    ctx.report.could_not_read(label, reason(status, "link") if status != 200 else "the page has no text without a browser")
    return "failed"


def listed(data, key):
    """The list of jobs inside an answer. Without it the site has changed, and that is not the same as "no openings"."""
    if not isinstance(data, dict) or data.get(key) is None:
        raise SourceError("the answer looks different than usual, so the site may have changed")
    return data[key]


def collect(ctx, label, records, make):
    """Turn raw records into jobs. One bad record never costs the rest."""
    out, bad = [], 0
    for r in records or []:
        try:
            j = make(r)
            if j is None:
                continue
            if not j["title"] or not j["link"]:
                raise ValueError("no title or link")
            out.append(j)
        except Exception:
            bad += 1
    ctx.report.received(label, len(out) + bad, bad)
    return out
