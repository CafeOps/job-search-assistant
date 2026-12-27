from __future__ import annotations

from linkedin_jobs import paragraphs

from ..jobs import make_job
from .base import Board, SourceError, collect, fetch_json, listed


class BambooHR(Board):
    name, label, rank, needs_reading = "bamboohr", "BambooHR", 1, True
    links = (r"(?P<slug>(?!www\b|app\b)[\w-]+)\.bamboohr\.com",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            place = p.get("location") or {}
            return make_job(self.name, slug, p["id"], p.get("jobOpeningName"), entry.get("company") or slug,
                            ", ".join(x for x in (place.get("city"), place.get("state")) if x), "", f"https://{slug}.bamboohr.com/careers/{p['id']}",
                            type=p.get("employmentStatusLabel") or "", remote_search=bool(p.get("isRemote")))
        return collect(ctx, entry.get("company") or slug, listed(fetch_json(ctx, f"https://{slug}.bamboohr.com/careers/list"), "result"), make)

    def read(self, job, ctx):
        slug, number = job["id"].split(":")[1:3]
        try:
            d = (fetch_json(ctx, f"https://{slug}.bamboohr.com/careers/{number}/detail").get("result") or {}).get("jobOpening") or {}
        except SourceError as e:
            ctx.report.could_not_read(self.label, str(e))
            return "failed"
        job.update(desc=paragraphs(d.get("description")), published_at=job["published_at"] or d.get("datePosted") or "",
                   salary_box=str(d.get("compensation") or ""))
        return "ok" if job["desc"] else "failed"
