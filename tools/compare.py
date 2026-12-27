"""Is the draft as good as a proven example? A blind comparison, before a resume or a cover letter counts as finished.

Usage:
  python tools/compare.py --with office                                the last draft of the resume next to the closest example
  python tools/compare.py --with office --letter <letter.md>           the same for a cover letter
  python tools/compare.py --scores "one 4 3 4 5 5, two 5 5 4 5 5"      what the critic said (for a letter also --letter <letter.md>) -> finished, or what to do

The examples: first-job, hands-on, office, new-field. examples/benchmarks/README.md says which one is the closest.
It covers names and contact lines, calls the pages "one" and "two", and prints the brief for a critic who doesn't know which is which.
build_resume.py --publish needs a comparison of this page. Only the user's own words can end it with a gap left (docs/03, "Done when").
"""
import json
import random
import re
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_resume as builder  # noqa: E402
import paths  # noqa: E402

EXAMPLES = paths.kit_root() / "examples"
FOLDERS = {name: EXAMPLES / "benchmarks" / name for name in ("first-job", "hands-on", "new-field")} | {"office": EXAMPLES / "john-smith"}
WHEN = {"first-job": "a first job, school, or under two years of work", "hands-on": "trades, care, nursing, kitchens, shops, warehouses, driving, anything in shifts",
        "office": "desk work, teaching, IT, sales, managers, long careers", "new-field": "a change of field"}
POINTS = {"craft": "every line says one thing, starts with what they did, and has no half sentence that adds nothing",
          "specific": "a stranger knows what they did, with what and for whom",
          "proof": "how many, how often, from what to what, or a fact that can be checked, and all of it believable",
          "order": "the best match for the job is in the top third, and nothing important hides at the bottom",
          "look": "the page is full of text down to the bottom and out to the right edge, close lines, clear blocks, results that stand out, nothing broken, easy to skim in ten seconds"}
FACTS = ("specific", "proof")       # only the user can close these. The other three are the writer's work
LETTER = {"craft": "every sentence says one thing, in a human voice, with no empty opening line, no flourish and no boast",
          "order": "it opens with what the employer needs and the one reason they fit, and then proves it"}
BRIEF = """You hire people. Open these two pictures: {what} of two different people, for different jobs. You know neither of them.
  {one}
  {two}
The gray bars only cover names, so ignore them. Judge how well each page presents THIS person, never how big the career is: a student can get a 5.
Score both from 1 to 5 on:
{points}
5 = among the best you have seen for that kind of job, 3 = like most. Be strict. Then quote the three weakest lines of each page,
and for each the question you would ask that person to make it strong. Don't rewrite, and don't invent anything.
Start your answer with this line, with your numbers in the order above: one 0 0 0 0 0, two 0 0 0 0 0
End it with one line: what you knew about these pages or people before you opened the pictures. "Nothing" is the right answer."""


# ---------- the two pictures ----------

def text_rows(image):
    """-> [(top, bottom)] of every line of text on the page."""
    dark, found, start = image.convert("L").point(lambda v: 255 if v < 170 else 0), [], None
    for y in range(dark.height + 1):
        ink = y < dark.height and dark.crop((0, y, dark.width, y + 1)).getbbox() is not None
        if ink and start is None:
            start = y
        elif not ink and start is not None:
            found.append((start, y))
            start = None
    return found


def one_picture(pages):
    """All pages of a longer resume below each other."""
    from PIL import Image
    images = [Image.open(p).convert("RGB") for p in pages]
    whole, y = Image.new("RGB", (max(i.width for i in images), sum(i.height for i in images)), "white"), 0
    for i in images:
        whole.paste(i, (0, y))
        y += i.height
    return whole


def covered(page, out, doc, letter=False):
    """The page without the name and the contact line: the critic judges the work, not the person."""
    from PIL import Image, ImageDraw
    image = page if isinstance(page, Image.Image) else Image.open(page).convert("RGB")
    rows, headline = text_rows(image), 1 if doc["headline"] and not letter else 0
    contact = len(builder.broken(doc["contact"], 6.5 if letter else builder.line_room() + builder.INDENT, 10)) if doc["contact"] else 0
    gaps = [below[0] - above[1] for above, below in zip(rows[:6], rows[1:7])]
    least = 1 + headline + bool(contact)
    head = next((n for n, gap in enumerate(gaps, 1) if n >= least and gap > 0.8 * max(gaps)), least)        # the lines above the first big space
    hide = [*rows[:1], *rows[1 + headline:head]] if head == 1 + headline + contact else rows[:head]       # it doesn't add up, like a long name: everything up there goes
    draw = ImageDraw.Draw(image)
    for top, bottom in [*hide, *(rows[-1:] if letter else [])]:
        draw.rectangle((0.06 * image.width, top - 3, 0.94 * image.width, bottom + 3), fill=(225, 225, 225))
    image.save(out)


