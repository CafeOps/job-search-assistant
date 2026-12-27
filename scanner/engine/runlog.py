"""The run log: what every scan did and why, one JSON object per line, in scan/log/YYYY-MM.jsonl.

It stays on the user's computer. Three kinds of lines:
  run       one per scan: how long it took, how many listings, how many pages LinkedIn refused, problems
  search    one per search: how many jobs it found, and how many of those became picks
  job       one per new listing: picked or not, and the rule that decided. Never the posting's text
  answer    the user's yes or no on a pick
  settings  a rule changed since the last scan: the old and the new value"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path


class RunLog:
    def __init__(self, folder, keep_days=180):
        self.folder, self.keep_days = Path(folder), keep_days

    def add(self, lines, when=None):
        """Append lines (dicts with a 'kind')."""
        when = when or dt.datetime.now(dt.timezone.utc)
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / f"{when:%Y-%m}.jsonl", "a", encoding="utf-8") as f:
            for line in lines:
                f.write(json.dumps({"at": when.isoformat(timespec="seconds"), **line}, ensure_ascii=False) + "\n")

    def lines(self, days=30, now=None):
        """Every line of the last days, oldest first. A damaged line is skipped."""
        now = now or dt.datetime.now(dt.timezone.utc)
        since = (now - dt.timedelta(days=days)).isoformat(timespec="seconds")
        out = []
        for f in sorted(self.folder.glob("*.jsonl")) if self.folder.is_dir() else []:
            if f.stem < since[:7]:
                continue
            for raw in f.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    line = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(line, dict) and line.get("at", "") >= since:
                    out.append(line)
        return out

    def prune(self, now=None):
        now = now or dt.datetime.now(dt.timezone.utc)
        oldest = f"{now - dt.timedelta(days=self.keep_days):%Y-%m}"
        for f in self.folder.glob("*.jsonl") if self.folder.is_dir() else []:
            if f.stem < oldest:
                f.unlink()
