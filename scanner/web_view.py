"""What the page in the browser says and shows. web.py has the server, its safety checks, the state and the routes. This
file turns what the program knows into words, cards and tables for the page:
  for_page()   a line of the program in the words of the page
  card()       a job that fits, and newest_list() with the rest of the last list
  form(), preview(), health(), applications(), privacy()   what the four tabs show
  WebTalk      the conversation of start.py: a question goes to the page and waits there for its answer
  Refused      what the person asked for can't be done, and why

Nothing is decided or sent here, and nothing here knows about requests. Words from job ads stay plain text all the way,
and a link comes from the job itself, never out of such words."""
from __future__ import annotations

import contextlib
import datetime as dt
import re
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable
from urllib.parse import unquote, urlsplit

import start
from engine import insights, newer
from engine.digest import _address, _close, _line, _pick, _some
from engine.runlog import RunLog
from engine.settings import Settings, load_config
from engine.store import Store, load, patiently
import pipeline

if TYPE_CHECKING:
    from web import App

EXAMPLES = start.HERE.parent / "examples" / "searches"
QUESTION = {key: question for key, question, *_ in start.QUESTIONS}
KEYS = [*QUESTION, "title_words"]
CHOICES = {"remote": ["no", "yes", "only remote"], "hours": ["both", "full-time", "part-time"],
           "temporary": ["yes", "no"]}
AT, EXPERIENCE = "At what time every day?", "In a few words: what is your experience?"       # as start.py asks them
# Words that only fit the window or somebody who knows the program, and what the page says instead. A test checks that
# they are still in use.
WINDOW_WORDS = {
    " (yes or no)": "",
    "Enter keeps what you typed": "If not, leave it as it is",
    "Which money is that?": "Which money is the least pay in?",
    "Or press Enter to leave pay out.": "Or leave it empty to leave pay out.",
    "The lines above say why.": "The black window says why.",
    "5 in the menu changes it later.": "You can change it under Daily & privacy.",
    "Choose 5 here and type stop.": "Switch the daily search off, above.",
    "Choose 3 to leave it out.": "You can leave it out under Search.",
    "After a list, say for example: 1 yes, 2 no, too junior.": "Click Good fit or Not for me under a job.",
    " To get them by email: docs/09-tool-setup.md": "",
    "Local AI: ": "An AI on this computer: ",
    "already sent": "shown to you before",
    "read before": "looked at before",
    "already queued": "waiting for their turn",
    "under hourly floor": "too little pay",
    "under pay floor": "too little pay",
    "the pay is under your floor": "it pays less than you asked for",
    "Pay range crosses your floor: the bottom is under it, the top is not.":
        "The pay starts below what you asked for, and can go above it.",
    "Only a starting figure is posted, and it is under your floor.":
        "The ad only says what the pay starts at, and that is below what you asked for.",
    "not compared with your floor": "not compared with what you asked for",
    "Then say a larger distance, or add the town to location_words": "Then type a larger distance under Search",
    "The next scan": "The next search",
    "Another scan": "Another search",
}
# The same for words with a number or a name in them.
PATTERNS = (
    (r" \(HTTP \d+\)", ""),
    (r" \(lock file .*\)(?=\.)", ""),
    (r" \(docs/[^)]*\)", ""),
    (r"\b[Aa] (?:full )?posting\b", "an ad"),
    (r"\b(?:full )?posting(s?)\b", r"ad\1"),
    (r"\blisting(s?)\b", r"job\1"),
    (r"^(\d+) location\b", r"\1 too far away"),
    (r"^TO DO \(.*\)$", "TO DO"),
    (r"^1 applications", "1 application"),
    (r"^From linkedin:", "From LinkedIn:"),
    (r"^The first review comes at (\d+ applications)", r"After \1 it says here if something should change"),
)
SIGNS = {"GBP": "\u00a3", "EUR": "\u20ac", "USD": "$"}
# The parts of a digest that the page shows folded, below the jobs that fit.
MORE = ("JUST MISSED", "MORE AT THE EMPLOYERS YOU NAMED", "ALSO A MATCH", "COULD NOT CHECK")

