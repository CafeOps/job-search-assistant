from __future__ import annotations

import html
import re

from ..jobs import make_job, text
from .base import Board, collect, fetch_xml

G = "{http://base.google.com/ns/1.0}"


def _field(item, tag):
    """A field of the feed as one line of text. Google's own name for it wins."""
    return text(item.findtext(G + tag) or item.findtext(tag))


class SuccessFactors(Board):
    """SAP SuccessFactors: many cities, provinces, health authorities and large employers. host is the careers site's address.
    Its feed has every opening with the full text, but no posting date."""
    name, label = "successfactors", "SuccessFactors"
    fields = ("host",)
    links = (r"(?P<host>[\w.-]+\.jobs2web\.com)",)
    dns = "jobs2web.com"        # careers sites under the employer's own address point here

    def find_at(self, entry, ctx):
        host = entry["host"]

        def make(p):
            place = re.sub(r"(?:,\s*(?:n/a|m|t|\d[\w -]*))+$", "", _field(p, "location"))
            title = re.sub(r"\s*\([^()]*,[^()]*\)\s*$", "", _field(p, "title"))      # "Clerk (Toronto, ON, CA, n/a)"
            employer = entry.get("company") or _field(p, "employer") or host
            return make_job(self.name, host, _field(p, "id") or _field(p, "guid"), title, employer, place, "",
                            _field(p, "link"), html.unescape(p.findtext("description") or ""))
        return collect(ctx, entry.get("company") or host, fetch_xml(ctx, f"https://{host}/sitemal.xml").iter("item"), make)
