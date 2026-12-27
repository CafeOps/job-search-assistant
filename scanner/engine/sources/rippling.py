from __future__ import annotations

from ..jobs import make_job
from .base import Board, collect, fetch_json, read_page


class Rippling(Board):
    name, label, rank, needs_reading = "rippling", "Rippling", 1, True
    links = (r"ats\.rippling\.com/(?:[a-z]{2}-[a-z]{2}/)?(?P<slug>[\w-]+)",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]
        return collect(ctx, entry.get("company") or slug, fetch_json(ctx, f"https://api.rippling.com/platform/api/ats/v1/board/{slug}/jobs"),
                       lambda p: make_job(self.name, slug, p["uuid"], p.get("name"), entry.get("company") or slug,
                                          (p.get("workLocation") or {}).get("label"), "", p.get("url")))

    def read(self, job, ctx):
        return read_page(job, ctx, self.label)