# Names that people and their routers give to things at home or at work. No public website has one.
AT_HOME = (".local", ".localdomain", ".lan", ".home", ".home.arpa", ".corp", ".internal", ".intranet", ".private", ".fritz.box")
OLD_JOBS = ("This page showed something old: the jobs that you look for were changed in another tab or window. Your new title words "
            "don't belong to them, so nothing was saved. Under Search you see the newest answers now. Change the words there.")

# Letters that nobody sees and that turn the words around them. The page takes them out too.
TURNING = re.compile("[\u202a-\u202e\u2066-\u2069]")

Json = dict[str, Any]


class Refused(Exception):
    """A request that can't be done: the status for the browser, and a plain sentence for the person. out_of_date: the page
    showed something that has changed since."""

    def __init__(self, status: int, words: str, out_of_date: bool = False) -> None:
        super().__init__(words)
        self.status, self.out_of_date = status, out_of_date


# ---------- from the words of the window to the page ----------

def for_page(text: str) -> str:
    """A line of the program in the words of the page. Not for words from an ad: those stay as they are."""
    for window, page in WINDOW_WORDS.items():
        text = text.replace(window, page)
    for pattern, page in PATTERNS:
        text = re.sub(pattern, page, text)
    return text.strip()


def readable(text: str) -> str:
    """2026-12-26 -> 26 December 2026"""
    def day(found: re.Match) -> str:
        with contextlib.suppress(ValueError):
            date = dt.date.fromisoformat(found[0])
            return f"{date.day} {date:%B %Y}"
        return found[0]
    return re.sub(r"\b\d{4}-\d\d-\d\d\b", day, text)


def with_signs(text: str) -> str:
    """17.50 GBP -> \u00a317.50"""
    return re.sub(r"([\d.,]*\d) (GBP|EUR|USD)\b", lambda found: SIGNS[found[2]] + found[1], text)


def one_line(typed: Any) -> str:
    """What came from the page, as one line that can be saved. Half a character, which JSON allows, can't be."""
    return " ".join(str(typed or "").encode("utf-8", "replace").decode("utf-8").split())


# ---------- jobs and lists ----------

def blocks(text: str) -> list[Json]:
    """A report -> its parts, each with its first line and the lines below it."""
    parts = [part.splitlines() for part in re.split(r"\n\s*\n", text.strip())]
    return [{"head": for_page(head), "lines": [for_page(re.sub(r"^\s*- ", "", line)) for line in lines]}
            for head, *lines in parts]


def address(job: Json) -> str:
    """The link of a job, or "". Stricter than in the digest, because it is one click away here: only a full name of a
    website, without letters that nobody can see and the browser leaves out."""
    link = _address(job)
    site = urlsplit(link)
    host = unquote(site.hostname or "")
    as_a_browser_reads_it = unicodedata.normalize("NFKC", host).lower()
    at_home = f".{as_a_browser_reads_it}".endswith(AT_HOME) or "@" in site.netloc
    return link if re.fullmatch(r"[\w-]+(\.[\w-]+)+", host) and not at_home else ""


def named(job: Json, more: str = "") -> Json:
    """A job of a short list, as words and a link."""
    words = f"{job['title']} - {job['company']} ({job['location'] or 'place unknown'}){more}"
    return {"text": words, "link": address(job)}


def short_list(jobs: list[Json]) -> list[Json]:
    """Enough of them to get the idea."""
    return [named(j) for j in jobs[:15]]


def in_lists(jobs: list[Json]) -> dict[tuple, Json]:
    """How the digest writes each job in its lists, and what the page shows for it. So nobody has to look for the link
    between words that a stranger wrote."""
    out = {}
    for j in jobs:
        line = _some([j], 1)[0]
        note = for_page(line[len(_line(j)):])
        out[(line,)] = named(j, f" {note}" if note else "")
        if j.get("near_miss"):
            out[tuple(_close([j], [], 1)[1:-1])] = named(j, f": {for_page(j['near_miss'])}")
    return out


