"""A second look at the picks by the user's own local AI, when they switched it on ("local_ai" in the settings).

It reads each pick next to about.txt and says yes, maybe or no with a reason. It only sorts and comments: a job it doesn't like is
still in the digest, because small models are often wrong. Nothing leaves the computer unless the user points it elsewhere."""
from __future__ import annotations

from pathlib import Path

from rate_jobs import LocalModel, NoAnswer, rate_one

RANK = {"yes": 0, "maybe": 1, "no": 2}


def rank(j):
    """A yes only moves a job up when the words it quotes are really in the posting."""
    fit = j.get("fit") or {}
    return RANK.get(fit.get("fit"), 1) if fit.get("checked") or fit.get("fit") != "yes" else 1


MOST, MINUTES = 25, 8


def add(jobs, cfg, folder, report, progress, clock, ask=None):
    """Fill in j["fit"] for each job, as far as the time goes. ask: a stand-in for the model, for tests."""
    about = Path(folder) / str(cfg.get("about") or "about.txt")
    if not about.exists():
        report.problem(f"Local AI: write {about} first (who you are, what you want, what you refuse).", "local AI: no about file")
        return
    person, started = about.read_text(encoding="utf-8-sig", errors="replace"), clock()
    try:
        model = ask or LocalModel(str(cfg.get("url") or ""), str(cfg.get("model") or ""), think=bool(cfg.get("think")))
        for n, j in enumerate(jobs[:MOST], 1):
            if clock() - started > MINUTES * 60:
                break
            progress(f"Your local AI reads pick {n} of {min(len(jobs), MOST)}: {j['title']}")
            j["fit"] = rate_one(j, person, model)
    except NoAnswer as e:
        report.problem(f"Local AI: {e}. The picks below come without its opinion.", "local AI: no answer")
