from __future__ import annotations

import email.utils

from linkedin_jobs import paragraphs

from ..jobs import make_job, parse_when
from .base import Board, collect, fetch_xml, read_page

ATOM = "{http://www.w3.org/2005/Atom}"


class Feed(Board):
    """Any RSS or Atom feed of jobs: many universities (PageUp), councils and associations have one. url is the feed's address.
    A feed seldom says where the job is, so give "place" when all of its jobs are in one town."""
    name, label, rank, needs_reading = "feed", "RSS feed", 1, True
    fields = ("url",)
    links = (r"(?P<url>https?://careers\.pageuppeople\.com/\d+/\w+/[\w-]+)(?=/|$)", r"(?P<url>https?://[^\s\"'<>]+(?:\.rss|/rss|/feed)/?)(?=[\"'\s<]|$)")

    @classmethod
    def entry_from(cls, link):
        found = super().entry_from(link)
        if found and "pageuppeople" in found["url"].lower():
            found["url"] += "/rss"
        return found

    def find_at(self, entry, ctx):
        def make(p):
            get = lambda tag: p.findtext(tag) or p.findtext(ATOM + tag) or ""
            link = get("link") or next((x.get("href") for x in p.findall(ATOM + "link")), "")
            raw = get("pubDate") or get("published") or get("updated")
            when = parse_when(raw)[0]
            if raw and not when:
                when = email.utils.parsedate_to_datetime(raw)
            return make_job(self.name, "", link, get("title"), entry.get("company") or "the feed's employer", entry.get("place") or "",
                            when.isoformat() if when else "", link, headline=get("description") or get("summary"))
        root = fetch_xml(ctx, entry["url"])
        return collect(ctx, entry.get("company") or "RSS feed", [*root.iter("item"), *root.iter(ATOM + "entry")], make)

    def read(self, job, ctx):
        state = read_page(job, ctx, self.label)
        if state == "failed" and len(job.get("headline") or "") > 80:        # better the feed's own words than nothing
            job["desc"], state = paragraphs(job["headline"]), "ok"
        return state