def read_digest(text: str, known: dict[tuple, Json]) -> Json:
    """A digest -> the parts that the page needs. The jobs that fit come from the log and are not read here. known: what
    in_lists() made of the jobs of this scan. A line that is not in there gets no link."""
    def first(pattern: str) -> str:
        found = re.search(pattern, text, re.M)
        return found[1] if found else ""

    reasons = first(r"listings checked; rejected: (.*)\.$").split(", ")
    before = [reason for reason in reasons if reason.endswith(" already sent")]
    out = {"day": first(r"^Job scan (\S+?):"),
           "fits": first(r"^Job scan \S+?: (\d+) picks?\."),
           "checked": first(r"^(\d+) listings checked;"),
           "seen": before[0].split()[0] if before else "",
           "left_out": ", ".join(for_page(why) for why in reasons if why != "none" and why not in before),
           "waiting": for_page(first(r"^(\d+ more .* waiting to be opened.*)$")),
           "batch": first(r"^Batch: (\S+)"),
           "problems": [], "more": []}
    for part in re.split(r"\n\s*\n", text):
        head, *lines = part.splitlines() or [""]
        if head.startswith("SCAN PROBLEMS"):
            out["problems"] = [for_page(line[2:]) for line in lines]
        elif head.startswith(MORE):
            pairs = [pair for pair in zip(lines, [*lines[1:], ""]) if pair[0].startswith("- ")]
            jobs = [known.get(pair) or known.get(pair[:1]) or {"text": pair[0][2:], "link": ""} for pair in pairs]
            out["more"].append({"head": head.split(" (")[0].capitalize(), "jobs": jobs})
    return out


def card(x: Json, details: Json, s: Settings) -> Json:
    """One job that fits, in the words of the digest. x: its line in the log. details: what details_of() found."""
    link = address({**x, "no_link": x.get("no_link") or details.get("no_link")})
    job = {**details, "no_link": not link, "seniority": "", "posted": readable(details.get("posted", ""))}
    said = _pick(x["number"], job, s, "")[1:-1] if details else [f"Where: {x['location']}"]
    lines = [line.partition(": ") for line in said]
    flags = [words for label, _, words in lines if label == "Flag"] if details else x.get("notes", [])
    return {**{key: x[key] for key in ("id", "run", "title", "company")}, "link": link,
            "facts": [[label, re.sub(r"  \(source: .*\)$", "", words)] for label, _, words in lines
                      if label not in ("Flag", "Link")],
            "flags": [for_page(words) for words in flags]}


