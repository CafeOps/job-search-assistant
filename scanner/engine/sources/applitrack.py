from __future__ import annotations

import datetime as dt
import html
import re

from linkedin_jobs import plain

from ..jobs import make_job
from .base import Board, SourceError, collect, read_page

LIST = "https://www.applitrack.com/{}/onlineapp/jobpostings/Output.asp?all=1&AppliTrackLayoutMode=condensed"
ONE = "https://www.applitrack.com/{}/onlineapp/jobpostings/Output.asp?AppliTrackJobId={}&AppliTrackLayoutMode=detail&AppliTrackViewPosting=1"
SHOW = "https://www.applitrack.com/{}/onlineapp/default.aspx?AppliTrackJobId={}&AppliTrackLayoutMode=detail&AppliTrackViewPosting=1"
ROW = re.compile(r"class='title'>(?P<title>.*?)<a [^>]*?AppliTrackJobId%3D(?P<id>\d+).*?</td>\s*<td>(?P<date>\d+/\d+/\d{4})?.*?"
                 r"Location:</span>(?P<school>.*?)</td>", re.S)


class AppliTrack(Board):
    """School districts in the US and Canada: teachers, aides, cooks, custodians, drivers, office staff. slug is the district in the
    link. The listing names the school, not the town. "place" in the watchlist entry adds it."""
    name, label, rank, needs_reading = "applitrack", "AppliTrack", 1, True
    links = (r"applitrack\.com/(?P<slug>[\w-]+)/onlineapp",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]
        status, page = ctx.client.get(LIST.format(slug))
        if status != 200 or "applitrack" not in page.lower():
            raise SourceError(f"HTTP {status}" if status != 200 else "the answer was not a list of jobs")

        def make(m):
            m, day = m.groupdict(), ""
            if m["date"]:
                month, date, year = map(int, m["date"].split("/"))
                day = dt.date(year, month, date).isoformat()
            where = ", ".join(x for x in (plain(m["school"]), str(entry.get("place") or "")) if x)
            return make_job(self.name, slug, m["id"], m["title"], entry.get("company") or slug, where, day, SHOW.format(slug, m["id"]),
                            read_from=ONE.format(slug, m["id"]), in_range=True)     # the user picked this district, so it is near enough
        return collect(ctx, entry.get("company") or slug, ROW.finditer(page.replace("\\'", "'")), make)

    def read(self, job, ctx):
        state = read_page(job, ctx, self.label, job.get("read_from"))
        text = html.unescape(job["desc"])
        job["desc"] = text[max(0, text.find("Position Type")):]         # before that is the page's own script
        return state
