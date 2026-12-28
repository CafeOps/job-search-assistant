"""Is the draft as good as a proven example? A blind comparison, before a resume or a cover letter counts as finished.

Usage:
  python tools/compare.py --with office                                the last draft of the resume next to the closest example
  python tools/compare.py --with office --letter <letter.md>           the same for a cover letter
  python tools/compare.py --with office --file <resume-salon.md>       a second resume (without --file: the draft built last)
  python tools/compare.py --scores "one 4 3 4 5 5, two 5 5 4 5 5 Nothing gave it away"
                                                                       the critic's first and last line \
(for a letter also --letter <letter.md>) -> finished, or what to do

The examples: first-job, hands-on, office, new-field. examples/benchmarks/README.md says which one is the closest.
It calls the pages "one" and "two" and prints the brief for a critic who doesn't know which is which.
What the critic can still see: on the pictures only the names and contact lines are covered, so employers, schools and towns can be read there.
Without the two picture add-ons (pypdfium2, pillow) it compares the words only, and takes names, employers, schools and towns out of both
(one that is only mentioned in passing can stay).
The critic's last line has to say that nothing gave away who is who. Without it the scores don't count.
build_resume.py --publish needs a comparison of this page. Only the user's own words can end it with a gap left (docs/03, "Done when"),
and only their wish to publish without it skips it (build_resume.py --publish --skip-critic).
"""
from __future__ import annotations

import argparse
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
WHEN = {"first-job": "a first job, school, or under two years of work",
        "hands-on": "trades, care, nursing, kitchens, shops, warehouses, driving, anything in shifts",
        "office": "desk work, teaching, IT, sales, managers, long careers",
        "new-field": "a change of field"}
POINTS = {"craft": "every line says one thing, starts with what they did, and has no half sentence that adds nothing",
          "specific": "a stranger knows what they did, with what and for whom",
          "proof": "how many, how often, from what to what, or a fact that can be checked, and all of it believable",
          "order": "the best match for the job is in the top third, and nothing important hides at the bottom",
          "look": "the page is full down to the bottom, close lines, bullets of one or two lines, clear blocks, results that stand out, "
                  "nothing broken, easy to skim in ten seconds"}
FACTS = ("specific", "proof")       # only the user can close these. The other three are the writer's work
LETTER = {"craft": "every sentence says one thing, in a human voice, with no empty opening line, no flourish and no boast",
          "order": "it opens with what the employer needs and the one reason they fit, and then proves it",
          "look": "easy to skim: a greeting, a few short paragraphs and a closing, nothing crammed or broken. "
                  "White space under a letter is normal"}
WORDS = {"look": "easy to skim in ten seconds: clear blocks, one thing per line, results that stand out"}          # a resume without its picture
SHOWN = {"pictures": "The gray bars only cover names and contact lines, so ignore them. "
                     "Employers, schools and towns can still be read: they say nothing about how good a page is.",
         "text files": "Names, employers, schools and towns are taken out and stand as [name], [employer], [school] and [town]. "
                       "The marks # and ** are only layout, and ** means printed bold."}
STILL_SEEN = {"pictures": "Only names and contact lines are covered: employers, schools and towns can still be read on the pictures.",
              "text files": "Names, employers, schools and towns are taken out. One that is only mentioned in passing can still be there."}

CONFIRMS = "Nothing gave it away"
BRIEF = """You hire people. Open these two {kind}: {what} of two different people, for different jobs. You know neither of them.
  {one}
  {two}
{hidden} Judge how well each page presents THIS person, never how big the career is: a student can get a 5.
Score both from 1 to 5 on:
{points}
5 = among the best you have seen for that kind of job, 3 = like most. Be strict. Then quote the three weakest lines of each page,
and for each the question you would ask that person to make it strong. Don't rewrite, and don't invent anything.
Start your answer with this line, with your numbers in the order above: one 0 0 0 0 0, two 0 0 0 0 0
End it with one line: what you knew about these pages or people before you opened the {kind}, or what on them told you who made one.
If there was nothing of that kind, write exactly this line: {confirms}"""


# ---------- the two pages ----------

