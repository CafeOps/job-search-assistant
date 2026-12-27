from __future__ import annotations

from ..jobs import make_job
from .base import Board, collect, fetch_json, listed


class Ashby(Board):
    name, label = "ashby", "Ashby"
    links = (r"jobs\.ashbyhq\.com/(?P<slug>[\w.%-]+)", r"api\.ashbyhq\.com/posting-api/job-board/(?P<slug>[\w.%-]+)")

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            address = (p.get("address") or {}).get("postalAddress") or {}
            more = [(x.get("location") if isinstance(x, dict) else x) or "" for x in p.get("secondaryLocations") or []]
            return make_job(self.name, slug, p["id"], p.get("title"), entry.get("company") or slug, p.get("location"),
                            p.get("publishedAt"), p.get("jobUrl"), p.get("descriptionPlain"),
                            type=p.get("employmentType") or "", extra_loc=more, remote_search=bool(p.get("isRemote")),
                            salary_box=(p.get("compensation") or {}).get("compensationTierSummary") or "",
                            country_hint=address.get("addressCountry") or "")
        data = fetch_json(ctx, f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
        return collect(ctx, entry.get("company") or slug, listed(data, "jobs"), make)
