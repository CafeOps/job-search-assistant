"""Where the setup stands and which one guide to read next. Reads <data folder>/PROGRESS.md and changes nothing.

  <python> tools/next_step.py

setup_check.py prints the same line, so an assistant that starts a new session opens one guide instead of all of them.
The stages and what counts as done are described in AGENTS.md."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

STEPS = [("setup", "stage 1, the computer check", "AGENTS.md"),
         ("harvest", "stage 2, finding old documents", "docs/02-document-harvest.md"),
         ("persona", "the persona build", "docs/persona/README.md"),        # once begun, it holds the interview
         ("intake", "stage 3, the interview", "docs/01-intake-interview.md"),
         ("rules", "stage 4, the resume rules", "docs/03-resume-rules.md"),
         ("resume", "stage 5, the resume", "docs/03-resume-rules.md"),
         ("scan", "stage 6, the daily scan", "docs/06-daily-scan.md"),
         ("email", "stage 6, the daily email", "docs/09-tool-setup.md")]
STAGES = {key for key, _, _ in STEPS}
UNFINISHED = ("not started", "not set up", "needs", "in progress", "waiting", "pending", "to do", "listed", "phase", "draft",
              "config drafted", "dry run", "configured", "test received", "scheduled")
PERSONA_RUNNING = ("sweep", "interview", "coverage")     # an optional track: it only counts once it has begun


def statuses(text):
    """'- scan: tested 2027-02-01     (notes)' -> {"scan": "tested 2027-02-01"}."""
    found = re.findall(r"^- ([a-z]+):[ \t]*(.*)$", text, re.M)
    return {key: re.sub(r"(?:^|\s{2,})\(.*$", "", value).strip().lower() for key, value in found}


def untouched(now, stages):
    """Has none of these stages begun?"""
    return all(value.startswith("not s") for key, value in now.items() if key in stages)


def next_step(text):
    """-> (what, guide), or None when nothing is pending."""
    now = statuses(text)
    if now.get("intake", "").startswith("quick start (five") and now.get("scan", "").startswith(("tested", "not wanted")):
        return "the rest of the interview (AGENTS.md, quick start, step 5)", "docs/01-intake-interview.md"
    for key, what, guide in STEPS:
        value = now.get(key, "")
        if key == "persona":
            if value.startswith(PERSONA_RUNNING):
                return what, guide
            continue
        old_paper = key == "resume" and value.startswith("imported") and now.get("rules", "").startswith("confirmed")
        if not value or value.startswith(UNFINISHED) or old_paper:
            if key == "rules" and value.startswith("to do"):        # they chose "all of it", and the job list came first
                return 'the resume ("Resume and LinkedIn", from step 2 on)', "AGENTS.md"
            return what, guide
    return None


def describe(data):
    """The line that says what comes next, for the data folder."""
    file = Path(data) / "PROGRESS.md"
    config = Path(data) / "scanner-config.json"
    text = file.read_text(encoding="utf-8", errors="replace") if file.exists() else ""
    now = statuses(text)
    if untouched(now, STAGES) and config.exists() and (not file.exists() or '"_answers"' in config.read_text(encoding="utf-8", errors="replace")):
        return ("Next: this user already finds jobs with scanner/start.py. Keep scanner-config.json as it is and don't ask again "
                "what it answers. Then start at stage 0 in AGENTS.md for the rest.")
    if not file.exists():
        return "Next: a new user. Start at stage 0 in AGENTS.md."
    if now.get("setup", "").startswith("done") and untouched(now, STAGES - {STEPS[0][0]}):
        return ("Next: a new user. The computer is ready. They said already what they want? Go straight there. Otherwise ask: "
                "the four choices in AGENTS.md.")
    step = next_step(text)
    if step:
        return f"Next: {step[0]}. Read {step[1]}, and no other guide yet."
    return "Next: nothing is pending. Help with what the user asks. For what is due today run tools/pipeline.py."


if __name__ == "__main__":
    print(describe(paths.data_dir()))