def text_rows(image):
    """-> [(top, bottom)] of every line of text on the page."""
    dark = image.convert("L").point(lambda v: 255 if v < 170 else 0)
    found, start = [], None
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


def signature(lines, name):
    """-> where the signature of a letter starts: the name under it, or a phone number or an address below the closing words."""
    names = set(re.findall(r"\w\w+", name.lower()))
    filled = [n for n, x in enumerate(lines) if x.strip()]
    for n in filled[-8:]:
        x = lines[n].lower().strip()
        words = len(x.split())
        sentence = words > 3 and x.endswith((".", "?", "!"))          # "I can start in May." is not May Chen signing
        if words <= 12 and not sentence and (names & set(re.findall(r"\w+", x)) or "@" in x or re.search(r"(?:\d[ ().-]{0,2}){7}", x)):
            return n
    return filled[-1] if filled else 0


def letter_parts(file, doc):
    """A letter's lines, without a name and contact line on top -> (the letter, the signature)."""
    text = file.read_text(encoding="utf-8").strip()
    if text.startswith("# "):
        text = text.partition("\n")[2].strip().partition("\n")[2]
    lines = text.splitlines()
    start = signature(lines, doc["name"])
    return lines[:start], lines[start:]


# Words that name too little to be taken out on their own: "City" of "City Food Bank", "May" of "May Chen"
COMMON = {"the", "city", "national", "royal", "saint", "food", "first", "new", "united", "general", "high", "public", "community", "north",
          "south", "east", "west", "may", "june", "april", "august", "will", "mark"}
SCHOOL = (r"\b(?:(?!(?:High|Secondary|Primary|Middle|Elementary|Grammar|Trade|Night|Business|The|A|An)\b)[A-Z][\w'-]+ )+"
          r"(?:University|College|School|Academy|Institute|Polytechnic)\b|"
          r"\b(?:University|College) of [A-Z][\w'-]+")



def who_it_is(doc, employers=()):
    """What says who somebody is, from the resume's own lines -> {words: what stands there instead}"""
    out = {}

    def note(words, stands):
        words = words.strip(" .*")
        if len(words) > 1 and words[0].isupper():
            out.setdefault(words, stands)

    def place(text):
        for part in text.split(","):
            note(part, "[town]")

    def employer(text, stands="[employer]"):
        name, _, where = text.partition(",")
        note(name, stands)
        place(where)
        first = name.split()[0] if name.split() else ""
        if len(first) > 3 and first.lower() not in COMMON:          # "the Lakeshore group"
            note(first, stands)

    name = doc.get("name", "")
    note(name, "[name]")
    for word in name.split():
        if len(word) > 2 and word.lower() not in COMMON:
            note(word, "[name]")
    for part in re.split(r"\s*[|\u2022]\s*", doc.get("contact", "")):
        if not re.search(r"@|\d{3}|/|\.[a-z]{2}", part):          # not the email, the phone or a link
            place(part)
    for s in doc.get("sections", []):
        if re.search(r"certif|licen|course|training", s["title"], re.I):          # who gave a certificate is part of what it is
            continue
        stands, items = "[school]" if re.search(r"educat|school", s["title"], re.I) else "[employer]", s["items"]
        for n, (kind, a, b) in enumerate(items):
            if kind == "org":
                employer(a, stands)
                place(b)
            elif kind == "role" and "," in a and not (n + 1 < len(items) and items[n + 1][0] == "org"):          # "Cashier, Corner Shop, Bristol"
                employer(a.split(",", 1)[1].strip(), stands)
    for one in employers:          # the one a letter goes to
        employer(one[:1].upper() + one[1:])
    return out


def masked(text, doc, employers=()):
    for words, stands in sorted(who_it_is(doc, employers).items(), key=lambda x: -len(x[0])):
        text = re.sub(rf"(?<![\w\[]){re.escape(words)}(?![\w\]])", stands, text)
    text = re.sub(SCHOOL, "[school]", text)
    return re.sub(r"(?<=\blive in )[A-Z][\w'-]+(?: [A-Z][\w'-]+)*", "[town]", text)


