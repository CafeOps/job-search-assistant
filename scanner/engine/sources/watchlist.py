"""The employers the user picked, each read from its own job system."""
from __future__ import annotations

from .base import BOARDS, Source, SourceError


class Watchlist(Source):
    name, label, rank = "watchlist", "Watchlist", 0

    def active(self, settings):
        return bool(settings.watchlist)

    def find(self, ctx):
        jobs = {}
        for entry in ctx.settings.watchlist:
            name, board = entry.get("company") or entry.get("slug") or "?", BOARDS.get(str(entry.get("ats", "")).lower())
            if not board:
                ctx.report.problem(f"Watchlist: '{name}' has an unknown job system '{entry.get('ats')}'.", "watchlist: unknown job system")
                continue
            missing = [f for f in board.fields if not entry.get(f)]
            if missing:
                ctx.report.problem(f"Watchlist: '{name}' is missing {', '.join(missing)}.", f"watchlist {board.name}: field missing")
                continue
            ctx.progress(f"Reading {name}...")
            me = f"watchlist: {name}"
            ctx.hours = ctx.window(me)
            try:
                found = board.find_at(entry, ctx)
            except SourceError as e:
                found = e.jobs
                ctx.report.incomplete.add(me)
                how_much = "only a part" if found else "nothing"
                ctx.report.problem(f"Watchlist: {name} ({board.label}) gave {how_much}: {e}.", f"watchlist {board.name}: {e}")
            except Exception as e:      # one broken employer must not stop the scan
                found = []
                ctx.report.incomplete.add(me)
                ctx.report.problem(f"Watchlist: {name} ({board.label}) failed: {type(e).__name__}: {e}",
                                   f"watchlist {board.name}: {type(e).__name__}")
            for j in found:
                j.setdefault("found_by", me)
                j.update(look_back=ctx.hours, chosen=True)
                jobs[j["id"]] = j
            ctx.report.searches.append({"search": me, "found": len(found), "new": len(found), "status": 0 if me in ctx.report.incomplete else 200})
        return list(jobs.values())