# ---------- the comparison ----------

def note_for(letter):
    """Which page was whose, and what came of it. Not next to the pictures, where the critic could see it."""
    return paths.data_dir() / ("cover-letters" if letter else "resume") / "comparison.json"


def compare(name, letter=None):
    data = paths.data_dir()
    note, example = note_for(letter), FOLDERS[name]
    folder = note.parent / "compare"
    resume = data / "resume" / "resume.md"
    if not builder.has_pillow():
        builder.die(f"The pictures need two free add-ons. Ask the user's OK for: {paths.pip_line('pypdfium2', 'pillow')}")
    if not letter:
        drafts = sorted((data / "resume" / "draft").glob("*.pdf"), key=lambda f: -f.stat().st_mtime)
        pdf = drafts[0] if drafts else None
        made = load(pdf.with_suffix(".check")) if pdf else {}
        resume = Path(made.get("text") or resume)           # a second resume, for another kind of work, has its own text
    own = letter.read_text(encoding="utf-8").strip() if letter else ""         # a letter can carry its own name and contact line
    if not own.startswith("# ") and not resume.exists():
        builder.die(f"There is no {resume}. Write and build the resume first (docs/03).")
    doc = builder.parse(own if own.startswith("# ") else resume.read_text(encoding="utf-8"))
    if letter:
        page = example / "preview" / "letter.png"
        if not page.exists():
            builder.die("There are two example letters: office, and new-field for a change of field. Take the closer one.")
        source, pdf = letter, letter.parent / f"{builder.file_name(doc['name'], 'Cover Letter', letter.stem)}.pdf"
    else:
        page = example / "preview" / "page-1.png"
        source = resume
        if pdf and not made.get("passed") and builder.fingerprint(pdf) == made.get(".pdf"):
            builder.die("The last build did not pass the checks. Fix that first: a page with a hole in it needs no critic.")
    if pdf is None or not pdf.exists() or pdf.stat().st_mtime < source.stat().st_mtime:
        builder.die(f"There is no PDF of the newest text. Build it first: <python> tools/build_resume.py {'--letter ' if letter else ''}{source}")
    folder.mkdir(parents=True, exist_ok=True)
    mine = random.choice(("one", "two"))
    with tempfile.TemporaryDirectory() as tmp:
        pages = builder.render_pages(pdf, Path(tmp))
        if not pages:
            builder.die(f"No picture could be made of the PDF. Ask the user's OK for: {paths.pip_line('pypdfium2', 'pillow')}")
        covered(one_picture(pages), folder / f"{mine}.png", doc, bool(letter))
    covered(page, folder / f"{'two' if mine == 'one' else 'one'}.png", builder.parse((example / "resume.md").read_text(encoding="utf-8")), bool(letter))
    before = load(note)
    note.write_text(json.dumps({"mine": mine, "with": name, "file": pdf.stem, "letter": str(letter or ""), "lines": wording(source),
                                "round": before.get("round", 0) + 1 if before.get("letter", "") == str(letter or "") else 1}), encoding="utf-8")
    print("Give this brief, word for word, to ONE critic that has not seen this conversation (a new session. Claude Code: claude -p in an empty folder, or a new chat. Antigravity: invoke_subagent) on the strongest model you can use, at high effort. Never a fast or mini model:\n"
          "it misses weak writing. Nothing else goes with it: not whose pages these are, not what you think. Never score it yourself: you wrote one of them.\n"
          "You can't start one, or the user wants a second opinion from outside? They drop one.png, two.png and the brief into another AI chat, also a free one (Gemini, ChatGPT), and\n"
          "bring back the answer with its first line. Names are covered, employers are not.\n\n"
          + BRIEF.format(what="cover letters" if letter else "resumes", one=folder / "one.png", two=folder / "two.png",
                         points="\n".join(f"  {point}: {LETTER.get(point, meaning) if letter else meaning}" for point, meaning in POINTS.items()))
          + '\n\nThen: <python> tools/compare.py --scores "<that first line>"' + (f' --letter "{letter}"' if letter else ""))


# ---------- the verdict ----------