def applied_to(*stems):
    """"northwind-clinics-4471" -> the employer's name, as a letter would write it"""
    found = []
    for stem in stems:
        first = re.split(r"[-_ ]+", stem)[0]
        if len(first) > 3 and first.isalpha() and first.lower() not in COMMON | {"cover", "letter"}:
            found.append(first)
    return found



def words_only(file, doc, letter, employers=()):
    """For a critic who gets no pictures: the text without the signature, and without names, employers, schools and towns."""
    if letter:
        text = "\n".join(letter_parts(file, doc)[0])
    else:
        text = doc.get("headline", "") + "\n\n" + "".join(re.split(r"^(?=## )", file.read_text(encoding="utf-8"), flags=re.M)[1:])
    return masked(builder.unlinked(text), doc, employers)          # as printed: a link's address can hold the name


def _head_rows(rows, headline, contact):
    """The lines at the top of a page that say who it is: the name and the contact line, not the headline between them.
    headline and contact are how many lines each takes."""
    gaps = [below[0] - above[1] for above, below in zip(rows[:6], rows[1:7])]
    least = 1 + headline + (1 if contact else 0)
    head = next((n for n, gap in enumerate(gaps, 1) if n >= least and gap > 0.8 * max(gaps)), least)      # the lines above the first big space
    if head == 1 + headline + contact:
        return [*rows[:1], *rows[1 + headline:head]]
    return rows[:head]          # it doesn't add up, like a long name: everything up there goes


def covered(page, out: Path, doc: dict, letter: bool = False, sign=()) -> None:
    """The page without the name and the contact line: the critic judges the work, not the person."""
    from PIL import Image, ImageDraw
    image = page if isinstance(page, Image.Image) else Image.open(page).convert("RGB")
    rows, headline = text_rows(image), 1 if doc["headline"] and not letter else 0
    paper = min(builder.PAPER, key=lambda p: abs(image.width - 110 * builder.PAPER[p][0]))          # render_pages draws 110 dots to the inch
    wide = builder.PAPER[paper][0] - 2 if letter else builder.line_room(paper) + builder.INDENT          # a letter has margins of an inch
    contact = len(builder.broken(doc["contact"], wide, 10)) if doc["contact"] else 0
    hide = _head_rows(rows, headline, contact)
    if letter:          # and the signature at the bottom
        below = sum(len(builder.broken(builder.clean(x), wide, 11)) for x in sign if x.strip()) or 1
        hide = [*hide, *rows[-below:]]
    draw = ImageDraw.Draw(image)
    for top, bottom in hide:
        draw.rectangle((0.06 * image.width, top - 3, 0.94 * image.width, bottom + 3), fill=(225, 225, 225))
    image.save(out)



# ---------- the comparison ----------

def note_for(letter):
    """Which page was whose, and what came of it. Not next to the pictures, where the critic could see it."""
    return paths.data_dir() / ("cover-letters" if letter else "resume") / "comparison.json"


def of_this_text(pdf, source, made):
    """The build notes which text it read. A letter has no such note yet, so there the clock has to do."""
    if made.get("source"):
        return made["source"] == builder.fingerprint(source)
    return pdf.stat().st_mtime >= source.stat().st_mtime


def _last_draft(file):
    """-> (the PDF of the draft built last or None, the note of its build, the resume's text). file: a second resume, by its text."""
    data = paths.data_dir()
    drafts = sorted((data / "resume" / "draft").glob("*.pdf"), key=lambda f: -f.stat().st_mtime)
    if file:
        drafts = [f for f in drafts if Path(load(f.with_suffix(".check")).get("text") or "").resolve() == file]
    pdf = drafts[0] if drafts else None
    made = load(pdf.with_suffix(".check")) if pdf else {}
    resume = file or Path(made.get("text") or data / "resume" / "resume.md")     # a second resume, for another kind of work, has its own text
    return pdf, made, resume


