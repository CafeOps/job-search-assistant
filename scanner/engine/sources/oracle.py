from __future__ import annotations

from urllib.parse import quote

from linkedin_jobs import paragraphs

from ..jobs import make_job, parse_when
from .base import Board, SourceError, collect, fetch_json, listed, newest_first

API = "https://{}/hcmRestApi/resources/latest/"
PAGE = 100


def _posted_before(row, day):
    """Was it posted before this day? day: a date as its ordinal number."""
    when = parse_when(row.get("PostedDate"))[0]
    return bool(when) and when.toordinal() < day


class Oracle(Board):
    """Oracle's careers sites: many hotels, hospitals, universities, banks and shops. host and site come from the careers link:
    https://HOST/hcmUI/CandidateExperience/en/sites/SITE."""
    name, label, rank, needs_reading = "oracle", "Oracle", 1, True
    fields = ("host", "site")
    links = (r"(?P<host>[\w.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[\w-]+/sites/(?P<site>[\w-]+)",)

    def find_at(self, entry, ctx):
        host, site = entry["host"], entry["site"]
        name = entry.get("company") or host.split(".")[0]

        def make(p):
            places = [x.get("Name") or "" for x in p.get("secondaryLocations") or []]
            return make_job(self.name, f"{host}/{site}", p["Id"], p.get("Title"), name, p.get("PrimaryLocation"), p.get("PostedDate"),
                            f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{p['Id']}", extra_loc=places,
                            country_hint=p.get("PrimaryLocationCountry") or "", remote_search=p.get("WorkplaceTypeCode") == "ORA_REMOTE",
                            read_from=API.format(host) + f"recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;"
                                                         f"Id=%22{p['Id']}%22,siteNumber={site}")

        def pages(word):
            offset = 0
            while True:
                finder = f"siteNumber={site},limit={PAGE},offset={offset},sortBy=POSTING_DATES_DESC"
                if word:
                    finder += f",keyword=%22{quote(' '.join(str(word).split()))}%22"
                data = fetch_json(ctx, API.format(host) + "recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
                                                          f"&finder=findReqs;{finder}")
                rows = ((listed(data, "items") or [{}])[0]).get("requisitionList") or []
                limit = (ctx.now.date().toordinal() - ctx.hours / 24 - 1)
                yield collect(ctx, name, rows, make), len(rows) < PAGE or all(_posted_before(r, limit) for r in rows)
                offset += PAGE
        return newest_first(ctx, pages, entry.get("keywords"), int(entry.get("max_results") or 300))

    def read(self, job, ctx):
        try:
            d = (fetch_json(ctx, job["read_from"]).get("items") or [{}])[0]
        except SourceError as e:
            if "HTTP 404" in str(e):
                return "closed"
            ctx.report.could_not_read(self.label, str(e))
            return "failed"
        parts = ("ExternalDescriptionStr", "ExternalQualificationsStr", "ExternalResponsibilitiesStr")
        job.update(desc="\n\n".join(paragraphs(d.get(k)) for k in parts if d.get(k)), type=d.get("JobSchedule") or "")
        return "ok" if job["desc"] else "failed"
