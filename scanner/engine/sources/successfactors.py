from __future__ import annotations

import html
import re

from ..jobs import make_job, text
from .base import Board, collect, fetch_xml

G = "{http://base.google.com/ns/1.0}"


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
            get = lambda tag: text(p.findtext(G + tag) or p.findtext(tag))
            place = re.sub(r"(?:,\s*(?:n/a|m|t|\d[\w -]*))+$", "", get("location"))
            title = re.sub(r"\s*\([^()]*,[^()]*\)\s*$", "", get("title"))      # "Clerk (Toronto, ON, CA, n/a)"
            return make_job(self.name, host, get("id") or get("guid"), title, entry.get("company") or get("employer") or host, place, "",
                            get("link"), html.unescape(p.findtext("description") or ""))
        return collect(ctx, entry.get("company") or host, fetch_xml(ctx, f"https://{host}/sitemal.xml").iter("item"), make)