def _our_side(example, letter, file):
    """What is compared with the example. -> (the parsed head of it, resume.md, the example's picture, the text it was built from, its PDF).
    Stops the run when there is no PDF of the newest text."""
    resume = paths.data_dir() / "resume" / "resume.md"
    if not letter:
        pdf, made, resume = _last_draft(file)
    own = letter.read_text(encoding="utf-8").strip() if letter else ""         # a letter can carry its own name and contact line
    if not own.startswith("# ") and not resume.exists():
        builder.die(f"There is no {resume}. Write and build the resume first (docs/03).")
    doc = builder.parse(own if own.startswith("# ") else resume.read_text(encoding="utf-8"))
    if letter:
        page = example / "preview" / "letter.png"
        if not page.exists():
            builder.die("There are two example letters: office, and new-field for a change of field. Take the closer one.")
        source, pdf = letter, letter.parent / f"{builder.file_name(doc['name'], 'Cover Letter', letter.stem)}.pdf"
        made = load(pdf.with_suffix(".check"))
    else:
        page = example / "preview" / "page-1.png"
        source = resume
        if pdf and not made.get("passed") and builder.fingerprint(pdf) == made.get(".pdf"):
            builder.die("The last build did not pass the checks. Fix that first: a page with a hole in it needs no critic.")
    if pdf is None or not pdf.exists() or not of_this_text(pdf, source, made):
        option = "--letter " if letter else ""
        builder.die(f"There is no PDF of the newest text. Build it first: <python> tools/build_resume.py {option}{source}")
    return doc, resume, page, source, pdf


def _write_words(out, words, who, letter, ours, resume, example):
    """One side as a text file, for a critic without pictures. ours: the draft, not the example."""
    to = []
    if letter:          # the resume names the schools and employers, and the file's name or the saved application says who the letter is for
        known = resume if ours else example / "resume.md"
        if ours and known.exists() and not who["sections"]:
            who = {**who, "sections": builder.parse(known.read_text(encoding="utf-8"))["sections"]}
        stems = [letter.stem] if ours else [f.stem for f in (example / "applications").glob("*.md")]
        to = applied_to(*stems)
    out.write_text(words_only(words, who, letter, to), encoding="utf-8")


def _write_brief(folder, pictures, letter):
    """Prints what to give the critic."""
    kind, end = ("pictures", "png") if pictures else ("text files", "txt")
    if not pictures:
        print("No pictures without two free add-ons, so only the words are compared. "
              f"To see the pages too, ask the user's OK for: {paths.pip_line('pypdfium2', 'pillow')}\n")
    print("Give this brief, word for word, to ONE critic that has not seen this conversation (a new session. Claude Code: claude -p in an "
          "empty folder, or a new chat. Antigravity: invoke_subagent) on the strongest model you can use, at high effort. "
          "Never a fast or mini model:\n"
          "it misses weak writing. Nothing else goes with it: not whose pages these are, not what you think. "
          "Never score it yourself: you wrote one of them.\n"
          "You can't start one, or the user wants a second opinion from outside? They drop one." + end + ", two." + end
          + " and the brief into another AI chat, also a free one (Gemini, ChatGPT), and\n"
          f"bring back the whole answer. {STILL_SEEN[kind]}\n")
    meanings = {**POINTS, **(LETTER if letter else {} if pictures else WORDS)}
    brief = BRIEF.format(kind=kind, hidden=SHOWN[kind], confirms=CONFIRMS, what="cover letters" if letter else "resumes",
                         one=folder / f"one.{end}", two=folder / f"two.{end}",
                         points="\n".join(f"  {point}: {meaning}" for point, meaning in meanings.items()))
    option = f' --letter "{letter}"' if letter else ""
    print(brief + '\n\nThen: <python> tools/compare.py --scores "<its first line> <its last line>"' + option)


