from __future__ import annotations

from urllib.parse import quote

from linkedin_jobs import paragraphs

from ..jobs import make_job, parse_when
from .base import Board, SourceError, collect, fetch_json, listed, newest_first

API = "https://api.smartrecruiters.com/v1/companies/{}/postings"
PAGE = 100


class SmartRecruiters(Board):
    name, label, rank = "smartrecruiters", "SmartRecruiters", 1
    needs_reading = True
    links = (r"(?:careers|jobs)\.smartrecruiters\.com/(?P<slug>[\w-]+)", r"api\.smartrecruiters\.com/v1/companies/(?P<slug>[\w-]+)")

    def find_at(self, entry, ctx):
        slug = entry["slug"]
        name = entry.get("company") or slug

        def make(p):
            place = p.get("location") or {}
            return make_job(self.name, slug, p["id"], p.get("name"), name,
                            place.get("fullLocation") or place.get("city"), p.get("releasedDate"),
                            f"https://jobs.smartrecruiters.com/{slug}/{p['id']}",
                            type=(p.get("typeOfEmployment") or {}).get("label") or "", remote_search=bool(place.get("remote")),
                            country_hint=place.get("country") or "", seniority=(p.get("experienceLevel") or {}).get("label") or "")

        def pages(word):
            offset = 0
            while True:
                data = fetch_json(ctx, f"{API.format(slug)}?limit={PAGE}&offset={offset}" + (f"&q={quote(str(word))}" if word else ""))
                found = collect(ctx, name, listed(data, "content"), make)
                oldest = parse_when(found[-1]["published_at"])[0] if found else None
                yield found, len(found) < PAGE or bool(oldest and (ctx.now - oldest).total_seconds() / 3600 > ctx.hours)
                offset += PAGE
        return newest_first(ctx, pages, entry.get("keywords"), int(entry.get("max_results") or 500))

    def read(self, job, ctx):
        slug, job_id = job["id"].split(":")[1:3]
        try:
            sections = ((fetch_json(ctx, f"{API.format(slug)}/{job_id}").get("jobAd") or {}).get("sections") or {})
        except SourceError as e:
            if "HTTP 404" in str(e):
                return "closed"
            ctx.report.could_not_read(self.label, str(e))
            return "failed"
        job["desc"] = "\n".join(paragraphs((sections.get(k) or {}).get("text")) for k in
                                ("jobDescription", "qualifications", "additionalInformation")).strip()
        return "ok" if job["desc"] else "failed"