def load(file):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def wording(file):
    """The lines of the text, so that a small correction afterwards doesn't need a new comparison."""
    return sorted({" ".join(re.findall(r"\w+", x.lower())) for x in file.read_text(encoding="utf-8").splitlines() if len(x.split()) > 5})


def scores(text):
    """'one 4 3 4 5 5, two 5 5 4 5 5' -> two lists of five, or None. Also with words in between, and as 4/5."""
    parts = re.search(r"\bone\b(.*?)\btwo\b(.*)", re.sub(r"\b1\s*(?:-|to)\s*5\b|\s*(?:/|out of)\s*5\b", " ", text), re.I | re.S)
    found = [re.findall(r"(?<![\d.])[1-5](?![\d.]\d|\d)", p)[:5] for p in parts.groups()] if parts else []
    return [[int(x) for x in f] for f in found] if [len(f) for f in found] == [5, 5] else None


QUESTIONS = "Send the user the critic's questions about their page, word for word, each on its own line, and \"Is that everything, or is there more?\""


def verdict(text, letter=None):
    note = note_for(letter)
    key, found = load(note), scores(text)
    if not key or key["letter"] != str(letter or ""):
        builder.die("This one was not compared yet. Start with: <python> tools/compare.py --with <the closest example>" + (f' --letter "{letter}"' if letter else ""))
    if not found:
        builder.die('Two times five scores from 1 to 5 are needed, like: --scores "one 4 3 4 5 5, two 5 5 4 5 5"')
    one, two = (dict(zip(POINTS, x)) for x in found)
    mine, theirs = (one, two) if key["mine"] == "one" else (two, one)
    gaps = [p for p in POINTS if mine[p] < 3 or mine[p] == 3 and theirs[p] > 3 + (p == "look")]         # the builder takes care of the look, so there it needs two points
    if builder.user_is_done([paths.data_dir()]):
        gaps = [p for p in gaps if p not in FACTS]          # they have nothing more to tell, so nobody asks again
    note.write_text(json.dumps({**key, "passed": not gaps, "scores": mine, "example": theirs}), encoding="utf-8")
    print(f"The draft was page {key['mine']}, page {'two' if key['mine'] == 'one' else 'one'} the example ({key['with']}).")
    print("\n".join(f"  {p:<10}{mine[p]}  example {theirs[p]}{'   GAP' if p in gaps else ''}" for p in POINTS))
    if not gaps:
        print("\nIt holds up next to the example. Show the user the page.")
        return
    print(f"\nNOT FINISHED (comparison {key['round']}).")
    if set(gaps) - set(FACTS):
        print("Your own work, now, without the user: take out what is said twice and every half sentence that adds nothing, put the strongest line first, then look at the page again.")
    if set(gaps) & set(FACTS):
        print(f"Facts are missing. Look in the user's files first. {QUESTIONS} Only their facts count: nothing from the example, nothing made up.")
    print("Then build and compare again. Don't tell the user about scores, critics, examples or checks: say which facts would help, and why.\n"
          "Their word ends it at any time, like \"that is all\" or \"save it like this\"." + ("" if letter else " Then it goes into DECISIONS.md:\n  " + builder.FINISHED))
    sys.exit(1)


def still_open(folder, resume, name):
    """-> (why this resume can't be published yet, True when only a gap is left, which the user's word can excuse)."""
    result, now = load(Path(folder) / "comparison.json"), set(wording(resume))
    then = set(result.get("lines", []))
    command = "<python> tools/compare.py --with <the closest example>"
    if result.get("file") != name or len(now & then) < 0.6 * max(1, len(now), len(then)):
        return f"This text was not compared with an example yet: {command}. That takes a minute, and no question to the user.", False
    if "passed" not in result:
        return 'The critic\'s scores were never entered: <python> tools/compare.py --scores "<the first line of the answer>"', False
    if not result["passed"]:
        return f"The comparison found gaps that are still open. Work on them and compare again. The user wants to leave it like this? Then add their words to DECISIONS.md and publish:\n  {builder.FINISHED}", True
    return None, False


def main():
    args = sys.argv[1:]
    opt = lambda k: args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else None
    letter = Path(opt("--letter") or "").resolve() if "--letter" in args else None
    if letter and not letter.is_file():
        builder.die("--letter needs the file with the letter's text, like <data>/cover-letters/acme.md")
    if opt("--scores"):
        return verdict(opt("--scores"), letter)
    if opt("--with") not in FOLDERS:
        builder.die("Which example is the closest? --with\n" + "\n".join(f"  {name:<11}{when}" for name, when in WHEN.items()))
    compare(opt("--with"), letter)


if __name__ == "__main__":
    main()
