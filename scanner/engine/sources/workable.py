from __future__ import annotations

from ..jobs import make_job
from .base import Board, collect, fetch_json, listed


class Workable(Board):
    name, label = "workable", "Workable"
    links = (r"apply\.workable\.com/(?:api/v1/widget/accounts/)?(?P<slug>(?!api\b|j\b)[\w-]+)",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            places = [", ".join(x for x in (q.get("city"), q.get("region"), q.get("country")) if x) for q in p.get("locations") or []]
            here = ", ".join(x for x in (p.get("city"), p.get("state"), p.get("country")) if x)
            return make_job(self.name, slug, p["shortcode"], p.get("title"), entry.get("company") or slug,
                            here or (places or [""])[0], p.get("published_on") or p.get("created_at"),
                            p.get("url") or p.get("shortlink"), p.get("description"), type=p.get("employment_type") or "",
                            remote_search=bool(p.get("telecommuting")), extra_loc=places)
        data = fetch_json(ctx, f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true")
        return collect(ctx, entry.get("company") or slug, listed(data, "jobs"), make)
