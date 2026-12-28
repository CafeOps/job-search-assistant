"""LinkedIn's own job alert emails. LinkedIn picks the jobs and sends them, so nothing has to be searched.

The user sets up alerts on LinkedIn, and the scan reads those emails: from the mailbox (read only, only mail
from the alert addresses) or from files saved in <data folder>/scan/alerts/."""
from __future__ import annotations

import re

from .. import mailbox
from ..jobs import make_job
from .base import Source, SourceError

SENDERS = ("jobalerts-noreply@linkedin.com", "jobs-listings@linkedin.com")
_LINK = re.compile(r"^.*linkedin\.com/(?:comm/)?jobs/view/(?:[^/?\s]*-)?(\d{6,}).*$", re.M)
_RULE = re.compile(r"^-{20,}\s*$", re.M)
# Lines LinkedIn puts between the location and the link.
_EXTRA = re.compile(r"\b(?:connections?|alum(?:ni)?|applicants?|followers?)\b|actively (?:hiring|recruiting)|apply with|"
                    r"easy apply|^promoted|^be an early|^new$|(?:/|\ban?)\s*(?:yr|year|hr|hour|month)\b|^(?:hybrid|remote|on-?site)$|"
                    r"^view job\W*$|^\W*$", re.I)


def parse_linkedin(body):
    """The text of one alert email -> [(job id, title, company, location)]. The rest of each link is dropped:
    it holds private sign-in codes."""
    out, seen = [], set()
    for block in _RULE.split(body or ""):
        start = 0
        for link in _LINK.finditer(block):
            lines = [x.strip() for x in block[start:link.start()].splitlines() if x.strip()]
            start = link.end()
            while lines and _EXTRA.search(lines[-1]):
                lines.pop()
            if len(lines) >= 3 and link.group(1) not in seen:
                seen.add(link.group(1))
                out.append((link.group(1), *lines[-3:]))
    return out


class JobAlerts(Source):
    # The jobs are LinkedIn jobs: they get LinkedIn ids, so a job found both ways is kept once and read the same way.
    name, label, rank = "job_alerts", "Job alert emails", 2

    def active(self, settings):
        return settings.alerts_on

    def find(self, ctx):
        cfg = ctx.settings.job_alerts
        ctx.progress("Reading job alert emails...")
        days = max(2, int(ctx.hours / 24) + 1)
        try:
            messages = mailbox.open_box(ctx.settings, ctx.alerts_folder).messages(tuple(cfg.get("senders") or SENDERS), days)
        except mailbox.MailError as e:
            raise SourceError(str(e)) from None
        jobs, unread, fake = {}, 0, 0
        for sent, body in messages:
            if body is None:
                fake += 1
                continue
            found = parse_linkedin(body)
            unread += not found
            for job_id, title, company, place in found:
                j = make_job("linkedin", "", job_id, title, company, place, sent.isoformat(),
                             f"https://www.linkedin.com/jobs/view/{job_id}/", found_by="job alert email")
                j["flags"].append("from your LinkedIn job alert: the date is the day of the email")
                jobs.setdefault(j["id"], j)
        ctx.report.received(self.label, len(jobs))
        ctx.report.searches.append({"search": "job alert email", "found": len(jobs), "new": len(jobs), "status": 200})
        if fake:
            ctx.report.problem(f"Job alert emails: {fake} skipped. Your mail service says they are not from who they claim to be. "
                               "If you forward them, have LinkedIn send them straight to this mailbox.",
                               "alert emails: sender check failed")
        if not messages:
            ctx.report.problem(f"Job alert emails: none arrived in the last {days} days. Check that your alerts are on: "
                               "linkedin.com/jobs/jam", "alert emails: none arrived")
        elif unread and unread == len(messages) - fake:
            ctx.report.problem("Job alert emails: they arrived, but no jobs could be read from them. The layout may have changed.",
                               "alert emails: layout not understood")
        return list(jobs.values())
