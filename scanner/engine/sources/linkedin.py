"""LinkedIn's public job pages, through linkedin_jobs.py (which also works alone)."""
from __future__ import annotations

import re

from linkedin_jobs import LinkedIn, explain, says_remote

from ..jobs import absorb, make_job
from .base import Source

SEARCH_SHARE = 0.5      # at most half of the scan's time goes to searching, so there is time left to read
NEWEST = 48             # hours


def job_from(card, found_by, remote=False, in_range=False, chosen=False):
    """maybe_remote: found in a search for remote work. LinkedIn doesn't check that, so the posting's own words have to.
    in_range: found around a town, within the distance the user set. LinkedIn does check that.
    chosen: at an employer that the user named."""
    return make_job("linkedin", "", card["id"], card["title"], card["company"], card["location"],
                    card.get("posted", ""), card["link"], maybe_remote=remote, in_range=in_range, chosen=chosen, found_by=found_by)


def take_page_words(job, page):
    """An alert email can be made up, so LinkedIn's own page wins. The email's "(Remote)" stays: the page doesn't say it there."""
    style = re.search(r"\s*\((?:remote|hybrid|on-?site)\)\s*$", job["location"], re.I)
    job.update({k: page[k] for k in ("title", "company", "location") if page.get(k)})
    if style and page.get("location"):
        job["location"] += " " + style.group().strip()


class LinkedInSource(Source):
    name, label = "linkedin", "LinkedIn"
    rank, needs_reading = 2, True

    def active(self, settings):
        return bool(self.plan(settings))

    @staticmethod
    def plan(s):
        """-> the searches to run, as (label, arguments). Employers come first: they are the most exact."""
        li, out = s.linkedin, []
        # "pages" once meant pages of 10. One request now brings 60, so 6 old pages are 1.
        pages, employers = max(1, -(-int(s.pages) // 6)), [str(x) for x in li.get("employers") or []]
        for where in s.linkedin_searches():
            tag = where["location"] + (" (remote)" if where["remote"] else "")
            for i in range(0, len(employers), 10):
                some = employers[i:i + 10]
                out.append((f"employers {i + 1} to {i + len(some)} | {tag}", {**where, "companies": some, "pages": max(pages, 2)}))
            out += [(f"{word} | {tag}", {**where, "keyword": str(word), "pages": pages}) for word in s.keywords]
        return out

    def find(self, ctx):
        li = LinkedIn(ctx.client, ctx.lookups)
        plan, jobs, skipped = self.plan(ctx.settings), {}, []
        # A run that stopped early starts the next one where it stopped, so no search is always the last.
        start = next((i for i, (tag, _) in enumerate(plan) if tag == ctx.lookups.get("resume")), 0)
        plan = plan[start:] + plan[:start]
        ctx.lookups.pop("resume", None)
        with ctx.client.at_most(ctx.settings.max_minutes * 60 * SEARCH_SHARE):
            for n, (tag, args) in enumerate(plan, 1):
                near = not args["remote"] and bool(args["distance"] or "," in args["location"])
                ctx.progress(f"LinkedIn search {n} of {len(plan)}: {tag} ({len(jobs)} listings so far)")
                r = li.search(hours=ctx.hours, **args)
                if r["more"] and r["status"] == 200 and ctx.hours > 2 * NEWEST:
                    # LinkedIn shows the 60 it likes best out of two weeks. The newest may not be among them, and those have the fewest applicants.
                    have = {c["id"] for c in r["jobs"]}
                    r["jobs"] += [c for c in li.search(hours=NEWEST, **args)["jobs"] if c["id"] not in have]
                fresh = [c for c in r["jobs"] if c["id"] not in jobs]
                for c in r["jobs"]:         # every search that found a job gets the credit, not only the first
                    j = job_from(c, tag, r["remote"], near, bool(args.get("companies")))
                    absorb(jobs.setdefault(c["id"], j), j)
                ctx.report.received(self.label, len(r["jobs"]))
                ctx.report.searches.append({"search": tag, "found": len(r["jobs"]), "new": len(fresh), "status": r["status"],
                                            **({"more": True} if r["more"] else {})})
                if r["warning"]:
                    code = "LinkedIn search warning: " + r["warning"].split("'")[0].split(":")[0]
                    ctx.report.problem(f"LinkedIn search '{tag}': {r['warning']}", code)
                if r["status"] != 200:
                    skipped.append((tag, r["status"]))
        if skipped:
            ctx.lookups["resume"] = skipped[0][0]
            ctx.report.incomplete.add(self.name)
            ctx.report.problem(f"LinkedIn: {len(skipped)} of {len(plan)} searches were cut short "
                               f"({explain(skipped[0][1])}). The next scan starts with them.",
                               f"LinkedIn searches cut short {len(skipped)}/{len(plan)}: {explain(skipped[0][1])}")
        if plan and not jobs and not skipped:
            ctx.report.problem("LinkedIn: every search came back empty. Check the keywords and places.", "LinkedIn all searches empty")
        return list(jobs.values())

    def read(self, job, ctx):
        state, status, d = LinkedIn(ctx.client).read(job["id"].split(":")[-1])
        if "job alert email" in str(job.get("found_by")):
            take_page_words(job, d)
        if state == "failed":
            ctx.report.could_not_read(self.label, explain(status) if status != 200 else "the page had no description")
            return state
        if state == "ok":
            job.update(desc=d["description"], seniority=d["level"], type=d["type"], salary_box=d["pay"],
                       applicants=d["applicants"], ago=d["ago"])
            if says_remote(job["title"], job["location"], job["desc"]):
                job["remote_search"] = True
        return state
