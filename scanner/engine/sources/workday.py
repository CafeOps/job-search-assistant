from __future__ import annotations

import datetime as dt
import re

from linkedin_jobs import paragraphs

from ..jobs import make_job, text
from .base import Board, SourceError, collect, fetch_json, listed, newest_first

PAGE = 20


def days_ago(posted):
    """'Posted 3 Days Ago' -> 3. '30+ Days Ago' can be a year, so it counts as 365. None when it says nothing useful."""
    posted = (posted or "").lower()
    n = re.search(r"\d+", posted)
    if "+" in posted:
        return 365
    return 0 if "today" in posted else 1 if "yesterday" in posted else int(n.group()) if n else None


class Workday(Board):
    """slug is 'tenant/site' and host is like 'company.wd3.myworkdayjobs.com', both from the careers link."""
    name, label, rank = "workday", "Workday", 1
    needs_reading = True
    fields = ("slug", "host")
    links = (r"(?P<host>(?P<tenant>[\w-]+)\.wd\d+\.myworkdayjobs\.com)/(?:wday/cxs/[\w-]+/)?(?:[a-z]{2}-[a-z]{2}/)?(?P<site>[\w-]+)",
             r"(?P<host>wd\d+\.myworkdaysite\.com)/(?:[a-z]{2}-[a-z]{2}/)?recruiting/(?P<tenant>[\w-]+)/(?P<site>[\w-]+)")

    @classmethod
    def entry_from(cls, link):
        found = super().entry_from(link)
        return found and {"host": found["host"], "slug": f"{found['tenant']}/{found['site']}"}

    def find_at(self, entry, ctx):
        slug, host = entry["slug"], entry["host"]
        if "/" not in slug:
            raise SourceError("slug must look like tenant/site")
        name, base = entry.get("company") or slug, f"https://{host}/wday/cxs/{slug}"
        cap = int(entry.get("max_results") or ctx.settings.raw.get("workday_cap") or 200)
        today = ctx.now.astimezone().date()
        front = f"https://{host}/recruiting/{slug}" if "myworkdaysite" in host else f"https://{host}/{slug.split('/', 1)[1]}"

        def make(p):
            path, days = p["externalPath"], days_ago(p.get("postedOn"))
            j = make_job(self.name, slug, path, p.get("title"), name, p.get("locationsText"),
                         (today - dt.timedelta(days=days)).isoformat() if days is not None else "",
                         front + path, wd_detail=base + path)
            if days:
                j["flags"].append(f"posting date estimated from '{p.get('postedOn')}'")
            return j

        def pages(word):
            offset, total = 0, None
            while total is None or offset < total:
                data = fetch_json(ctx, f"{base}/jobs", {"limit": PAGE, "offset": offset, "searchText": word, "appliedFacets": {}})
                posts = listed(data, "jobPostings")
                if total is None:       # later pages often report 0, so only the first count is trusted
                    total = int(data.get("total") or len(posts))
                ages = [days_ago(p.get("postedOn")) for p in posts]
                yield collect(ctx, name, posts, make), not posts or all(a is not None and a * 24 > ctx.hours + 24 for a in ages)
                offset += PAGE
        return newest_first(ctx, pages, entry.get("keywords"), cap)

    def read(self, job, ctx):
        try:
            info = fetch_json(ctx, job["wd_detail"]).get("jobPostingInfo") or {}
        except SourceError as e:
            if "HTTP 404" in str(e) or "HTTP 410" in str(e):
                return "closed"
            ctx.report.could_not_read(self.label, str(e))
            return "failed"
        job.update(desc=paragraphs(info.get("jobDescription")), type=info.get("timeType") or job.get("type", ""),
                   location=text(info.get("location")) or job["location"],
                   extra_loc=[text(x) for x in info.get("additionalLocations") or []],
                   country_hint=(info.get("country") or {}).get("descriptor") or "")
        if job["desc"]:
            return "ok"
        ctx.report.could_not_read(self.label, "the page had no description")
        return "failed"
