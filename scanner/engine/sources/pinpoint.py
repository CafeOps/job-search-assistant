from __future__ import annotations

from ..jobs import make_job
from .base import Board, collect, fetch_json, listed


class Pinpoint(Board):
    name, label = "pinpoint", "Pinpoint"
    links = (r"(?P<slug>(?!www\b|app\b)[\w-]+)\.pinpointhq\.com",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            place = p.get("location") or {}
            text = "\n".join(p.get(k) or "" for k in ("description", "key_responsibilities", "skills_knowledge_expertise", "benefits"))
            pay = {"min": p.get("compensation_minimum"), "max": p.get("compensation_maximum"), "currency": p.get("compensation_currency"),
                   "interval": p.get("compensation_frequency")}
            return make_job(self.name, slug, p["id"], p.get("title"), entry.get("company") or slug,
                            ", ".join(x for x in (place.get("city"), place.get("province")) if x) or place.get("name"), "", p.get("url"), text,
                            type=p.get("employment_type_text") or "", remote_search=p.get("workplace_type") == "remote",
                            salary_struct=pay if pay["min"] else None)
        return collect(ctx, entry.get("company") or slug, listed(fetch_json(ctx, f"https://{slug}.pinpointhq.com/postings.json"), "data"), make)
