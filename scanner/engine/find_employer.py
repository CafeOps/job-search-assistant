"""From an employer's name or careers link to a watchlist entry that works.

Names are looked up in an open list of about 210,000 employers and their job systems (public domain, kept by the ats-scrapers
project on GitHub). The list is downloaded once a month, so nobody learns which employers the user looks for."""
from __future__ import annotations

import csv
import html
import io
import re
import socket
import time
import urllib.parse
from pathlib import Path

from linkedin_jobs import LinkedIn

from .jobs import norm_company

from .sources import BOARDS, SourceError
from .sources.base import reason

MORE = re.compile(r"""href=["']([^"'#]+)["'][^>]*>(?:(?!</a>).)*?"""
                  r"""(?:career|jobs?\b|openings|vacanc|opportunit|join us|work (?:with|at))""", re.I | re.S)


def recognise(text: str) -> list[tuple[str, dict]]:
    """The job systems named in a link or a page -> [(ats, fields)]."""
    text = html.unescape(text).replace("\\/", "/")
    return [(name, fields) for name, board in sorted(BOARDS.items()) for fields in [board.entry_from(text)] if fields]


def behind(host, resolve=socket.gethostbyname_ex):
    """The job system that a careers address leads to on the internet's address book. careers.city.example is the city's own name, but
    it points to SuccessFactors. -> [(ats, fields)]."""
    try:
        names = [n.lower() for part in resolve(host)[:2] for n in ([part] if isinstance(part, str) else part)]
    except OSError:
        return []
    return [(name, {"host": host}) for name, board in BOARDS.items() if board.dns and any(n.endswith(board.dns) for n in names)]


def look(link, client):
    """The link itself, where its address leads, then its page, then the careers links on that page. -> [(ats, fields)]."""
    found = recognise(link) or behind(urllib.parse.urlparse(link).netloc)
    if found:
        return found
    status, page = client.get(link)
    if status != 200:
        raise SourceError(f"the page did not open: {reason(status, 'link')}")
    found = recognise(client.last_url) or recognise(page)       # many careers addresses only forward to the job system
    for more in list(dict.fromkeys(MORE.findall(page)))[:4] if not found else []:
        status, page = client.get(urllib.parse.urljoin(link, html.unescape(more)))
        found = (recognise(more) or recognise(client.last_url) or behind(urllib.parse.urlparse(client.last_url).netloc)
                 or (recognise(page) if status == 200 else []))
        if found:
            break
    return found


LIST, LIST_DAYS = "https://storage.stapply.ai/jobs/v1/companies.csv", 30


def employer_list(ctx, folder) -> list[dict]:
    """-> the rows of the open list whose job system the scan can read. Raises SourceError."""
    file = Path(folder) / "employers.csv"
    if not file.exists() or time.time() - file.stat().st_mtime > LIST_DAYS * 86400:
        ctx.progress("Getting the list of employers (21 MB, once a month)...")
        status, body = ctx.client.get(LIST)
        if status == 200 and body.startswith("ats,"):
            file.parent.mkdir(parents=True, exist_ok=True)
            with open(file, "w", encoding="utf-8", newline="") as f:
                f.write(body)
        elif not file.exists():
            raise SourceError(f"the list of employers could not be downloaded: {reason(status, 'address')}")
    return [r for r in csv.DictReader(io.StringIO(file.read_text(encoding="utf-8"))) if r.get("ats") in BOARDS and r.get("name")]


def _watchlist_fields(row):
    """What a watchlist entry for a row of the employer list needs, or None."""
    found = dict(recognise(row["url"])).get(row["ats"])
    if found:
        return found
    if BOARDS[row["ats"]].fields == ("host",) and "." in row["slug"]:
        return {"host": row["slug"]}
    return None


def by_name(name: str, rows: list[dict], most: int = 8) -> list[dict]:
    """-> watchlist entries for employers with this name, the closest first."""
    wanted = norm_company(name)
    if not wanted:          # "&" names nobody
        return []
    close = []
    for r in rows:
        theirs = norm_company(r["name"])
        if not re.search(r"(?<!\w)" + r"(?!\w).*(?<!\w)".join(map(re.escape, wanted.split())) + r"(?!\w)", theirs):
            continue
        fields = _watchlist_fields(r)
        if fields:
            closeness = (theirs != wanted, not theirs.startswith(wanted), len(theirs))
            close.append((closeness, {"company": r["name"], "ats": r["ats"], **fields}))
    return [entry for _, entry in sorted(close, key=lambda x: x[0])[:most]]


def on_linkedin(link: str, company: str, ctx) -> str | None:
    """The employer's exact name on LinkedIn, for linkedin.employers, or None. The name comes from the user or the address."""
    host = urllib.parse.urlparse(link if "://" in link else "https://" + link).netloc.lower()
    parts = [p for p in host.split(".") if p not in ("www", "careers", "career", "jobs", "job", "work", "en")]
    hit = LinkedIn(ctx.client).company(company or (parts[0] if parts else ""))
    return hit["name"] if hit else None


def find(link: str, company: str, ctx) -> tuple[dict, list[dict]]:
    """-> (watchlist entry, jobs found). Raises SourceError with a message for the user."""
    if "://" not in link:
        link = "https://" + link
    tried = []
    for ats, fields in look(link, ctx.client):
        own_site = not recognise(link)      # else the address is the job system's, not the employer's
        site = urllib.parse.urlparse(link).netloc.replace("www.", "")
        entry = {"company": company or (site if own_site else fields.get("slug", site).split("/")[0]), "ats": ats, **fields}
        try:
            return entry, BOARDS[ats].find_at(entry, ctx)
        except SourceError as e:
            tried.append(f"{BOARDS[ats].label}: {e}")
    if tried:
        raise SourceError("a job system was found, but its feed did not answer (" + "; ".join(tried) + ")")
    raise SourceError("this site doesn't use a job system the scan can read (" + ", ".join(b.label for b in BOARDS.values()) + ")")