def details_of(ids: set, store: Store) -> Json:
    """What the scans wrote down about these jobs. A job that waited for its turn is in an older file."""
    found: Json = {}
    for file in sorted(store.out.glob("2*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        if ids <= set(found):
            break
        found = {**{j["id"]: j for j in load(file, []) if j["id"] in ids and not j.get("reject")}, **found}
    return found


def opinions(log: list[Json]) -> Json:
    """What the user said about each job. The last word counts."""
    return {x["id"]: {"answer": x["answer"], "reason": TURNING.sub("", str(x.get("reason") or ""))}
            for x in log if x["kind"] == "answer"}


def applications_text(store: Store) -> str:
    """The words of PIPELINE.md."""
    file = store.folder.parent / "PIPELINE.md"
    return patiently(lambda: file.read_text(encoding="utf-8")) if file.exists() else ""


def is_listed(x: Json, said: Json | None, text: str) -> bool:
    """The user applied, and the application is really in the table. text: what applications_text() read"""
    return bool(said) and said["answer"] == "applied" and start.is_noted(x, text)


def example_name(stem: str) -> str:
    """nurse-england -> Nurse, England"""
    work, place = re.fullmatch(r"(.+?)(?:-(england|ireland|australia|canada|united-states|remote))?", stem).groups()
    name = work.replace("-", " ").capitalize().replace("It ", "IT ")
    return name + (", remote" if place == "remote" else f", {place.replace('-', ' ').title()}" if place else "")


def newest_list(app: App) -> Json:
    """The newest list with its jobs. When none of them fit, the ones of the last list that had some come with it."""
    cfg, store = app.settings(), app.talk.store
    lists = sorted(store.out.glob("2*.txt"), key=lambda f: f.stat().st_mtime)
    if not lists:
        return {"day": "", "picks": [], "saved": bool(cfg or app.unsaved)}
    waiting = store.outbox()["jobs"]            # what is in a list may also come from an earlier search
    known = in_lists([*waiting, *load(lists[-1].with_suffix(".json"), [])])
    file = lists[-1]
    found = read_digest(patiently(lambda: file.read_text(encoding="utf-8")), known)
    log = RunLog(store.log).lines(3650)
    picks = app.talk.numbers(found["batch"])        # of exactly this list, like in the window
    missing = int(found["fits"] or 0) - len(picks)
    if not picks and not missing:
        picks = insights.numbered_picks([x for x in log if x.get("run", "") < found["batch"]])
        file, fits = list_of_run(lists, next((x["run"] for x in picks.values()), ""))
        missing = fits - len(picks)
    jobs = [x for _, x in sorted(picks.items())]
    details, said, s = details_of({x["id"] for x in jobs}, store), opinions(log), Settings(cfg)
    text = applications_text(store) if any(said.get(x["id"], {}).get("answer") == "applied" for x in jobs) else ""
    cards = [{**card(x, details.get(x["id"], {}), s), "said": said.get(x["id"]), "listed": is_listed(x, said.get(x["id"]), text)}
             for x in jobs]
    run = jobs[0]["run"] if jobs else ""
    return {**found, "picks": cards, "run": run, "from_before": bool(run) and run != found["batch"],
            "missing": max(0, missing), "lost": str(file) if missing > 0 else "",
            "titles": store.status().get("near_titles") or []}


def list_of_run(lists: list[Path], run: str) -> tuple[Path | None, int]:
    """The list that this scan made. -> (its file, how many jobs fit), or (None, 0) when the user threw it away"""
    for file in reversed(lists) if run else []:
        with contextlib.suppress(OSError, UnicodeError):            # one that can't be read is not the one
            words = file.read_text(encoding="utf-8")
            if start.batch_of(words) == run:
                return file, int(read_digest(words, {})["fits"] or 0)
    return None, 0


# ---------- the search form ----------

def form_of(cfg: Json | None) -> dict[str, str]:
    """The saved answers as the form shows them. A choice comes from the settings: people type it in many ways."""
    if not cfg:
        return {key: start.USUAL[key] if key in CHOICES else "" for key in KEYS}
    read = start.answers_from(cfg)
    typed = cfg.get("_answers") or read
    return {key: str((read if key in CHOICES else typed).get(key) or "") for key in KEYS}


def form(app: App) -> Json:
    """The questions of start.py with the answers, and what the ready-made examples say about the work itself."""
    cfg = app.settings()
    fields = [{"key": key, "question": re.sub(r" \(yes\b.*\)$", "", question), "help": help_text,
               "needed": not empty_ok, "choices": CHOICES.get(key, [])}
              for key, question, help_text, empty_ok in start.QUESTIONS]
    fields.append({"key": "title_words", "question": "Which words in a job title count?", "needed": False,
                   "help": "Empty: the program finds them itself. You see them below", "choices": []})
    examples = []
    for file in sorted(EXAMPLES.glob("*.json")):
        work = {key: typed for key, typed in form_of(load_config(file)).items()
                if typed not in ("", start.USUAL.get(key)) and key not in ("place", "miles", "pay")}
        examples.append({"name": example_name(file.stem), "answers": work})
    return {"fields": fields, "examples": examples, "answers": app.unsaved or form_of(cfg),
            "saved": bool(cfg), "unsaved": bool(app.unsaved), "unfinished": bool(app.unsaved or cfg and cfg.get("_unfinished"))}


def check_form(form: dict[str, str]) -> None:
    """The two fields that a search needs."""
    if not start.several(form["titles"]) or not form["place"]:
        raise Refused(400, "Fill in which jobs you are looking for, and where.")


def words_for_old_jobs(form: dict[str, str], loaded: dict[str, str], now: dict[str, str]) -> bool:
    """Did the person change only the words for a title, while another tab saved other jobs? The words don't belong to those."""
    changed = {key for key, typed in form.items() if typed != loaded.get(key)}
    return "title_words" in changed and "titles" not in changed and one_line(now["titles"]) != loaded["titles"]


def with_newest(form: dict[str, str], loaded: dict[str, str], now: dict[str, str]) -> dict[str, str]:
    """What the person changed in the form, and the newest answers for the rest: another tab may have saved some meanwhile. The
    words for a title belong to the jobs, so they are only kept together."""
    kept = {key for key, typed in form.items() if typed == loaded.get(key)}
    if "titles" not in kept:
        kept.discard("title_words")
    return {key: now[key] if key in kept else typed for key, typed in form.items()}


def preview(typed: dict[str, str], cfg: Json | None) -> list[str]:
    """What a search with this form looks for, in plain words. Nothing is saved."""
    if not start.several(typed["titles"]) or not typed["place"]:
        return []
    before = start.earlier_answers(cfg)
    country, sure = start.country_of(typed["place"])
    if typed["place"] == before.get("place") and before.get("country"):
        country, sure = before["country"], True
    miles = typed["miles"] or start.usual_answer("miles", country)
    answers = {**before, **typed, "country": country, "miles": miles}
    new = start.make_settings(answers, {**cfg, "_answers": before} if cfg else None)
    lines = [with_signs(line) if line.startswith("Pay:") else line
             for line in start.Talk.what_it_looks_for(new).splitlines()]
    if not sure:                    # without the country nobody knows what the pay means
        lines = [line for line in lines if not line.startswith(("Where:", "Pay:"))]
        lines.append(f"Where: {typed['place']}. It will ask you which place that is")
        return lines
    asks = ""                       # a pay that it knows already is not asked again
    if typed["pay"] != before.get("pay") and start.pay_unclear(typed["pay"], country):
        asks = "whether that is for an hour, a day, a week, a month or a year"
    elif start.number(typed["pay"]) and not start.money(country):
        asks = "which money that is"
    return [f"Pay: {typed['pay']}. The program will ask {asks}" if asks and line.startswith("Pay:") else line for line in lines]


# ---------- the other two tabs ----------

def health(app: App) -> Json:
    """How the search is doing, and each step that would have added jobs."""
    cfg, talk = app.saved(), app.talk
    postings = talk.store.saved_postings()
    report = blocks(insights.report(RunLog(talk.store.log).lines(30), postings, cfg, 30, plain=True))
    ideas = [{"step": step, "words": words[0].upper() + words[1:], "count": len(jobs), "jobs": short_list(jobs)}
             for step, jobs, words in talk.looser(cfg, postings)]
    return {"report": report[1:], "ideas": ideas}


def applications(app: App) -> Json:
    """PIPELINE.md as tools/pipeline.py reads it: what is due, and every row, the newest first."""
    app.settings()                  # or it says why there is nothing to show yet
    store = app.talk.store
    rows = pipeline.read(applications_text(store))
    refused = {x["link"] for x in RunLog(store.log).lines(3650) if x.get("no_link")}
    columns, table = ("date", "company", "role / req", "next step", "status"), []
    for row in reversed(rows):
        found = re.search(r"https?://\S+", row.get("sent", ""))
        link = found[0] if found else ""
        shown_row = {**{key: row.get(key, "") for key in columns}, "date": readable(row.get("date", ""))}
        table.append({**shown_row, "link": address({"link": link, "no_link": link in refused})})
    report = blocks(pipeline.report(rows, dt.date.today())) if rows else []
    return {"report": report, "rows": table, "file": str(app.talk.pipeline_file)}


def privacy(app: App) -> Json:
    """The daily search, what the program keeps and how to remove it, as start.py says it. The daily search can be switched off
    here in any case, so this also works with broken settings."""
    talk, job, said, cfg = app.ready(), start.jobscan.daily_job(), [], None
    try:
        cfg = app.settings()
        start.Talk(talk.store, talk.client, say=said.append).what_it_keeps(cfg or {})
        keeps, remove = ([for_page(re.sub(r"^\s*\d+\. ", "", line)) for line in part.splitlines() if line.strip()]
                         for part in "\n".join(said).split("\nTo remove everything:\n"))
    except Refused as e:
        keeps, remove = [str(e)], ["Repair your settings first. Then this page knows what there is to remove."]
    unseen = "" if start.sys.platform in ("win32", "darwin") else \
        f"This page can't see if it is on: on Linux it is a line in your crontab. To switch it off: {start.CRON_OFF}."
    return {"keeps": keeps, "remove": remove, "daily": job["at"] if job else "", "unseen": unseen, "saved": bool(cfg),
            "other_copy": start.jobscan.other_copy(job), "version": newer.MINE,
            "newer": newer.line(talk.store.status().get("update"))}


# ---------- the conversation ----------

class WebTalk(start.Talk):
    """The conversation of start.py. What the form on the page has answered is not asked again."""

    def __init__(self, app: App, store: Store) -> None:
        super().__init__(store, app.client, ask=self.from_page, say=app.note, find_ai=app.find_ai)
        self.app = app
        self.file = store.folder.parent / "scanner-config.json"
        self.given: dict[str, str] = {}
        self.now: Json = {}

    def one(self, question: str, help_text: str = "", usual: str = "", empty_ok: bool = True,
            skip: str | None = None) -> str:
        """The same as in the window, but the question goes to the page."""
        self.now = {"question": question, "help": help_text, "usual": usual, "needed": not empty_ok,
                    "yes_no": "(yes or no)" in question}
        return self.typed(usual, empty_ok, skip)

    def pick(self, question: str, names: list[str], several: bool = False) -> str:
        """A question with a list to click on."""
        self.now = {"question": question, "names": names, "several": several}
        return self.typed()

    def from_page(self, _prompt: str) -> str:
        """The answer from the form, or else from the person. In the window an emptied answer is a "-"."""
        question = self.now["question"]
        if question in self.given:
            return self.given.pop(question) or ("" if question == QUESTION["miles"] else "-")
        return self.app.ask(self.now)

    def answers(self, old: Json | None = None) -> Json:
        """An emptied distance is the usual one again, not the one before."""
        return super().answers({key: value for key, value in (old or {}).items() if key != "miles"})

    def words_that_count(self, usual: str) -> str:
        """Which words in a job title count: the ones of the form, which the preview on the page shows."""
        return self.given.pop("title_words", "") or usual

    def find_jobs(self, form: dict[str, str] | None, loaded: dict[str, str], title: str) -> None:
        """What 1 and 3 in the menu of the window do. Without a form it goes on with the one that is not saved yet. The page says
        with App.seen() that it shows the list."""
        app, before = self.app, self.app.unsaved
        app.unsaved = form or before            # until it is saved: this can end in Stop, or with a full disk
        cfg = app.settings()
        self.fresh_start()
        if form:
            newest = before or (form_of(cfg) if cfg else form)
            if words_for_old_jobs(form, loaded, newest):
                app.unsaved = before
                raise Refused(409, OLD_JOBS, out_of_date=True)
            app.unsaved = with_newest(form, loaded, newest)
            check_form(app.unsaved)
        form = app.unsaved
        if form and (not cfg or cfg.get("_unfinished") or form != form_of(cfg)):
            cfg = self.take_form(form, cfg)
        app.unsaved, cfg = None, cfg or app.saved()
        if cfg.get("_unfinished"):
            cfg = self.finish(self.file, cfg, cfg["_answers"])
        if title in [word for word, _ in self.store.status().get("near_titles") or []]:
            self.add_titles(cfg, [title])
        self.look(cfg, not self.store.status().get("last_scan"), app.progress)

    def take_form(self, form: dict[str, str], old: Json | None) -> Json:
        """A form -> saved settings. When only the last step was not finished, they are saved too."""
        usual = ", ".join(start.title_words(start.several(form["titles"])))
        self.given = {**{QUESTION.get(key, key): typed for key, typed in form.items()},
                      "title_words": form["title_words"] or usual}
        answers, cfg = self.answers(start.earlier_answers(old)), None
        try:
            cfg = self.take(self.file, answers, old)
            return cfg
        finally:
            if cfg or self.app.settings() != old:
                self.app.unsaved = None

    def noted(self, x: Json) -> Json | None:
        """What is noted about this job right now."""
        return opinions(RunLog(self.store.log).lines(3650)).get(x["id"])

    def judge(self, cfg: Json, x: Json, answer: str, reason: str) -> Json | None:
        """An opinion about a job. What was clicked decides, and the words of a reason are only a reason. "undo" takes it back, and
        nothing else takes an application away. -> what is noted now"""
        if answer not in ("yes", "no", "applied", "undo"):
            raise Refused(400, "There is no such button.")
        if len(reason) > 200:
            raise ValueError("Say it in one short sentence.")
        now = self.noted(x)
        if answer == "undo":
            if now:
                self.take_back(x, cfg)
            return None
        if now and now["answer"] == "applied":
            raise ValueError("It is noted that you applied for this job. Click Undo first.")
        self.opinion([(x["number"], answer, reason)], {x["number"]: x}, cfg)
        return self.noted(x)

    def for_ai(self, cfg: Json, x: Json | None, link: str, experience: str | None) -> Json:
        """The question for an AI about a job of the list, or else about the one behind a link. The first time it needs
        a few words about the user."""
        if experience is None and not (self.store.folder.parent / "about.txt").exists():
            return {"ask": EXPERIENCE}
        self.fresh_start()
        job, ad = self.with_ad(x) if x else self.linkedin_ad(link)
        self.given = {EXPERIENCE: experience or ""}
        return {"text": self.question_for_ai(cfg, job, ad)[0]}

    def follow(self, cfg: Json, wanted: Any) -> list[Json]:
        """Do what an idea of health() says. -> the jobs that it would have added"""
        ideas = self.looser(cfg, self.store.saved_postings())
        jobs = next((jobs for step, jobs, _ in ideas if step == wanted), None)
        if jobs is None:
            raise ValueError("This idea is out of date. Load the page again.")
        self.loosen(cfg, wanted)
        return short_list(jobs)

    def set_daily(self, at: str) -> None:
        """What 5 in the menu of the window does."""
        self.given = {AT: at}
        self.daily(self.app.saved())


def choose_folder(ask: Callable[[Json], str], note: Callable[[str], None]) -> Path:
    """start.py knows which folders are fine. It is asked once, and then never again."""
    said, trouble = [], ""

    def asked(_prompt: str) -> str:
        why = " ".join([trouble, *(line.strip() for line in said[1:])]).strip()     # the first is for the window
        del said[1:]
        return ask({"question": "Where may your answers and job lists go?", "usual": str(start.usual_folder()),
                    "help": why or "They get their own folder on this computer. This one is fine for most."})
    while True:
        try:
            data = start.data_folder(asked, said.append)
        except OSError:
            said, trouble = [], "That folder can't be made. Is its drive there? Choose another one."
        else:
            note("\n".join(said[1:]))
            return data
