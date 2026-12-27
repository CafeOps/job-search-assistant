"""Is there a newer version of the kit? LinkedIn and the job sites change their pages now and then, and an old copy slowly stops finding jobs."""
from __future__ import annotations

import re
from pathlib import Path

HOME = "https://github.com/CafeOps/job-search-assistant"
NUMBER = "https://raw.githubusercontent.com/CafeOps/job-search-assistant/main/VERSION"
_FILE = Path(__file__).resolve().parents[2] / "VERSION"
MINE = _FILE.read_text(encoding="utf-8").strip() if _FILE.exists() else ""


def _parts(version):
    return tuple(int(x) for x in re.findall(r"\d+", version)[:3])


def check(client, status, day):
    """Ask GitHub for the newest number, at most once a week. -> what to remember in status.json. day: today, as a date."""
    old = status.get("update") or {}
    if str(old.get("asked", "")) > day.fromordinal(day.toordinal() - 7).isoformat():
        return old
    code, body = client.get(NUMBER)
    found = re.fullmatch(r"\s*(\d+\.\d+\.\d+)\s*", body or "") if code == 200 else None
    return {"asked": day.isoformat(), "newest": found.group(1) if found else old.get("newest", "")}


def is_newer(kit):
    """Is the copy in this folder newer than this one?"""
    try:
        return _parts((Path(kit) / "VERSION").read_text(encoding="utf-8")) > _parts(MINE)
    except (OSError, ValueError):
        return False


def line(update):
    """-> one line for the user, or '' when this copy is the newest."""
    newest = (update or {}).get("newest", "")
    if not (MINE and newest and _parts(newest) > _parts(MINE)):
        return ""
    stay = "your answers and lists stay"
    if (_FILE.parent / "profile" / "scanner-config.json").exists():             # the first version kept them in here
        stay = f"copy your folder {_FILE.parent / 'profile'} into the new one before you delete this one"
    return f"A newer version of this kit is out: {newest} (you have {MINE}). Download it again from {HOME} and {stay}."