def compare(name: str, letter: Path | None = None, file: Path | None = None) -> None:
    """Makes the two pages, one and two, and prints the brief for the critic. name: the example, see FOLDERS."""
    note, example = note_for(letter), FOLDERS[name]
    doc, resume, page, source, pdf = _our_side(example, letter, file)
    folder = note.parent / "compare"
    folder.mkdir(parents=True, exist_ok=True)
    mine, other = random.sample(("one", "two"), 2)          # which is which changes, so the critic can't know
    theirs = builder.parse((example / "resume.md").read_text(encoding="utf-8"))
    example_text = example / ("cover-letter.md" if letter else "resume.md")
    with tempfile.TemporaryDirectory() as tmp:
        pages = builder.render_pages(pdf, Path(tmp)) if builder.has_pillow() else []
        for side, words, who in ((mine, source, doc), (other, example_text, theirs)):
            ours = side == mine
            if pages:
                sign = letter_parts(words, who)[1] if letter else ()
                covered(one_picture(pages) if ours else page, folder / f"{side}.png", who, bool(letter), sign)
            else:
                _write_words(folder / f"{side}.txt", words, who, letter, ours, resume, example)
    same_letter = load(note)
    rounds = same_letter.get("round", 0) + 1 if same_letter.get("letter", "") == str(letter or "") else 1
    note.write_text(json.dumps({"mine": mine, "with": name, "file": pdf.stem, "letter": str(letter or ""), "lines": wording(source),
                                "round": rounds}), encoding="utf-8")
    _write_brief(folder, bool(pages), letter)



# ---------- the verdict ----------

def load(file):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def wording(file):
    """The lines of the text, so that a small correction afterwards doesn't need a new comparison."""
    return sorted({" ".join(re.findall(r"\w+", x.lower())) for x in file.read_text(encoding="utf-8").splitlines() if len(x.split()) > 5})


def _scores_in(part):
    """The digits from 1 to 5 that stand alone."""
    return re.findall(r"(?<![\d.])[1-5](?![\d.]\d|\d)", part)


def scores(text):
    """'one 4 3 4 5 5, two 5 5 4 5 5' -> two lists of five, or None. Also with words in between, "one" and "two" among them, and as 4/5."""
    text, found = re.sub(r"\b1\s*(?:-|to)\s*5\b|\s*(?:/|out of)\s*5\b", " ", text), []
    for a in re.finditer(r"\bone\b", text, re.I):
        for b in re.compile(r"\btwo\b", re.I).finditer(text, a.end()):
            one, two = _scores_in(text[a.end():b.start()]), _scores_in(text[b.end():])
            if len(one) >= 5 and len(two) >= 5:          # the best "two" has no other numbers before it and stands right in front of its own
                found.append((len(one), re.search(r"[1-5]", text[b.end():]).start(), one[:5], two[:5]))
    return [[int(x) for x in f] for f in min(found)[2:]] if found else None



QUESTIONS = ("Send the user the critic's questions about their page, word for word, each on its own line, "
             "and \"Is that everything, or is there more?\"")


def _leeway(point):
    """The builder takes care of the look, so there it needs two points to count."""
    return 1 if point == "look" else 0


def _gaps(mine, theirs, done):
    """The points on which the draft is behind the example. done: the user has nothing more to tell."""
    left = [p for p in POINTS if not (done and p in (*FACTS, "look"))]
    gaps = [p for p in left if mine[p] < 3 or mine[p] == 3 and theirs[p] > 3 + _leeway(p)]
    # a little behind almost everywhere is a gap too: 4 4 4 4 against 5 5 5 5
    if sum(max(0, theirs[p] - mine[p]) for p in left if p != "look") >= 3:
        gaps = [p for p in left if p in gaps or mine[p] < theirs[p] - _leeway(p)]
    return gaps


def _print_what_next(gaps, rounds, letter):
    print(f"\nNOT FINISHED (comparison {rounds}).")
    if set(gaps) - set(FACTS):
        print("Your own work, now, without the user: take out what is said twice and every half sentence that adds nothing, "
              "put the strongest line first, then look at the page again.")
    if set(gaps) & set(FACTS):
        print(f"Facts are missing. Look in the user's files first. {QUESTIONS} Only their facts count: nothing from the example, "
              "nothing made up.")
    then = "" if letter else " Then it goes into DECISIONS.md:\n  " + builder.FINISHED
    print("Then build and compare again. Tell the user which facts would help, and why. The scores are your own tool: explain them "
          "when the user asks.\n"
          "Their word ends it at any time, like \"that is all\" or \"save it like this\"." + then)


