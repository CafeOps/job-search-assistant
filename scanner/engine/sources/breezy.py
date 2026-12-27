from __future__ import annotations

from ..jobs import make_job
from .base import Board, collect, fetch_json, read_page


class Breezy(Board):
    name, label, rank, needs_reading = "breezy", "Breezy", 1, True
    links = (r"(?P<slug>(?!www\b|app\b)[\w-]+)\.breezy\.hr",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            place = p.get("location") or {}
            return make_job(self.name, slug, p["id"], p.get("name"), entry.get("company") or slug,
                            ", ".join(x for x in (place.get("city"), (place.get("state") or {}).get("name"), (place.get("country") or {}).get("name")) if x),
                            p.get("published_date"), p.get("url"), type=(p.get("type") or {}).get("name") or "", salary_box=p.get("salary") or "",
                            remote_search=bool(place.get("is_remote")), country_hint=(place.get("country") or {}).get("id") or "")
        return collect(ctx, entry.get("company") or slug, fetch_json(ctx, f"https://{slug}.breezy.hr/json"), make)

    def read(self, job, ctx):
        return read_page(job, ctx, self.label)
