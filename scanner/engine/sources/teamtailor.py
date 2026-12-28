from __future__ import annotations

import email.utils

from ..jobs import make_job
from .base import Board, collect, fetch_xml

NS = "{https://teamtailor.com/locations}"


class Teamtailor(Board):
    """Every Teamtailor careers site has a job feed at /jobs.rss. host is the site's own address."""
    name, label = "teamtailor", "Teamtailor"
    fields = ("host",)
    dns = "teamtailor.com"
    links = (r"(?P<host>[\w-]+(?:\.(?:na|ca|uk|au))?\.teamtailor\.com)",)

    def find_at(self, entry, ctx):
        host = entry["host"]

        def make(p):
            places = [", ".join(x for x in (q.findtext(NS + "city"), q.findtext(NS + "country")) if x) for q in p.iter(NS + "location")]
            when = email.utils.parsedate_to_datetime(p.findtext("pubDate")) if p.findtext("pubDate") else None
            link = p.findtext("link") or ""
            return make_job(self.name, host, p.findtext("guid") or link, p.findtext("title"), entry.get("company") or host,
                            (places or [""])[0], when.isoformat() if when else "", link, p.findtext("description"),
                            extra_loc=places, remote_search=(p.findtext("remoteStatus") or "") == "fully")
        return collect(ctx, entry.get("company") or host, fetch_xml(ctx, f"https://{host}/jobs.rss").iter("item"), make)