def verdict(text: str, letter: Path | None = None) -> None:
    """Takes the critic's two lines of scores. Prints whether the draft holds up, and ends the run with 1 when it does not."""
    note = note_for(letter)
    key, found = load(note), scores(text)
    if not key or key["letter"] != str(letter or ""):
        option = f' --letter "{letter}"' if letter else ""
        builder.die("This one was not compared yet. Start with: <python> tools/compare.py --with <the closest example>" + option)
    if not found:
        builder.die(f'Two times five scores from 1 to 5 are needed, like: --scores "one 4 3 4 5 5, two 5 5 4 5 5 {CONFIRMS}"')
    if not re.search(rf"\b{CONFIRMS}\b(?![^.\n]*\b(?:but|except|apart|besides|although|though|however)\b)", text, re.I):
        builder.die('The critic\'s last line is needed too, word for word: --scores "<its first line> <its last line>". '
                    f'It counts only when it says "{CONFIRMS}".\n'
                    "Something did give it away, or the critic knew these pages or people? Then its scores don't count: "
                    "give the same brief to a new one.")
    one, two = (dict(zip(POINTS, x)) for x in found)
    mine, theirs = (one, two) if key["mine"] == "one" else (two, one)
    done = builder.user_is_done([paths.data_dir()])          # they have nothing more to tell, so nobody asks again, and the page may be short
    gaps = _gaps(mine, theirs, done)
    note.write_text(json.dumps({**key, "passed": not gaps, "scores": mine, "example": theirs}), encoding="utf-8")
    print(f"The draft was page {key['mine']}, page {'two' if key['mine'] == 'one' else 'one'} the example ({key['with']}).")
    print("\n".join(f"  {p:<10}{mine[p]}  example {theirs[p]}{'   GAP' if p in gaps else ''}" for p in POINTS))
    if not gaps:
        print("\nIt holds up next to the example. Show the user the page.")
        return
    _print_what_next(gaps, key["round"], letter)
    sys.exit(1)


def still_open(folder: Path, resume: Path, name: str) -> tuple[str | None, bool]:
    """-> (why this resume can't be published yet, True when only a gap is left, which the user's word can excuse)."""
    result, now = load(Path(folder) / "comparison.json"), set(wording(resume))
    then = set(result.get("lines", []))
    option = f' --file "{resume}"' if resume.name != "resume.md" else ""
    command = "<python> tools/compare.py --with <the closest example>" + option
    if result.get("file") != name or len(now & then) < 0.6 * max(1, len(now), len(then)):
        return f"This text was not compared with an example yet: {command}. That takes a minute, and no question to the user.", False
    if "passed" not in result:
        return ('The critic\'s scores were never entered: <python> tools/compare.py --scores '
                '"<the first line of the answer> <its last line>"'), False
    if not result["passed"]:
        return ("The comparison found gaps that are still open. Work on them and compare again. The user wants to leave it like this? "
                f"Then add their words to DECISIONS.md and publish:\n  {builder.FINISHED}"), True
    return None, False



def build_parser():
    """The options that the docstring explains. An option without its value becomes "", and main() says what is missing."""
    p = argparse.ArgumentParser(prog="compare.py", add_help=False, allow_abbrev=False)
    p.add_argument("-h", "--help", action="store_true")
    p.add_argument("--with", dest="example", nargs="?")
    for name in ("--letter", "--file", "--scores"):
        p.add_argument(name, nargs="?", const="")
    return p


def main():
    args = build_parser().parse_args(sys.argv[1:])
    if args.help:
        return print(__doc__)
    letter = None if args.letter is None else Path(args.letter).resolve()
    if letter and not letter.is_file():
        builder.die("--letter needs the file with the letter's text, like <data>/cover-letters/acme.md")
    file = None if args.file is None else Path(args.file).resolve()
    if file and not file.is_file():
        builder.die("--file needs the text of the resume you mean, like <data>/resume/resume-salon.md")
    if args.scores is not None:
        return verdict(args.scores, letter)
    if args.example not in FOLDERS:
        builder.die("Which example is the closest? --with\n" + "\n".join(f"  {name:<11}{when}" for name, when in WHEN.items()))
    compare(args.example, letter, file)


if __name__ == "__main__":
    main()
