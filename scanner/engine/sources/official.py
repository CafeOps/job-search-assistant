"""Official public job services. They cover every trade, need no key, and publish these feeds to be read.

The user names the ones they want in "job_banks". Each uses the same keywords and places as the LinkedIn search."""
from __future__ import annotations

import re
from urllib.parse import urlencode

from linkedin_jobs import mentions

from ..jobs import make_job, parse_when, text
from ..places import town_of
from .base import Source, SourceError, collect, fetch_json, fetch_xml, read_page

PROVINCES = {"alberta": "AB", "british columbia": "BC", "manitoba": "MB", "new brunswick": "NB", "newfoundland and labrador": "NL",
             "northwest territories": "NT", "nova scotia": "NS", "nunavut": "NU", "ontario": "ON", "prince edward island": "PE",
             "quebec": "QC", "qu\u00e9bec": "QC", "saskatchewan": "SK", "yukon": "YT"}


class Official(Source):
    """The shared part: is it switched on, and which places to ask about."""
    rank = 1

    def active(self, settings):
        return self.name in [str(x).lower() for x in settings.job_banks]

    def places(self, ctx):
        """-> the places of the user's searches, once each."""
        return list(dict.fromkeys(p["location"] for p in ctx.settings.searches() if not p["remote"])) or [""]

    def find(self, ctx):
        jobs = {}
        for word in ctx.settings.keywords or [""]:
            for place in self.places(ctx):
                ctx.progress(f"{self.label}: {word}")
                try:
                    found = self.ask(word, place, ctx)
                except SourceError as e:
                    raise SourceError(f"{e} at the search '{word}'", jobs.values()) from None
                ctx.report.searches.append({"search": f"{word} | {self.label}", "found": len(found), "new": len(found), "status": 200})
                for j in found:
                    j["found_by"] = f"{word} | {self.label}"
                    jobs.setdefault(j["id"], j)
        return list(jobs.values())

    def read(self, job, ctx):
        """The feed only has the headline, so open the posting's own page."""
        return read_page(job, ctx, self.label)


class CanadaJobBank(Official):
    """jobbank.gc.ca, the Government of Canada's service. The feed holds about the last two days."""
    name, label, needs_reading = "canada-job-bank", "Job Bank (Canada)", True
    ATOM = "{http://www.w3.org/2005/Atom}"

    def ask(self, word, place, ctx):
        ctx.client.host_pace["www.jobbank.gc.ca"] = 5.0         # its robots.txt asks for this
        province = next((code for name, code in PROVINCES.items() if name in place.lower() or f", {code}," in f"{place},"), "")
        q = {"searchstring": word, "sort": "D", "rows": 100, **({"fprov": province} if province else {})}

        def make(e):
            facts = dict(re.findall(r"<strong>\s*([^<:]+):\s*</strong>\s*([^<]*)", e.findtext(self.ATOM + "summary") or ""))
            link = e.find(self.ATOM + "link").get("href")
            town = re.sub(r"\s*\((\w\w)\)\s*$", r", \1", facts.get("Location", "").strip())
            return make_job(self.name, "", re.search(r"(\d+)", link.rsplit("/", 1)[-1]).group(1), text(e.findtext(self.ATOM + "title")).capitalize(),
                            facts.get("Employer") or "Employer not named", town, e.findtext(self.ATOM + "updated"), link,
                            salary_box=facts.get("Salary", ""), country_hint="CA")
        feed = fetch_xml(ctx, "https://www.jobbank.gc.ca/jobsearch/feed/jobSearchRSSfeed?" + urlencode(q))
        return collect(ctx, self.label, feed.iter(self.ATOM + "entry"), make)


class NhsJobs(Official):
    """jobs.nhs.uk, for England and Wales: nurses, porters, cooks, admin, IT. Its search feed is public and documented."""
    name, label, needs_reading = "nhs-jobs", "NHS Jobs", True

    def ask(self, word, place, ctx):
        distance = next((p.get("distance") for p in ctx.settings.searches() if str(p["location"]) == place and p.get("distance")), 15)
        where = {"location": town_of(place), "distance": distance} if place else {}       # LinkedIn's "Manchester Area" is unknown there
        q = {"keyword": word, "limit": 100, **where}

        def make(v):
            towns = [text(x.text) for x in v.iter("location")]
            return make_job(self.name, "", v.findtext("reference") or v.findtext("id"), v.findtext("title"), v.findtext("employer"),
                            (towns or [""])[0], (v.findtext("postDate") or "")[:19], v.findtext("url"), type=v.findtext("type") or "",
                            salary_box=v.findtext("salary") or "", extra_loc=towns[1:], country_hint="GB", in_range=bool(place))
        return collect(ctx, self.label, fetch_xml(ctx, "https://www.jobs.nhs.uk/api/v1/search_xml?" + urlencode(q)).iter("vacancyDetails"), make)


class TeachingVacancies(Official):
    """teaching-vacancies.service.gov.uk: schools and colleges in England, teachers and support staff. Open Government Licence."""
    name, label = "teaching-vacancies", "Teaching Vacancies (England)"

    def find(self, ctx):
        def make(p):
            where = (p.get("jobLocation") or {}).get("address") or {}
            pay = ((p.get("baseSalary") or {}).get("value") or {}).get("value")
            j = make_job(self.name, "", p["url"].rstrip("/").rsplit("/", 1)[-1], p.get("title"), (p.get("hiringOrganization") or {}).get("name"),
                         ", ".join(x for x in (where.get("addressLocality"), where.get("addressRegion")) if x), p.get("datePosted"), p["url"],
                         p.get("description"), salary_box=str(pay or ""), country_hint="GB",
                         type=", ".join(p.get("employmentType") or []).replace("_", " ").lower())
            words = [w for w in ctx.settings.keywords if all(mentions(x, f"{j['title']} {p.get('occupationalCategory')}") for x in str(w).split())]
            j["found_by"] = f"{words[0]} | {self.label}" if words else self.label
            return j if words or not ctx.settings.keywords else None
        jobs = []
        for page in range(1, 11):       # the newest first, 100 a page
            ctx.progress(f"{self.label}: page {page}")
            try:
                data = fetch_json(ctx, f"https://teaching-vacancies.service.gov.uk/api/v1/jobs.json?page={page}")["data"]
            except SourceError as e:        # keep what the pages before it had
                raise SourceError(str(e), jobs) from None
            jobs += collect(ctx, self.label, data, make)
            last = parse_when(data[-1].get("datePosted"))[0] if data else None
            if not last or (ctx.now - last).total_seconds() / 3600 > ctx.hours:
                break
        ctx.report.searches.append({"search": self.label, "found": len(jobs), "new": len(jobs), "status": 200})
        return jobs
