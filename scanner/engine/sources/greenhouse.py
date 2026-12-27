from __future__ import annotations

import html

from ..jobs import make_job
from .base import Board, collect, fetch_json, listed


class Greenhouse(Board):
    name, label = "greenhouse", "Greenhouse"
    links = (r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?(?P<slug>(?!embed\b)[\w-]+)",
             r"boards-api\.greenhouse\.io/v1/boards/(?P<slug>[\w-]+)")

    def find_at(self, entry, ctx):
        slug = entry["slug"]
        data = fetch_json(ctx, f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")

        def make(p):
            # first_published is the posting date. updated_at changes on every edit, so it is kept apart.
            return make_job(self.name, slug, p["id"], p.get("title"), entry.get("company") or slug,
                            (p.get("location") or {}).get("name", ""), p.get("first_published"), p.get("absolute_url"),
                            html.unescape(p.get("content") or ""), updated=p.get("updated_at"))
        return collect(ctx, entry.get("company") or slug, listed(data, "jobs"), make)
