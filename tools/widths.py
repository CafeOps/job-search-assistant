"""widths.py: count the characters in every resume line and flag bullets that are too long.

Usage:
  py tools/widths.py <data folder>/resume/live/Resume.docx
  py tools/widths.py Resume.docx --band 95-110
  py tools/widths.py Resume.md              (also works on .md and .txt)
  python3 tools/widths.py Resume.docx       (Mac/Linux)

Where the band comes from, in order:
  1. --band A-B on the command line
  2. a line in RESUME-RULES.md (in the data folder) like:  Line width band (Rule 1): 95 to 110
  3. neither: the script only reports lengths, it flags nothing
The band is the length of ONE full line. A bullet takes one line or two (docs/03, Rule 1).

What it prints:
  HEADER lines (name, contact, headline), SKILLS lines and BULLETS, each with its character count.
  LONG: a bullet of three lines, or a second line of only a word or two (up to 15 characters past the band).
  "short" is only a mark: fine when the line says it all, so never add words to it. Skills and header lines
  are not flagged, because lines heavy in capital letters are wider on the page. Check those in the render
  (tools/check_render.ps1 or tools/check_render.sh).

Character count is only a stand-in for width on the page. The render is the real test.
Reading .docx needs python-docx (pip install python-docx). Without it, use the .md version.
Always exits 0, so an AI can run it after every edit without the run "failing".
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
from build_resume import clean  # noqa: E402

BULLET_MARK = re.compile(r"^\s*([-*•▪●]|\d+[.)])\s+")
HEADING_MD = re.compile(r"^\s*#{1,6}\s+")
STUB = 15          # characters past one full line that leave only a word or two on the second
BAND_LINE = re.compile(r"line width band.*?(\d{2,3})\s*(?:-|to)\s*(\d{2,3})", re.I)


def read_lines(path):
    """Return a list of (kind_hint, text). kind_hint is 'heading', 'bullet' or 'text'."""
    if path.suffix.lower() == ".docx":
        try:
            import docx  # python-docx
        except ImportError:
            print(f"python-docx is not installed. Run: {paths.pip_line('python-docx')}")
            print("Or run this script on the .md copy of the resume instead.")
            return None
        out = []
        for p in docx.Document(str(path)).paragraphs:
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "").lower()
            ppr = p._p.pPr
            numbered = ppr is not None and ppr.numPr is not None
            if style.startswith("heading") or style == "title":
                out.append(("heading", text))
            elif numbered or "list" in style or BULLET_MARK.match(text):
                out.append(("bullet", BULLET_MARK.sub("", text)))
            else:
                out.append(("text", text))
        return out
    out = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        text = raw.strip()
        if not text:
            continue
        if HEADING_MD.match(text):
            out.append(("heading", HEADING_MD.sub("", text)))
        elif BULLET_MARK.match(text):
            out.append(("bullet", clean(BULLET_MARK.sub("", text))))         # as it is printed: without the ** around bold words
        else:
            out.append(("text", clean(text)))
    return out


def find_band(argv, start):
    """Band from --band, else from RESUME-RULES.md in the data folder (or searched upward from the resume)."""
    if "--band" in argv:
        i = argv.index("--band")
        m = re.match(r"(\d+)\s*-\s*(\d+)", argv[i + 1] if i + 1 < len(argv) else "")
        if m:
            return int(m.group(1)), int(m.group(2)), "--band"
        print("Could not read --band. Write it like: --band 95-110")
    for folder in [paths.data_dir(), start, *start.parents, Path.cwd()]:
        rules = folder / "RESUME-RULES.md"
        if not rules.exists():
            rules = folder / "profile" / "RESUME-RULES.md"
        if rules.exists():
            for line in rules.read_text(encoding="utf-8", errors="replace").splitlines():
                m = BAND_LINE.search(line)
                if m:
                    return int(m.group(1)), int(m.group(2)), str(rules)
            break
    return None


def sort_lines(lines):
    """-> (header, skills, bullets). Everything before the first section heading after the name is header, bullets under a heading with
    "skill" in it are skills, all other bullets are bullets."""
    section, seen_heading = "header", 0
    header, skills, bullets = [], [], []
    for kind, text in lines:
        if kind == "heading":
            seen_heading += 1
            if seen_heading > 1:
                section = "skills" if "skill" in text.lower() else "body"
            continue
        if section == "header":
            header.append(text)
        elif kind == "bullet" and section == "skills":
            skills.append(text)
        elif kind == "bullet":
            bullets.append(text)
        elif section == "skills" and ":" in text[:40]:
            skills.append(text)
    return header, skills, bullets


def mark_for(length, band):
    """What to say behind a bullet of this length. band is (lowest, highest, where it comes from)."""
    if length < band[0]:
        return "  short"
    if length > 2 * band[1]:
        return "  LONG: three lines"
    if band[1] < length <= band[1] + STUB:
        return "  LONG: a second line of only a word or two"
    return ""


def show(title, items, band=None):
    """Prints the lines with their lengths, with marks when there is a band. -> how many are too long."""
    if not items:
        return 0
    print(f"{title} ({len(items)})")
    bad = 0
    for t in items:
        n = len(t)
        mark = mark_for(n, band) if band else ""
        bad += "LONG" in mark
        print(f"  {n:>4}  {t[:90]}{'...' if len(t) > 90 else ''}{mark}")
    print()
    return bad


def main():
    argv = sys.argv[1:]
    files = [a for a in argv if not a.startswith("--") and not re.match(r"^\d+\s*-\s*\d+$", a)]
    if not files:
        print(__doc__)
        return
    path = Path(files[0]).resolve()
    if not path.exists():
        print(f"File not found: {path}")
        return
    lines = read_lines(path)
    if lines is None:
        return
    band = find_band(argv, path.parent)
    header, skills, bullets = sort_lines(lines)

    print(f"Resume: {path.name}")
    if band:
        lo, hi, src = band
        print(f"Bullet band: {lo} to {hi} characters (from {src})")
    else:
        print("No band set, so nothing is flagged. Set one with --band A-B, or add this line to")
        print("RESUME-RULES.md in the data folder:  Line width band (Rule 1): A to B")
    print()

    show("HEADER lines (not flagged; check the render)", header)
    show("SKILLS lines (not flagged; capital-heavy lines need a lower limit)", skills)
    bad = show("BULLETS", bullets, band)

    if band:
        if bad:
            print(f"Result: {bad} of {len(bullets)} bullets are too long. Cut or split those, then run again.")
        else:
            print(f"Result: none of the {len(bullets)} bullets is too long. Now check the render, where the page decides.")
    longest = max(bullets, key=len, default="")
    if longest:
        print(f"Longest bullet: {len(longest)} characters.")



if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never fail the run, just explain
        print(f"widths.py could not finish: {e}")
    sys.exit(0)
