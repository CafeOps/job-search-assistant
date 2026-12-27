from __future__ import annotations

from ..jobs import make_job
from .base import Board, collect, fetch_json, listed


class Recruitee(Board):
    name, label = "recruitee", "Recruitee"
    links = (r"(?P<slug>(?!www\b|api\b|careers-analytics\b)[\w-]+)\.recruitee\.com",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            pay = p.get("salary") or {}
            return make_job(self.name, slug, p.get("id") or p["guid"], p.get("title"), entry.get("company") or slug,
                            p.get("location"), str(p.get("published_at") or p.get("created_at") or "").replace(" UTC", "+00:00"),
                            p.get("careers_url"), f"{p.get('description') or ''} {p.get('requirements') or ''}",
                            remote_search=bool(p.get("remote")), country_hint=p.get("country") or "",
                            salary_struct={**pay, "interval": pay.get("period")} if pay.get("min") else None)
        return collect(ctx, entry.get("company") or slug, listed(fetch_json(ctx, f"https://{slug}.recruitee.com/api/offers/"), "offers"), make)
