"""Who the user already knows at an employer, from the connections file that LinkedIn lets people download.

Only employers and job titles are used in the digest. Names stay on the computer and are shown on request (--who)."""
from __future__ import annotations

import csv
import io
from pathlib import Path

from .jobs import norm_company

FILES = ("Connections.csv", "connections.csv")


def find_file(settings, data_folder) -> Path | None:
    """The file named in the settings, else Connections.csv in the data folder or its source folder. -> Path or None."""
    named = settings.raw.get("connections_file")
    places = [Path(str(named)).expanduser()] if named else [Path(data_folder) / sub / f for sub in ("", "source") for f in FILES]
    for place in places:
        full = place if place.is_absolute() else Path(data_folder) / place
        if full.is_file():
            return full
    return None


def read(path) -> dict[str, list[tuple[str, str]]]:
    """-> {employer: [(name, job title)]}. LinkedIn puts a few lines of notes above the table."""
    lines = Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    start = next((i for i, line in enumerate(lines) if "Company" in line and "Position" in line), None)
    people = {}
    if start is not None:
        for row in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
            employer = norm_company(row.get("Company"))
            if employer:
                name = f"{row.get('First Name') or ''} {row.get('Last Name') or ''}".strip()
                people.setdefault(employer, []).append((name, (row.get("Position") or "").strip()))
    return people


def note(job: dict, people: dict) -> str | None:
    """A line for the digest, or None."""
    known = people.get(norm_company(job["company"])) or []
    if not known:
        return None
    titles = list(dict.fromkeys(title for _, title in known if title))[:2]
    return (f"You know {len(known)} {'person' if len(known) == 1 else 'people'} there"
            + (f" ({'; '.join(titles)})" if titles else "") + ". Ask them before you apply.")
