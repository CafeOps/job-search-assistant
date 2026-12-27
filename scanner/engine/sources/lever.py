from __future__ import annotations

from ..jobs import make_job, ms_to_iso, text
from .base import Board, collect, fetch_json


class Lever(Board):
    name, label = "lever", "Lever"
    links = (r"jobs\.lever\.co/(?P<slug>[\w.-]+)", r"api\.lever\.co/v0/postings/(?P<slug>[\w.-]+)")

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            cat = p.get("categories") or {}
            parts = [p.get("descriptionPlain") or text(p.get("description"))]
            parts += [f"{text(x.get('text'))}: {text(x.get('content'))}" for x in p.get("lists") or []]
            parts.append(p.get("additionalPlain") or text(p.get("additional")))
            return make_job(self.name, slug, p["id"], p.get("text"), entry.get("company") or slug, cat.get("location"),
                            ms_to_iso(p.get("createdAt")), p.get("hostedUrl"), "\n".join(x for x in parts if x),
                            type=cat.get("commitment") or "", country_hint=p.get("country") or "",
                            extra_loc=[text(x) for x in p.get("allLocations") or cat.get("allLocations") or []],
                            remote_search=p.get("workplaceType") == "remote", salary_struct=p.get("salaryRange"))
        return collect(ctx, entry.get("company") or slug,
                       fetch_json(ctx, f"https://api.lever.co/v0/postings/{slug}?mode=json"), make)
