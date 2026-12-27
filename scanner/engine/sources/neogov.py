from __future__ import annotations

import email.utils
import re

from ..jobs import make_job
from .base import Board, collect, fetch_xml

N = "{http://www.neogov.com/namespaces/JobListing}"


class Neogov(Board):
    """governmentjobs.com: thousands of US cities, counties, states, transit and school agencies. slug is the agency's name in the link."""
    name, label = "neogov", "GovernmentJobs"
    links = (r"governmentjobs\.com/careers/(?P<slug>[\w-]+)", r"JobsFeed\?agency=(?P<slug>[\w-]+)")

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            get = lambda tag: p.findtext(N + tag) or ""
            when = email.utils.parsedate_to_datetime(p.findtext("pubDate")) if p.findtext("pubDate") else None
            named = re.search(r",\s*[A-Z]{2}\b", get("location"))        # a city often writes "City Hall": the user knows where that is
            pay = {"min": get("minimumSalary"), "max": get("maximumSalary"), "currency": get("salaryCurrency"), "interval": get("salaryInterval")}
            return make_job(self.name, slug, get("jobId") or p.findtext("guid"), p.findtext("title"), entry.get("company") or slug, get("location"),
                            when.isoformat() if when else "", p.findtext("link"),
                            "\n".join(x for x in (p.findtext("description"), get("examplesofduties"), get("qualifications")) if x),
                            type=get("jobType"), salary_struct=pay if pay["min"] else None, country_hint="US", in_range=not named)
        feed = fetch_xml(ctx, f"https://www.governmentjobs.com/SearchEngine/JobsFeed?agency={slug}")
        return collect(ctx, entry.get("company") or slug, feed.iter("item"), make)
