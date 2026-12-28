"""build_resume.py: build the resume (.docx + .pdf) and run the quality gate on it.

Usage:
  <python> tools/build_resume.py <data>/resume/resume.md
  options: --pages 2 (allowed pages, default 1)   --spacing compact|snug|normal|roomy, and with --allow-short \
relaxed|airy|large|loose|open|wide (force a layout)
           --suffix Healthcare (variant name)       --profile <folder> (where RESUME-RULES, VOICE, NUMBERS live)
           --out <folder> (write elsewhere, for samples and tests)   --no-pdf (Word file only, no gate)
           --paper a4|letter (default: the "Paper:" line in RESUME-RULES.md, else letter, for the US and Canada)
           --publish (the user has approved the draft: it becomes the live resume. Refused while a check fails)
           --skip-critic (with --publish, when the user wants the page without the blind comparison of compare.py. It warns. Also --user-approved)
           --allow-short (a thin page may pass, only after the user said there is nothing more to tell: docs/03)
  <python> tools/build_resume.py --letter <data>/cover-letters/<company>.md     a one-page letter that matches the resume. The file holds
           only the letter's text, with an empty line between paragraphs. Name and contact line come from resume.md. Exits 1 while it has
           a banned word, an open [placeholder], a number that isn't confirmed in NUMBERS.md, a sentence from an example, more than 350 words
           or a second page.
  <python> tools/build_resume.py --check-docx <file.docx>     before a Word file the user made goes to an employer: comments, tracked
           changes, hidden text, files inside and the names in its properties. It only reads. Exits 1 when an employer could find something.

What it does:
  1. Builds First_Last_Resume.docx: one column, Calibri, real Title, Heading and bullet styles, contact details
     in the page body, no tables, text boxes, images, headers or footers. That is what ATS software reads best.
  2. Makes the PDF (Word on Windows, else LibreOffice) in the likeliest of four tight layouts and keeps the
     one that fills the page best without going past the allowed page count.
  3. Puts the result in <data>/resume/draft/ and runs the QUALITY GATE on it. <data>/resume/live/ is what the user approved, so it only
     changes with --publish. Then the previous files go to <data>/resume/history/NN_YYYY-MM-DD/. Nothing is deleted.
  4. Renders every page to <data>/resume/preview/page-N.png.
  5. Exits 1 if anything FAILs. Fix it in resume.md, then build again.
  6. The AI then OPENS AND LOOKS AT the page images and works through the visual checklist in docs/03.
     A script can't judge how a page looks.
Needs python-docx. Better with pypdf (text check) and pypdfium2 + pillow (page images). pdftoppm also works.
The resume.md format is shown in examples/john-smith/resume.md.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

FONT = "Calibri"
ACCENT = (0x1F, 0x3A, 0x5F)
GRAY = (0x40, 0x40, 0x40)
TIERS = {  # tightest first. All of them are tight: a page is filled with lines, never with the space between them.
    "compact": dict(body=10, after=0.5, section=8, role=5, lr=0.6, tb=0.5, line=1.0, name=22),
    "snug": dict(body=10.5, after=0.7, section=9, role=6, lr=0.6, tb=0.5, line=1.0, name=24),
    "normal": dict(body=10.5, after=1.2, section=11, role=7, lr=0.6, tb=0.55, line=1.02, name=24),
    "roomy": dict(body=10.5, after=1.7, section=13, role=8, lr=0.6, tb=0.6, line=1.04, name=26),
}
OPEN = {  # only with --allow-short: every true fact is on the page, and it should still look finished
    "relaxed": dict(body=10.5, after=2.2, section=16, role=10, lr=0.6, tb=0.7, line=1.08, name=26),
    "airy": dict(body=10.5, after=3, section=21, role=13, lr=0.6, tb=0.8, line=1.12, name=28),
    "large": dict(body=11, after=3, section=20, role=12, lr=0.6, tb=0.75, line=1.1, name=28),
    "loose": dict(body=10.5, after=4.5, section=25, role=16, lr=0.6, tb=0.9, line=1.18, name=28),
    "open": dict(body=11, after=5.5, section=28, role=18, lr=0.6, tb=1, line=1.24, name=28),
    "wide": dict(body=11.5, after=6.5, section=31, role=20, lr=0.6, tb=1, line=1.3, name=28),
}
LAYOUTS = {**TIERS, **OPEN}
FULL, TOO_FULL = 0.85, 0.96                  # how much of the last page has to be used
SECOND = 0.5                                  # the last page of a resume with two pages
THIN_LINE = 0.5                               # a bullet shorter than half a line says little. It is only weak: nobody has to fill a line
INDENT = 0.2
# How wide each letter of the font is, in 1/2048 of its size. So a script can tell how much of a line a bullet fills, without Word.
_WIDTHS = {
    452: "'", 463: " ", 470: "il", 490: "j", 511: ",\u2019", 516: "I", 517: ".", 548: ":;", 621: "()", 625: "f", 627: "-", 653: "J", 667: "!",
    686: "t", 714: "r", 791: "/\\", 801: "s", 809: "z", 821: '"', 861: "L", 866: "c\u00e7", 887: "x", 925: "v", 927: "y", 931: "k", 941: "FS",
    943: "|", 949: "?", 959: "Z", 964: "g", 981: "a\u00e4", 998: "TY", 1000: "E", 1019: "e\u00e8\u00e9", 1020: "#*+<=>~",
    1038: "$0123456789\u00a3\u20ac", 1058: "P", 1063: "X", 1064: "K", 1076: "bdhnpqu\u00fc\u00f1", 1080: "o\u00f6", 1092: "C", 1112: "R",
    1114: "B", 1162: "V", 1185: "A", 1260: "D", 1276: "H", 1292: "G", 1314: "U", 1322: "N", 1356: "O", 1378: "Q", 1397: "&", 1464: "%w",
    1636: "m", 1751: "M", 1822: "W", 1831: "@",
}
WIDTH = {c: w for w, letters in _WIDTHS.items() for c in letters}
DEFAULT_BANNED = [
    "leveraged", "spearheaded", "streamlined", "seamless", "seamlessly", "synergy", "orchestrated",
    "passionate", "dynamic", "results-driven", "go-getter", "in order to", "it is worth noting",
    "responsible for", "helped to", "utilized", "cutting-edge", "best-in-class", "proven track record",
    # words that fill a line and say nothing
    "ensuring", "in a timely manner", "as needed", "on a daily basis", "a wide range of", "a variety of", "fast-paced", "successfully",
    "effectively", "efficiently", "high-quality", "detail-oriented", "hardworking", "hard-working", "team player",
]
_MONTHS = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
           r"Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
MONTH = _MONTHS + r" \d{4}"
SEASONS = {"spring": 2, "summer": 5, "autumn": 8, "fall": 8, "winter": 0}          # the first of its three months, January is 0
_SEASON = rf"(?:{'|'.join(SEASONS)})s?"          # "Summers 2025 and 2026"
_STINT = rf"(?:{_MONTHS} to {MONTH}|(?:{MONTH}|\d{{4}}) to (?:{MONTH}|\d{{4}}|Present))"          # "May to Sep 2025" is one summer
DATE_RE = re.compile(rf"^({_STINT}(?:, {_STINT})*|{_SEASON} \d{{4}}(?:(?:, | and )\d{{4}})*|"
                     rf"(?:Expected )?(?:{MONTH}|\d{{4}})|In progress|Paused)$", re.I)

PAPER = {"letter": (8.5, 11), "a4": (8.27, 11.69)}       # inches


def inches(text, size=10.5):
    """The printed width of a text."""
    return sum(WIDTH.get(c, 1040) for c in text) / 2048 * size / 72


def broken(text: str, room: float, size: float = 10.5) -> list[str]:
    """The text as the page breaks it into lines."""
    lines = [""]
    for word in text.split():
        if lines[-1] and inches(f"{lines[-1]} {word}", size) > room:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def line_room(paper: str = "letter", tier: str = "normal") -> float:
    return PAPER[paper][0] - 2 * LAYOUTS[tier]["lr"] - INDENT


def skill_column(labels, size):
    """Where the tools start, so that "Software:" and its tools line up. 0 when a label is too long for that."""
    widest = max((inches(x, size) * 1.05 for x in labels), default=9)
    return widest + 0.15 if widest < 1.9 else 0


def one_line_job(title, where, dates, room, size):
    return inches(f"{title}, {where}", size) * 1.03 + inches(dates, size) + 0.25 < room


def with_lines(next_items):
    """A job or a project, not a certificate."""
    return bool(next_items) and next_items[0][0] in ("bullet", "labelled", "text")


def on_two_lines(t, title, where, dates, room, next_items):
    """A job with bullets shows its employer on a line of its own. A certificate or a degree needs that only when it is too long."""
    return bool(where) and (with_lines(next_items) or not one_line_job(title, where, dates, room, t["body"]))


def _has_jobs(section):
    return any(kind == "role" for kind, _, _ in section["items"])


def _column_of(section, size):
    """The skill_column of a section. A section with jobs has no such column."""
    if _has_jobs(section):
        return 0
    return skill_column([a for kind, a, _ in section["items"] if kind == "labelled"], size)


def estimate(doc: dict, tier: str, paper: str = "letter") -> tuple[int, float]:
    """-> (pages, share of the last page that is used), worked out from the letter widths. Within about 3% of the real page."""
    t = LAYOUTS[tier]
    size, room = t["body"], PAPER[paper][0] - 2 * t["lr"]
    row, y = t["body"] * 1.2207 * t["line"], t["name"] * 1.2207          # the heights of one line of text and of the name, in points
    headline = 1 + 12 * 1.2207 * t["line"] if doc["headline"] else 0
    contact = 2 + 10 * 1.2207 * t["line"] if doc["contact"] else 0
    y += headline + contact
    for s in doc["sections"]:
        y += t["section"] + (size + 1) * 1.2207 + 5
        jobs, column = _has_jobs(s), _column_of(s, size)
        last, items = "", list(s["items"])
        while items:
            kind, a, b = items.pop(0)
            if kind == "role":
                _, firm, place = items.pop(0) if items and items[0][0] == "org" else ("", "", "")
                where = ", ".join(x for x in (firm, place) if x)
                gap = t["role"] if last and last != "role" else 0
                y += gap + row * (2 if on_two_lines(t, a, where, b, room, items) else 1) + t["after"]
            elif kind == "labelled" and not jobs:
                y += row * len(broken(b, room - (column or INDENT), size)) + t["after"]
            else:
                indent = INDENT if kind in ("bullet", "labelled") else 0
                y += row * len(broken(f"{a} {b}".strip(), room - indent, size)) + t["after"]
            last = kind
    space, high = (PAPER[paper][1] - 2 * t["tb"]) * 72, PAPER[paper][1] * 72
    pages = max(1, -(-int(y - t["after"]) // int(space)))
    return pages, (y - t["after"] - (pages - 1) * space + t["tb"] * 72) / high



def least_fill(allowed):
    return FULL if allowed == 1 else SECOND


def die(msg: str) -> NoReturn:
    print(msg)
    sys.exit(1)


def unlinked(s: str) -> str:
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", s).replace("__", "").strip()


def clean(s: str) -> str:
    return unlinked(s).replace("**", "").strip()


def parse(md: str) -> dict:
    doc = {"name": "", "contact": "", "headline": "", "sections": [], "bold": {}}
    sec = None
    for line in (raw.rstrip() for raw in md.splitlines()):
        if not line.strip():
            continue
        if line.startswith("# ") and not doc["name"]:
            doc["name"] = clean(line[2:])
        elif line.startswith("## "):
            sec = {"title": clean(line[3:]), "items": []}
            doc["sections"].append(sec)
        elif sec is None:
            if line.lower().startswith("headline:"):
                doc["headline"] = clean(line.split(":", 1)[1])
            elif not doc["contact"]:
                doc["contact"] = clean(line)
            else:
                doc["headline"] = doc["headline"] or clean(line)
        elif line.startswith("### "):
            left, _, right = line[4:].partition("|")
            sec["items"].append(("role", clean(left), clean(right)))
        elif line.lstrip().startswith(("- ", "* ")):
            body = line.lstrip()[2:]
            m = re.match(r"\*\*(.+?)\*\*\s*(.*)", body)
            sec["items"].append(("labelled", clean(m.group(1)), clean(m.group(2))) if m else ("bullet", clean(body), ""))
            parts = unlinked(m.group(2) if m else body).split("**")
            if len(parts) > 2 and len(parts) % 2:
                doc["bold"]["".join(parts)] = parts          # "fell from **11% to 4%** in a year": every second part is printed bold
        elif line.startswith("**") and sec["items"] and sec["items"][-1][0] == "role":
            left, _, right = line.partition("|")
            sec["items"].append(("org", clean(left), clean(right)))
        else:
            sec["items"].append(("text", clean(line), ""))
    if not doc["name"]:
        die("resume.md needs the name on the first line, like: # First Last")
    return doc


def _set_page(d, t, paper):
    from docx.shared import Inches
    s = d.sections[0]
    s.page_width, s.page_height = (Inches(x) for x in PAPER[paper])
    s.left_margin = s.right_margin = Inches(t["lr"])
    s.top_margin = s.bottom_margin = Inches(t["tb"])


def _set_styles(d, t):
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    for sname in ("Normal", "List Bullet"):
        st = d.styles[sname]
        st.font.name, st.font.size = FONT, Pt(t["body"])
        st.paragraph_format.space_before = st.paragraph_format.space_after = Pt(0)
        st.paragraph_format.line_spacing = t["line"]
        for tight in st.element.get_or_add_pPr().findall(qn("w:contextualSpacing")):       # "no space between bullets", whatever the space is set to
            tight.getparent().remove(tight)
    d.styles["Normal"].element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    for sname, size in (("Title", t["name"]), ("Heading 1", t["body"] + 1)):  # real structure, plain look
        st = d.styles[sname]
        rpr, ppr = st.element.get_or_add_rPr(), st.element.get_or_add_pPr()
        for old in rpr.findall(qn("w:rFonts")) + ppr.findall(qn("w:pBdr")):
            old.getparent().remove(old)
        st.font.name, st.font.size, st.font.bold, st.font.italic = FONT, Pt(size), True, False
        st.font.color.rgb = RGBColor(*ACCENT)
        st.paragraph_format.space_before = st.paragraph_format.space_after = Pt(0)
        st.paragraph_format.line_spacing = 1.0


def _add_paragraph(d, before=0, after=0, style=None):
    from docx.shared import Pt
    p = d.add_paragraph(style=style)
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(before), Pt(after)
    return p


def _add_run(p, text, bold=False, size=None, color=None, spaced=0):
    """color is (red, green, blue). spaced is the extra room between letters, in twentieths of a point."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    if color is not None:
        r.font.color.rgb = RGBColor(*color)
    if spaced:
        gap = OxmlElement("w:spacing")
        gap.set(qn("w:val"), str(spaced))
        r._r.get_or_add_rPr().append(gap)


def _add_job_line(d, room, before, after):
    """A line with a tab at the right edge, which stays on the page of what follows it."""
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.shared import Inches
    p = _add_paragraph(d, before=before, after=after)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(room), WD_TAB_ALIGNMENT.RIGHT)
    p.paragraph_format.keep_with_next = True
    return p


def _add_job(d, t, room, title, dates, employer="", place="", before=0, rest=()):
    """Title left and dates right. Below it the employer left and the place right, or everything on one line for a certificate."""
    where = ", ".join(x for x in (employer, place) if x)
    two = on_two_lines(t, title, where, dates, room, rest)
    p = _add_job_line(d, room, before, 0 if two else t["after"])
    _add_run(p, title, bold=True)
    if where and not two:
        _add_run(p, f", {where}")
    if dates:
        _add_run(p, f"\t{dates}", bold=with_lines(rest), color=GRAY)
    if two:
        p = _add_job_line(d, room, 0, t["after"] + 0.5)
        _add_run(p, employer or place, color=ACCENT)
        if employer and place:
            _add_run(p, f"\t{place}", color=GRAY)


def _add_head(d, doc, t):
    """Name, headline and contact line, in the body of the page."""
    _add_run(_add_paragraph(d, style="Title"), doc["name"], bold=True, size=t["name"], color=ACCENT)
    if doc["headline"]:
        _add_run(_add_paragraph(d, before=1), doc["headline"], bold=True, size=12, color=GRAY)
    if doc["contact"]:
        _add_run(_add_paragraph(d, before=2), doc["contact"], size=10, color=GRAY)


def _add_heading(d, t, title):
    """A section's title in capitals, with a rule under it."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    h = _add_paragraph(d, before=t["section"], after=4, style="Heading 1")
    h.paragraph_format.keep_with_next = True
    _add_run(h, title.upper(), bold=True, color=ACCENT, spaced=16)
    border, bottom = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "1F3A5F")):
        bottom.set(qn(k), v)
    border.append(bottom)
    h._p.get_or_add_pPr().append(border)


def _add_skill_row(d, t, label, tools, column):
    from docx.shared import Inches
    p = _add_paragraph(d, after=t["after"])
    pf = p.paragraph_format
    pf.left_indent, pf.first_line_indent = Inches(column or INDENT), Inches(-(column or INDENT))
    if column:
        pf.tab_stops.add_tab_stop(Inches(column))
    _add_run(p, label, bold=True)
    _add_run(p, ("\t" if column else " ") + tools)


def _add_bullet(d, t, label, words, bold_parts):
    """label is None for a plain bullet. bold_parts splits the words: every second part is printed bold."""
    from docx.shared import Inches, Pt
    p = d.add_paragraph(style="List Bullet")
    pf = p.paragraph_format
    pf.space_after, pf.left_indent, pf.first_line_indent = Pt(t["after"]), Inches(INDENT), Inches(-0.15)
    pf.tab_stops.add_tab_stop(Inches(INDENT))
    if label is not None:
        _add_run(p, label + " ", bold=True)
    for n, part in enumerate(bold_parts.get(words, [words])):
        if part:
            _add_run(p, part, bold=n % 2 == 1)


def _add_section(d, doc, sec, t, room):
    _add_heading(d, t, sec["title"])
    jobs, column = _has_jobs(sec), _column_of(sec, t["body"])
    items, last = list(sec["items"]), ""
    while items:
        kind, a, b = items.pop(0)
        if kind == "role":
            _, employer, place = items.pop(0) if items and items[0][0] == "org" else ("", "", "")
            gap = t["role"] if last and last != "role" else 0          # certificates stay close together
            _add_job(d, t, room, a, b, employer, place, before=gap, rest=items)
        elif kind == "org":
            _add_job(d, t, room, a, b)
        elif kind == "labelled" and not jobs:
            _add_skill_row(d, t, a, b, column)
        elif kind == "labelled":
            _add_bullet(d, t, a, b, doc["bold"])
        elif kind == "bullet":
            _add_bullet(d, t, None, a, doc["bold"])
        else:
            _add_run(_add_paragraph(d, after=t["after"]), a)
        last = kind


def _set_entry_times(path, created):
    """Zip entry times otherwise carry the build computer's clock."""
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            item.date_time = created.timetuple()[:6]
            zout.writestr(item, zin.read(item.filename))
    tmp.replace(path)


def build_docx(doc: dict, path: Path, tier: str = "normal", created: dt.datetime | None = None, paper: str = "letter") -> None:
    try:
        import docx
        import docx.shared      # an empty folder with that name can be imported too
    except ImportError:
        die(f"python-docx is not installed. Ask the user, then run: {paths.pip_line('python-docx')}")
    t = LAYOUTS[tier]
    d = docx.Document()
    _set_page(d, t, paper)
    _set_styles(d, t)
    _add_head(d, doc, t)
    room = PAPER[paper][0] - 2 * t["lr"]
    for sec in doc["sections"]:
        _add_section(d, doc, sec, t, room)

    cp = d.core_properties
    cp.title, cp.author, cp.last_modified_by = f"{doc['name']} Resume", doc["name"], doc["name"]
    cp.comments = cp.keywords = cp.subject = ""
    if created:
        cp.created = cp.modified = created
    d.save(str(path))
    if created:
        _set_entry_times(path, created)


BLOCKED = (" Word is on this computer? Then a sandbox may be blocking it: ask the user, and run the same command outside the sandbox."
           if sys.platform == "win32" else "")

# The PowerShell program that lets Word make the PDF. It prints PAGES=<count>, or ERR=<why>, and for each paragraph that runs onto a
# second line: WRAP=<lines><tab><text of the last line><tab><first 70 characters>. The two paths come in through the environment.
WORD_SCRIPT = r"""
$w = $null
$d = $null
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
try {
    $w = New-Object -ComObject Word.Application
    $w.Visible = $false
    $w.DisplayAlerts = 0
    $d = $w.Documents.Open($env:JHA_DOCX, $false, $true, $false)
    $d.Repaginate()
    foreach ($p in $d.Paragraphs) {
        $t = $p.Range.Text.Trim()
        if (!$t) { continue }
        $a = $p.Range.Characters.First
        $b = $p.Range.Characters.Last
        # Information(10) is the height on the page, Information(3) the page number
        if (($a.Information(10) -ne $b.Information(10)) -or ($a.Information(3) -ne $b.Information(3))) {
            $n = $p.Range.ComputeStatistics(1)          # how many lines
            # Halve the range until $lo is the first character of the last line
            $lo = $p.Range.Start
            $e = $p.Range.End - 1
            $z = $d.Range($e - 1, $e)
            $line = $z.Information(10)
            $page = $z.Information(3)
            $hi = $e - 1
            while ($lo -lt $hi) {
                $m = [int][Math]::Floor(($lo + $hi) / 2)
                $c = $d.Range($m, $m + 1)
                if ($c.Information(10) -eq $line -and $c.Information(3) -eq $page) { $hi = $m } else { $lo = $m + 1 }
            }
            $tail = $d.Range($lo, $e).Text -replace '\s+', ' '
            Write-Output ('WRAP=' + $n + [char]9 + $tail + [char]9 + $t.Substring(0, [Math]::Min(70, $t.Length)))
        }
    }
    $d.ExportAsFixedFormat($env:JHA_PDF, 17)
    Write-Output ('PAGES=' + $d.ComputeStatistics(2))
}
catch { Write-Output ('ERR=' + $_.Exception.Message) }
finally {
    if ($d) { $d.Close(0) | Out-Null }
    if ($w) { $w.Quit() | Out-Null }
}
"""


def wrapped(said):
    """Word's "lines<tab>last line<tab>first words" -> [first words, lines, last line]"""
    m = re.match(r"(\d+)\t([^\t]*)\t(.*)", said)
    return [m[3], int(m[1]), m[2].strip()] if m else said


def _word_pdf(docx_path, pdf_path):
    """make_pdf through Microsoft Word on Windows. None when Word did not make it."""
    try:        # the paths travel outside the script: PowerShell also ends a text at a curly quote, and then runs the rest of the folder's name
        env = {**os.environ, "JHA_DOCX": str(docx_path), "JHA_PDF": str(pdf_path)}
        out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", WORD_SCRIPT], env=env,
                             capture_output=True, encoding="utf-8", errors="replace", timeout=240).stdout
        m = re.search(r"PAGES=(\d+)", out)
        if m and pdf_path.exists():
            return dict(ok=True, pages=int(m.group(1)), how="Microsoft Word",
                        wraps=[wrapped(w.strip()) for w in re.findall(r"WRAP=(.*)", out)])
    except Exception:
        pass
    return None


def _libre_office_pdf(docx_path, pdf_path):
    """make_pdf through LibreOffice, which can't count pages or line breaks. None when it did not make it."""
    soffice = paths.libre_office()
    if not soffice:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(docx_path)],
                           capture_output=True, timeout=240)
            made = Path(tmp) / (docx_path.stem + ".pdf")
            if made.exists():
                shutil.copy(made, pdf_path)
                return dict(ok=True, pages=None, how="LibreOffice", wraps=None)
    except (OSError, subprocess.SubprocessError):        # it hangs or does not start: there is still the Word file
        pass
    return None


def make_pdf(docx_path: Path, pdf_path: Path) -> dict:
    """Returns dict(ok, pages, wraps, how). wraps lists paragraphs that run onto a second line (Word only)."""
    made = _word_pdf(docx_path, pdf_path) if sys.platform == "win32" else None
    return made or _libre_office_pdf(docx_path, pdf_path) or dict(ok=False, pages=None, how=None, wraps=None)



def pdf_text(pdf_path):
    try:
        import pypdf
        r = pypdf.PdfReader(str(pdf_path))
        return "\n".join(pg.extract_text() or "" for pg in r.pages), len(r.pages)
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", str(pdf_path), "-"], capture_output=True, text=True).stdout
        return out, out.count("\f") or None
    return None, None


def render_pages(pdf_path: Path, out_dir: Path, dpi: int = 110, name: str = "page") -> list[Path]:
    """Every page to out_dir/page-N.png. Returns the image paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(f"{name}-*.png"):
        old.unlink()
    try:
        import pypdfium2 as pdfium
        pdf, made = pdfium.PdfDocument(str(pdf_path)), []
        for i in range(len(pdf)):
            made.append(out_dir / f"{name}-{i + 1}.png")
            pdf[i].render(scale=dpi / 72).to_pil().save(made[-1])
        pdf.close()
        return made
    except Exception:
        pass
    if shutil.which("pdftoppm"):
        subprocess.run(["pdftoppm", "-png", "-r", str(dpi), str(pdf_path), str(out_dir / name)], capture_output=True)
        for p in out_dir.glob(f"{name}-*.png"):  # pdftoppm may zero-pad: page-01.png
            n = int(re.search(r"(\d+)\.png$", p.name).group(1))
            p.replace(out_dir / f"{name}-{n}.png")
        return sorted(out_dir.glob(f"{name}-*.png"))
    return []


def has_pillow() -> bool:
    return importlib.util.find_spec("PIL") is not None


def page_fill(png):
    """Share of the page height that holds content, from the image (0 to 1). None without pillow."""
    try:
        from PIL import Image
    except ImportError:
        return None
    img = Image.open(png).convert("L")
    w, h = img.size
    px = img.load()
    for y in range(h - 1, -1, -1):
        if any(px[x, y] < 200 for x in range(0, w, 3)):
            return y / h
    return 0.0


def scrub_pdf(pdf_path, doc, when):
    """Plain metadata only: title, author, fixed date. Used for the shared sample."""
    try:
        import pypdf
    except ImportError:
        return
    w = pypdf.PdfWriter()
    for pg in pypdf.PdfReader(str(pdf_path)).pages:
        w.add_page(pg)
    stamp = when.strftime("D:%Y%m%d%H%M%SZ")
    w.add_metadata({"/Title": f"{doc['name']} Resume", "/Author": doc["name"],
                    "/CreationDate": stamp, "/ModDate": stamp, "/Producer": "", "/Creator": ""})
    tmp = pdf_path.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        w.write(f)
    tmp.replace(pdf_path)


def archive_live(live, base=None):
    """Move the current live files to history/NN_YYYY-MM-DD/. Nothing is deleted. With base, only the files of that
    resume, so building one version never touches another."""
    current = [p for p in live.glob("*") if p.suffix.lower() in (".docx", ".pdf") and (base is None or p.stem == base)]
    if not current:
        return None
    hist = live.parent / "history"
    hist.mkdir(parents=True, exist_ok=True)
    used = []          # the numbers of the folders that are there
    for p in hist.iterdir():
        m = re.match(r"(\d+)_", p.name)
        if m and p.is_dir():
            used.append(int(m.group(1)))
    dest = hist / f"{max(used, default=0) + 1:02d}_{dt.date.today().isoformat()}"
    dest.mkdir()
    with open(hist / "README.md", "a", encoding="utf-8") as f:
        for p in current:
            shutil.move(str(p), dest / p.name)
        f.write(f"- {dest.name}: replaced on {dt.date.today().isoformat()}. What changed and why: \n")
    return dest


def publish(built, live, base, archive=True):
    """Put finished files in live/, after moving the old ones to history/. Called only once a build has worked, so a
    failed build never leaves the user without their approved resume."""
    # complete copies first: a full disk must not cost the approved resume
    fresh = [Path(shutil.copy(f, live / f"{f.name}.new")) for f in built]
    moved = archive_live(live, base) if archive else None
    for f in fresh:
        os.replace(f, f.with_suffix(""))
    return moved


PERCENT = re.compile(r"\s?(?:%|per\s?cent\b)", re.I)
MONEY = re.compile(r"[$\u00a3\u20ac\u00a5\u20b9]|\b(?:USD|CAD|AUD|NZD|GBP|EUR|CHF|SEK|NOK|DKK|PLN|CZK|HUF|RON|INR|SGD|HKD|ZAR|JPY|kr|Rs)\b|"
                   r"\b(?:dollar|pound|euro|franc|rupee)", re.I)
FIGURE = re.compile(r"(?<![\w./])\d[\d,]*(?:\.\d+)?"
                    r"(?![\d/]|(?!(?:yrs?|hrs?|mins?|bn|km)\b)[A-Za-z]{2})")    # not the 3 in "S3", not "24/7". "15yrs" counts
_SMALL = "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER_WORDS = {**{w: n for n, w in enumerate(_SMALL, 2)}, **{w: n * 10 for n, w in enumerate(_TENS, 2)}, "one": 1}
_ONES = rf"(?:(?:{'|'.join(_TENS)})(?:[- ](?:one|{'|'.join(_SMALL[:8])}))?|{'|'.join(sorted(_SMALL, key=len, reverse=True))})"
_BIG = r"(?:hundred|thousand|million)"
# "six", "twenty-five", "a hundred", "forty thousand", "two hundred and fifty": one number each
_LARGE = (rf"(?:{_ONES}|one|a(?=[- ]{_BIG}))(?:[- ]{_BIG}\b)+"
          rf"(?:(?:[- ]and)?[- ](?:{_ONES}|one)(?![\w])(?:[- ]{_BIG}\b)*)?")
WORD_NUMBER = rf"(?<![\w-])(?:{_LARGE}|{_ONES}(?![\w]))"
# What can stand after a number: time, people, places and things that are counted
UNIT = (r"(?:years?|yrs?|months?|weeks?|days?|hours?|minutes?|shifts?|evenings?|nights?|weekends?|"
        r"people|persons?|staff|employees?|colleagues?|members?|hires?|starters?|"
        r"trainees?|apprentices?|volunteers?|drivers?|nurses?|technicians?|engineers?|teachers?|students?|pupils?|"
        r"children|residents?|patients?|clients?|customers?|guests?|"
        r"tables?|orders?|calls?|tickets?|cases?|claims?|files?|stores?|shops?|sites?|locations?|clinics?|offices?|"
        r"branch(?:es)?|depots?|warehouses?|schools?|wards?|"
        r"kitchens?|teams?|crews?|lines?|departments?|count(?:y|ies)|countr(?:y|ies)|vans?|trucks?|vehicles?|beds?|rooms?|"
        r"projects?|procedures?|suppliers?|per ?cent|"
        r"stylists?|barbers?|cashiers?|cooks?|chefs?|baristas?|servers?|managers?|supervisors?|agents?|analysts?|developers?|"
        r"assistants?|cleaners?|carers?|"
        r"guards?|officers?|operators?|mechanics?|electricians?|welders?|porters?|interns?|contractors?|vendors?|"
        r"users?|devices?|machines?|computers?|"
        r"invoices?|reports?|pallets?|parcels?|deliveries|delivery|drops?|chairs?|units?|accounts?|languages?|awards?|"
        r"dollars?|pounds?|euros?|covers?|meals?)")
# More that is counted in words, like "nine hospitals". Not in UNIT: after a year they are no count ("led 2025 product launches")
_THINGS = (r"(?:hospitals|hotels|restaurants|pharmacies|buildings|homes|houses|apartments|properties|factories|farms|salons|gyms|labs|"
           r"libraries|companies|businesses|"
           r"emails|messages|appointments|bookings|lessons|events|interviews|contracts|cars|buses|boxes|samples|prescriptions|"
           r"families|babies|products|visits|routes|"
           r"flights|animals|repairs|installations)")
# "six dental clinics", "a fourteen-person team", "a team of six", and a hundred or more of anything. Not "two of our clinics"
SPELLED = re.compile(
    rf"(?<![\w-]){_LARGE}|"
    rf"{WORD_NUMBER}(?=(?:[- ](?!(?:of|and|or|to|a|an|the|in|on|at|for|with)\b)[A-Za-z][\w'\u2019]*){{0,2}}?[- ](?:{UNIT}|{_THINGS})(?![A-Za-z]))|"
    rf"(?:(?<=team of )|(?<=crew of )|(?<=staff of )|(?<=group of )){WORD_NUMBER}", re.I)


def _digits(m):
    total = part = 0
    for word in re.split(r"[- ]", m.group().lower()):
        if word == "hundred":
            part = (part or 1) * 100
        elif word in ("thousand", "million"):
            total, part = total + (part or 1) * (1000 if word == "thousand" else 1000000), 0
        else:
            part += 1 if word == "a" else NUMBER_WORDS.get(word, 0)          # "and" adds nothing
    return str(total + part)


# A number that belongs to a name: "I-9", "W-2s", "H-1B", "COVID-19", "ISO 9001:2015", "Microsoft 365", "Class 1 licence".
# Not the first word of a sentence: "Managed 14".
NAMED = re.compile(
    r"(?<![\w-])(?:[A-Z]{1,6}-\d+[sAB]?(?![\w%]|,\d)|ISO(?:/IEC)?[ -]\d+)(?::\d{4})?|"
    # "Head Chef | Ran 300": after a bar or a colon, a verb is not a name
    r"(?<=\s)(?<![.!?;]\s)(?!(?<=[:|]\s)(?:[A-Za-z]{3,}(?:ed|ing)|Led|Ran|Runs?|Leads?|Manages?|Serves?|Covers?|Trains?|Built|Grew|Took|"
    r"Made|Held|Won|Cut|Sold|Oversaw|Saw|Kept|Wrote|Drove|Taught|Spent|Brought|Met)\b)"
    rf"(?!(?:{_MONTHS})\b)"
    r"(?!(?:With|Over|Under|About|For|Of|In|At|The|And|Than|To|From|By|Nearly|Almost|Around|Roughly|All|Our|My|Your|An?|Or)\b)"
    r"[A-Z][\w+.-]*\s+\d[\d.]*"
    r"(?![\d%]|,\d|\s*(?i:percent|hours?|people|staff|employees|sites|days|weeks|months|years|clinics|stores|shops|locations)\b)")
# Numbers that are no claim: forms, plans and levels that are called by a number, clock times, dates, phone numbers, postcodes,
# the number of a job, and a year that says when: "401(k) plans", "1099 forms", "NVQ level 3", "24 hours a day", "req 4471", "the 2025 audit".
_NOT_A_COUNT = (r"(?!\s*(?:%|per ?cent|(?:people|staff(?!\s+(?:nurse|midwife|sergeant|officer|engineer|accountant))|"
                r"employees|customers|patients|students|hours|days|orders|units|calls)\b))")
# Things that are counted. After "2000" or "job 450" one of these makes it a count, not a year or the number of a job
_PLURALS = (r"(?:people|staff|children|employees|customers|patients|students|hours|orders|units|calls|names|members|emails|sockets|tickets|"
            r"cases|files|invoices|records|items|covers|meals|drops|deliveries|parcels|pallets|clients|guests|users|devices|accounts|claims|"
            r"reports|contacts|subscribers|followers|entries|forms|boxes|samples|rooms|beds)")
_COUNTED = rf"(?!\s+(?:(?!(?:the|a|an|our|my|his|her|their|its|as|and|in|of)\b)[a-z-]+\s+)?{_PLURALS}\b)"
_YEAR = r"(?:19|20)\d\d\b"
_HOUR = r"(?<![\d.,])(?:1[0-2]|0?[1-9])(?:[.:]\d\d)?\s?(?:-|to)\s?"          # the 6 of "from 6 to 9 p.m."
CLOCK = re.compile(rf"(?:{_HOUR})?\b\d{{1,2}}(?:[.:]\d\d)?\s?[ap]\.?m\b\.?|\b\d{{1,2}}:\d\d", re.I)          # "9.30 am", "6 a.m.", "22:00"
KNOWN = re.compile("|".join((
    r"\b40[13]\s?\(?[kb]\b\)?", r"\b501\s?\(c\)(?:\s?\(\d+\))?",
    r"\b(?:1040|1099)s?\b(?=\s+(?:form|return|filing|contractor|statement)s?\b)", r"\b1099-(?:NEC|MISC|INT|DIV|K|R)\b", r"\bform\s+\d+\b",
    rf"\b(?:level|class|tier|grades?|band|category|year|stage)\s+(?:\d\d?|K(?=-))(?:\s?(?:-|\u2013|to|and)\s?\d\d?)?\b{_NOT_A_COUNT}",
    rf"\byears\s+\d\d?\s?(?:-|\u2013|to|and)\s?\d\d?\b{_NOT_A_COUNT}",          # "Years 7 to 11", a school's year groups
    r"(?:^\W*|[:|]\s+)(?:Windows|Microsoft|Office|Dynamics|Python|PowerShell|Java|AutoCAD|Excel|Android|iOS|SAP|Sage|OSHA|NFPA|NVQ|SVQ|"
    rf"HNC|HND|BTEC|GCSE)\s+\d+\b{_NOT_A_COUNT}",
    r"\bOSHA[ -]?(?:10|30)\b(?!\s*(?:%|per ?cent))", r"\bNFPA\s?\d+[A-Z]?\b",
    r"(?-i:\b(?:AS/NZS|BS EN|BS|AS)\s?\d{3,5}(?:[.-]\d+)*(?::(?:19|20)\d\d)?\b)",          # standards: "AS/NZS 3000", "BS 7671:2018"
    r"(?-i:(?<![$\u00a3\u20ac\w.,])\d{3}[ACDST]\b)",          # a trade's code: "309A"
    r"\b(?:5S|[23]D|4x4|[12]:[12]|360[- ](?:degree|feedback)|24x7|24[- ]?(?:hour|hr)(?!s))\b",
    r"\b24 hours a day\b", r"\b(?:7|seven) days a week\b", r"\b365 days a year\b",
    r"\b(?:give|gives|giving|gave)\s+(?:it\s+)?100\s?(?:%|per ?cent)", r"\b100\s?(?:%|per ?cent)\s+(?:committed|sure|certain)\b",
    r"\b(?:8|10|12)[- ]?(?:hour|hr) shifts?\b",
    # "a 120-hour certificate"
    r"\b\d+[- ](?:hours?|days?|weeks?|months?|years?)\s+(?:[A-Za-z]+\s+){0,3}"
    r"(?:certificate|course|diploma|apprenticeship|degree|program(?:me)?)\b",
    CLOCK.pattern,
    r"\b\d{4}-\d\d-\d\d\b", rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTHS}\b(?:,?\s+(?:19|20)\d\d\b)?",
    rf"\b{_MONTHS}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?\b(?!\s*(?:%|per ?cent|[a-z]+s\b)|\s+(?:new|more|extra|other|busy)\s+[a-z]+s\b)"
    r"(?:,?\s+(?:19|20)\d\d\b)?",
    # phone numbers
    r"(?<![\w$\u00a3\u20ac.,])(?:\+\d{1,3}[ .-]?)?(?:\(\d{2,5}\)[ .-]?)?"
    r"(?:\d{3}-\d{4}|\d{3}[.-]\d{3}[.-]\d{4}|0\d{2,4}(?:[ .-]\d{2,8}){1,3}|\d{3} \d{3} \d{4})(?![\w%])",
    r"\(0\d{1,4}\)[ .-]?\d{3,4}[ .-]\d{3,4}(?![\w%])",          # "(02) 9374 4000"
    r"\b1[38]00 \d{3} \d{3}\b", r"(?<=\+)\d[\d ().-]{7,}\d", r"\(\d{3}\)\s?\d{3}[ .-]\d{4}",
    r"\b[A-Z]\d[A-Z]\s?\d[A-Z]\d\b",          # a Canadian postcode
    # the number of a job
    r"\b(?:req(?:uisition)?|ref(?:erence)?|job|vacancy|posting|position|competition)\b\.?(?:\s*(?:no|number|id|code)\b\.?)?"
    r"\s*[:#]?\s*(?=[\w/-]*\d{3})[A-Z]{0,4}-?\d[\w/-]*"
    rf"(?![\w/-]|\s*(?:%|(?:per ?cent|times|{UNIT}|{_PLURALS})(?![A-Za-z])))",
    rf"\b(?:19|20)\d\d(?:\s+to\s+|\s?[-\u2013]\s?)(?:{_YEAR}|present\b){_COUNTED}",          # "2012-2016"
    # "valid to 2028", "My visa runs to 2030"
    r"\b(?:valid|good|renewed|expir\w+|runs?|visa|permit|licen[cs]\w*|certif\w+|card|registration|registered)\b[^\d.;]{0,30}?"
    rf"\b(?:to|through|thru|until)\s+{_YEAR}{_COUNTED}",
    rf"(?:\b(?:through|thru|expires?|expiring|by|class of|graduating|graduation)\s+|^\W*from\s+|,\s*){_YEAR}{_COUNTED}",
    r"(?:\b(?:in|since|during|throughout|before|until|after|the|early|late|spring|summer|fall|autumn|winter|season|"
    rf"(?:all|half|start|end|rest|spring|summer|fall|autumn|winter)\s+of)\s+|\(|\b{_MONTHS}\s+)"
    r"(?:19|20)\d\d\b(?!\s+(?:people|staff|employees|customers|patients|hours|orders|units))")), re.I)
ESTIMATE_WORDS = re.compile(r"\b(?:estimated?|about|around|roughly|approximately|nearly|almost|up to|identified|potential|possible)\b|~", re.I)
# Money that was found and never got back: the line says so.
FOUND_WORDS = re.compile(r"\b(?:identif\w+|potential\w*|possible|found|flagged|spotted|uncovered|detected|discovered|could|proposed|"
                         r"recommended)\b", re.I)
SAID_YES = re.compile(r"[*_(\s]*(?:(?:yes|ok|okay|confirmed|approved|correct|right)\b|[\u2713\u2714\u2705])", re.I)
SAID_NO = re.compile(r"\?|[\u2715-\u2718\u274c]|n['\u2019]t\b|\b(?:no|not|never|nobody|none|but|except|unless|open|pending|wrong|incorrect|"
                     r"false|disputed|declined|withdrawn|rejected|"
                     r"unconfirmed|unsure|maybe|waiting|change|to (?:confirm|check|ask|verify))\b", re.I)



def as_digits(text):
    return SPELLED.sub(_digits, text)


# Parts of the page where a number is a name or a date, not a claim about work
NO_CLAIMS = re.compile(r"skill|educat|certif|licen|course|training|language|interest|hobb|reference", re.I)


STUDY = re.compile(r"\b(?:stud\w+|degree|diploma|course|school|college|university|apprentic\w+)\b", re.I)


def month_of(name):
    return "jan feb mar apr may jun jul aug sep oct nov dec".split().index(name[:3].lower())


def stints(when):
    """The dates of a job -> [(first month, last month)], counted from year 0. "May to Sep 2025, May to Sep 2026" is two summers of
    five months, not the whole year and more in between."""
    now, out = dt.date.today(), []
    season = re.match(rf"({'|'.join(SEASONS)})s? ", when, re.I)
    if season:
        first = SEASONS[season[1].lower()]
        return [(int(y) * 12 + first, int(y) * 12 + first + 2) for y in re.findall(r"\b(?:19|20)\d\d\b", when)]
    for part in when.split(","):
        ends = re.findall(rf"(?:\b({_MONTHS}) )?\b((?:19|20)\d\d)\b|\b(Present)\b", part, re.I)
        if not ends:
            continue
        span = []
        for n, (month, year, today) in enumerate((ends[0], ends[-1])):
            number = month_of(month) if month else 11 * n
            span.append(now.year * 12 + now.month - 1 if today else int(year) * 12 + number)
        short = re.match(rf"\W*({_MONTHS}) to ", part, re.I)          # "May to Sep 2025": one year for both
        if short:
            span[0] = span[1] - (span[1] - month_of(short[1])) % 12
        out.append(tuple(span))
    return out


def dated(doc):
    """What the dates on the page show. -> (months of work, without counting the same month twice, months with school too,
    and every year between a start and an end)"""
    worked, studied, years = set(), set(), set()
    for s in doc["sections"]:
        is_work = not NO_CLAIMS.search(s["title"])
        for kind, _, when in s["items"]:
            for first, last in stints(when) if kind == "role" else []:
                months = range(first, last + 1)
                years.update(str(m // 12) for m in months)
                studied.update(months)
                if is_work:
                    worked.update(months)
    return len(worked), len(studied), years



# When and where they can work: "I am free to start in 2 weeks", "4 weeks' notice", "I live 20 minutes away".
# The number has to stand inside those words.
_TIME = r"(?:minutes?|mins?|hours?|hrs?|days?|weeks?|months?|shifts?|evenings?|nights?|weekends?)"
_KEEN = r"(?:(?:able|free|ready|happy|available|keen|glad|willing|like|love|want|hope|looking) )"
_SHIFTS = r"(?:\d+ [a-z-]+(?: (?:a|per) (?:week|month))?,? (?:and|plus|or) )"          # "3 evenings a week and 2 weekends a month"
AVAILABLE_BEFORE = re.compile(
    rf"(?:\bI(?: can| could| will| would|'d|\u2019d| am|'m|\u2019m)(?: also| be| only)* (?:{_KEEN}(?:to )?)?"
    r"(?:start|begin|work|do|join|take on|cover)|"
    rf"(?:^\W*|\bI(?: am|'m|\u2019m)(?: only)? |\bI |\band ){_KEEN}to (?:start|begin|work|do|join|cover)|"
    r"\band (?:can|could)(?: also)? (?:start|begin|work|do|join|cover)|"
    r"(?:^\W*|\bI(?: am|'m|\u2019m) |\band )available|\bavailability(?: is|:)?|\bnotice period(?: of| is|:)?|\bmy notice(?: is|:)?|"
    r"(?:^\W*|\bI(?: am|'m|\u2019m) )(?:looking for|seeking)|\bI can offer|\bstart date(?: is|:)?|"
    r"\bhear from you|(?:\bI(?: am|'m|\u2019m| will)?(?: be)? (?:moving|relocating|returning|return|move|relocate) (?:to|from|back)\b"
    r"[^\d.;,]{0,30}?|"
    r"\b(?:my|this) (?:course|contract|degree|studies|apprenticeship)(?: (?:ends|finishes))?|\bI will (?:call|follow up)))"
    rf"(?: (?:{_SHIFTS}|work|shifts?|in|after|within|on|from|for|with|at|the|next|a|an|up to|about|around|roughly|only|just|at least|"
    r"of|every|each|another|extra|part[- ]time|full[- ]time))*"
    r"\s*(?:\d+\s?(?:to|-|or|and)\s?)?$", re.I)
AVAILABLE_UNIT = re.compile(rf"\+?(?:\s?(?:to|-|or|and)\s?\d+)?[- ]?(?:[a-z]+ )?{_TIME}\b", re.I)
# The words that make it availability can also come after the number
AVAILABLE_AFTER = re.compile(
    rf"(?:\s?(?:to|-|or|and)\s?\d+)?[- ]?(?:[a-z]+ )?{_TIME}(?:['\u2019]s?)?(?:\s+(?:of\s+)?notice\b(?!\s+(?:letters?|boards?|of\b))|"
    r"(?:\s+(?:a|per|each)\s+(?:week|month))?(?:\s+(?:in|on|at|from)(?:\s+the)?\s+[\w-]+)?\s+(?:would\s+)?(?:suits?\s+me|works?\s+for\s+me)\b|"
    r"\s+(?:a|per|each)\s+(?:week|month)\s+(?:free|available)\b)", re.I)
# "I need at least 30 hours a week"
WANT_BEFORE = re.compile(r"\bI(?: would|'d|\u2019d)? (?:want|like|need|prefer)(?: at least| about| around| up to)*\s*"
                         r"(?:\d+\s?(?:to|-|or|and)\s?)?$", re.I)
WANT_AFTER = re.compile(r"(?:\s?(?:to|-|or|and)\s?\d+)?\s?(?:hours|hrs|shifts|days|evenings|nights|weekends) (?:a|per|each) week\b", re.I)
# "I live 20 minutes away", "I am 2 miles from the store"
NEAR_BEFORE = re.compile(r"\bI(?: am|'m|\u2019m| live)(?: only| just| about| under| within| less than)*\s*$", re.I)
NEAR_AFTER = re.compile(r"\s?(?:minutes?|mins?|hours?|miles?|km|kilometres?|kilometers?|blocks?)(?:['\u2019]s?)?"
                        r"(?: (?:drive|walk|ride))? (?:away|from)\b", re.I)
# A letter may say what the ad says
THEIRS_BEFORE = re.compile(
    r"\byour\s+(?:(?:current|existing|own|new|other|next|busy|growing)\s+)?(?:[\w-]+\s+of\s+|[\w-]+['\u2019]s\s+)?$|"
    r"\b(?:you|ad|advert|posting)(?:['\u2019]re| are)?\s+"
    r"(?:run|have|operate|serve|open(?:ing)?|add(?:ing)?|employ|plan(?:ning)?|hir(?:e|ing)|ask(?:s|ing)? for|wants?|needs?|lists?|says?|"
    r"mentions?|names?)\s+(?:(?:at least|about|over)\s+)?$", re.I)
THEIRS_AFTER = re.compile(r"^\s+(?:[A-Za-z-]+\s+){0,2}(?:that |which )?you (?:run|have|operate|serve|open|list|manage)\b", re.I)
MINE = re.compile(r"\bI\b|(?i:\b(?:my|me|we|our)\b)")
# "Previously supervised 40 people": no "I", and still about the person who writes
OWN_DEEDS = re.compile(
    r"\W*(?:(?:previously|recently|also|currently|then|and),?\s+)*(?!(?:based|founded|established|located|named|ranked|listed)\b)"
    r"(?:[a-z]{3,}ed|ran|led|built|grew|took|made|held|won|cut|sold|oversaw|saw|kept|wrote|drove|taught|spent|brought|met)\b", re.I)
# What the writer wants to be paid, and nothing else: "My expected salary is $60,000", "I am asking for $22 an hour"
_PAID = r"(?:salary|pay|wage|rate|compensation)"
_AMOUNT = r"[$\u00a3\u20ac]?\s?\d[\d,.]*k?"
PAY_BEFORE = re.compile(
    r"(?:\b(?:expected|desired|target|current|posted|advertised|stated|listed|asking|minimum) (?:hourly |annual |base )?"
    rf"{_PAID}|\b{_PAID} (?:expectations?|requirements?|range|band)|"
    rf"\b(?:my|your|the) (?:hourly |annual |day |base )?{_PAID}(?=\s*(?:is\b|would\b|of\b|:))|"
    r"\bmy expectations?(?=\s*(?:is\b|are\b|:))|"
    rf"\b(?:{_PAID}|range) you (?:list|post|give|state|offer|advertise)\w*,?|\bmy (?:asking price|fee)|\bI(?: am|'m|\u2019m) asking|"
    r"^\W*asking|"
    r"\bI(?: would|'d|\u2019d)? (?:expect|seek|want|like|accept)|\bI(?: would be|'d be|\u2019d be| am|'m|\u2019m) happy with|"
    r"\bI(?: am|'m|\u2019m) (?:expecting|seeking|looking for|after))"
    r"(?:\s*[:~,]|\s+(?:is|are|of|would|be|for|about|around|roughly|approximately|at least|between|from|in|the|range|region|a|an|salary|"
    rf"raise|{_PAID})\b|\s*(?:CAD|USD|AUD|NZD|GBP|EUR)\b|"
    rf"\s*{_AMOUNT}\s*(?:-|to\b|and\b))*\s*[$\u00a3\u20ac]?$", re.I)
PAY_AFTER = re.compile(
    rf"k?(?:\s*(?:-|to|and)\s*{_AMOUNT})?(?:\s+(?:CAD|USD|AUD|NZD|GBP|EUR))?(?:\s+(?:a|an|per)\s+(?:year|hour|annum|week|day))?"
    rf"\s+(?:is|would be)\s+(?:my (?:{_PAID}|expect\w+|asking)|what I(?: am|'m|\u2019m)? (?:expect|ask|looking)\w*)", re.I)
PAY_AGREED = re.compile(r"\b(?:works? for me|suits? me|happy with|is fine (?:for|with) me)\b", re.I)


# A thing, a rate or money with a year makes it a count: "2017 orders", "2000 used bikes", "2000 a day", "2000 EUR"
_JOINING = (r"(?:the|a|an|our|my|his|her|their|its|as|and|or|in|of|on|at|to|for|with|from|by|when|while|until|onwards|across|towards|unless|"
            r"whereas|is|was|has|this|i|we|he|she|they)\b")
_MODIFIER = rf"(?!{_JOINING})[a-z-]+\s+"
COUNT_AFTER = re.compile(
    r"\s?(?:\+|[$\u00a3\u20ac]|(?:[kmx]|of|plus|or more|daily|weekly|monthly|(?:a|an|per|each|every) (?:day|week|month|year|shift|night|hour)|"
    r"USD|CAD|AUD|NZD|GBP|EUR|CHF)\b)|"
    rf"\s+(?:{_MODIFIER}){{0,2}}(?:{_PLURALS}|men|women|personnel|kg|km|kwh|ft|sq)\b|"
    # any other plural: "bikes", "PCs"
    rf"\s+(?:(?![a-z-]+ing\b){_MODIFIER})?(?!{_JOINING})(?-i:[a-z]+(?<![su])s|[A-Z]{{2,}}s)(?![\w'\u2019])|"
    r"\s*(?:-|to|and|or)\s*\d[\d,]{3,}\s+[a-z]+s\b", re.I)          # "2000 to 2,500 guests"
COUNT_BEFORE = re.compile(rf"(?:{MONEY.pattern})\s?$|\b(?:team|crew|staff|group) of $", re.I)


def a_date(plain, m):
    """A year from 1950 to next year that stands alone says when, whatever word stands before it."""
    year = m.group().rstrip(",")          # FIGURE takes the comma of "from 2017, with" along
    return bool(re.fullmatch(r"19[5-9]\d|20\d\d", year) and int(year) <= dt.date.today().year + 1 and is_count(plain, m)
                and not COUNT_BEFORE.search(plain[:m.start()]) and not COUNT_AFTER.match(plain, m.start() + len(year)))


# The words around "7 years" that tell what kind of number it is. Before: what stands in front of the number. After: what follows the unit.
_EARLY_OR_LATE_AFTER = re.compile(
    r"\s+(?:early|ahead|faster|sooner|quicker|less|shorter|late|later than|off|to spare|behind (?:schedule|target|plan))\b", re.I)
_CHANGE_BEFORE = re.compile(
    r"(?:\b(?:from|to|by|sav\w+|cut\w*|reduc\w+|shorten\w*|clear\w*|caught up)\s+(?:(?:about|over|a|an|the)\s+)*|"
    r"\b(?:backlog|arrears|delay|wait\w*|saving|reduction|gain) of\s+|[$\u00a3\u20ac])$", re.I)
_EXPERIENCE_AFTER = re.compile(r"(?:['\u2019]s?)?\s+(?:[\w-]+\s+){0,2}?(?:experience|veteran|career)\b", re.I)
_ROLE_AFTER = re.compile(r"\s+(?:of|as|in|on|at|behind)\b", re.I)
_WITHIN_BEFORE = re.compile(r"\b(?:in|within|inside|under|after)\s+(?:(?:just|only|about|around|under|less than|the first|an?)\s+)*$", re.I)
_LENGTH_BEFORE = re.compile(
    r"(?:\b(?:with|for|over|than|past|last|spent|have|has|had|bring|brings|bringing|offer|offering|plus|of|my|these)\s+"
    r"(?:(?:over|nearly|almost|about|around|roughly|some|the past|the last)\s+)*(?:an?\s+)?|\bexperience:\s*)$", re.I)
_LENGTH_AFTER = re.compile(
    r"(?:['\u2019]|\s*(?:[.,;:|)]|$)|"
    r"\s+(?:of|as|in|into|on|at|with|behind|under|across|there|here|later|now|total|and|an?|full|part|[a-z]+ing)\b|"
    r"\s+(?:retail|hospitality|care|sales|admin|service|security|logistics|management|childcare)\b)", re.I)


def tenure(plain, m, months):
    """"7 years" is fine when the dates on the page show at least that, and the words speak of experience. "Cleared an 18-month backlog",
    "doubled it in 3 months" and a change ("from 3 years to 1", "saved 2 months") are claims of their own."""
    unit = re.match(r"\+?[- ]?(years?|yrs?|months?)\b", plain[m.end():], re.I)
    before = plain[:m.start()]
    if not unit:
        return False
    after = plain[m.end() + unit.end():]
    number = float(m.group().replace(",", ""))
    if _EARLY_OR_LATE_AFTER.match(after) or _CHANGE_BEFORE.search(before):
        return False
    experience = _EXPERIENCE_AFTER.match(after)
    one_thing = unit[0].startswith("-") or number > 1 and not unit[1].lower().endswith("s")          # "an 18-month backlog"
    if one_thing and not experience:
        return False
    if _WITHIN_BEFORE.search(before):          # "In 6 years as a chef" is experience, "done in 6 months" is not
        if not (_ROLE_AFTER.match(after) and re.fullmatch(r"\W*(?:in|after)\s+", before, re.I)):
            return False
    said = experience or plain[m.end():].startswith("+") or _LENGTH_BEFORE.search(before) or _LENGTH_AFTER.match(after)
    slack = 6 if re.search(r"\b(?:almost|nearly)\s+$", before, re.I) else 0
    return bool(said) and number * (1 if unit[1][0].lower() == "m" else 12) <= months + slack


def available(plain, m):
    before, after = plain[:m.start()], plain[m.end():]
    if not is_count(plain, m):          # "$30 an hour works for me" is about pay, not about time
        return False
    return bool(AVAILABLE_BEFORE.search(before) and AVAILABLE_UNIT.match(after) or AVAILABLE_AFTER.match(after)
                or WANT_BEFORE.search(before) and WANT_AFTER.match(after) or NEAR_BEFORE.search(before) and NEAR_AFTER.match(after))


def about_pay(plain, m):
    other_share = PERCENT.match(plain, m.end()) and not re.search(r"\b(?:raise|commission)\b", plain, re.I)      # "my pass rate is 98%"
    counted_things = re.match(rf"\s+(?:[a-z-]+\s+)?{_PLURALS}\b", plain[m.end():], re.I)                  # "I want 20 new clients"
    if other_share or counted_things:
        return False
    return bool(PAY_BEFORE.search(plain[:m.start()]) or PAY_AFTER.match(plain, m.end()))


def is_count(plain, m):
    return not PERCENT.match(plain, m.end()) and not re.search(r"[$\u00a3\u20ac]$", plain[:m.start()])


def employer_name(stem):
    """"care-uk-4471" -> "care uk": the whole name of a letter's file, without the job's number. One word of it is not the employer."""
    words = [w for w in re.split(r"[-_ ]+", stem) if w]
    while words and (re.search(r"\d{3}", words[-1]) or words[-1].lower() == "req"):
        words.pop()
    return "" if not words or words[0].lower() in ("cover", "letter") else " ".join(words)


def names(employer, plain):
    """The line names the employer. A name has a capital: "dementia care" is not the firm Care."""
    found = employer and re.search(r"\b" + r"[\W_]*".join(map(re.escape, employer.split())) + r"\b", plain, re.I)
    return bool(found) and found[0] != found[0].lower()


def counted(plain, m):
    """What the number counts: the next words, or the words before it when nothing follows."""
    small = {"a", "an", "the", "of", "and", "or", "in", "on", "at", "to", "for", "with", "per", "is", "are", "that", "you"}
    for near, keep in ((plain[m.end():], slice(3)), (plain[:m.start()], slice(-2, None))):
        words = [w for w in re.findall(r"[a-z]+", re.split(r"[.!?;]\s", near)[0 if keep.stop else -1].lower()) if w not in small][keep]
        if words:
            return {w.rstrip("s") for w in words}
    return set()


def _about_the_employer(line, employer):
    """A sentence of a letter that speaks about the employer and not about the writer."""
    if MINE.search(line) or OWN_DEEDS.match(line):
        return False
    return bool(re.match(r"\W*your?\b", line, re.I) or names(employer, line) or re.search(r"\bthe (?:ad|advert|posting)\b", line, re.I))


def ad_numbers(lines, posting, employer):
    """The numbers of a letter that are about the employer: in the saved ad, or in a sentence that starts with "Your" or names them.
    -> {number: what it counts there}"""
    theirs = {}
    about = [x for x in lines if _about_the_employer(x, employer)]
    for plain in [*as_digits(posting).splitlines(), *about]:
        for m in FIGURE.finditer(plain):
            theirs.setdefault(m.group().replace(",", ""), set()).update(counted(plain, m))
    return theirs


def locked_figures(numbers_md):
    """NUMBERS.md -> [(set of numbers, row as {column: text})]. Only the Figure column counts: a date or an ID in
    another column is not a figure."""
    rows, head = [], None
    for line in numbers_md.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.lstrip().startswith("|") else None
        if not cells or set("".join(cells)) <= set("-: "):
            continue
        if head is None:
            head = [c.lower() for c in cells]
            continue
        row = dict(zip(head, cells))
        figure = re.sub(r"^\s*[A-Z]\d+\s*:", "", row.get("figure", cells[0]))
        figure = re.sub(WORD_NUMBER, _digits, figure, flags=re.I)          # "six clinics" in the table is 6
        rows.append(({n.replace(",", "") for n in FIGURE.findall(figure)}, row))
    return rows


def said_yes(cell):
    """The "Confirmed by user" column: a yes or the date of one, and nothing that takes it back."""
    day = re.match(r"[*_(\s]*(\d{4}-\d\d-\d\d)", cell)
    with contextlib.suppress(ValueError):
        if day and dt.date.fromisoformat(day[1]) or SAID_YES.match(cell):
            return not SAID_NO.search(cell)
    return False


TO_DO = ". Confirm it in NUMBERS.md (the figure, and the user's yes in 'Confirmed by user') or take it out"


def _names_no_claim(plain, m, years, months_of_work, months_with_school):
    """A year of the resume's own dates, a length of experience that those dates show, availability, or a date."""
    after = plain[m.end():]
    if m.group() in years and not re.match(rf"\s*{UNIT}(?![A-Za-z])", after, re.I) and is_count(plain, m):
        return True
    if tenure(plain, m, months_with_school if STUDY.search(plain) else months_of_work):
        return True
    return available(plain, m) or a_date(plain, m)


def _fine_in_a_letter(plain, m, number, theirs, posted):
    """A number of a letter that speaks about the employer or about the wanted pay, or a yes to what the ad says."""
    if THEIRS_BEFORE.search(plain[:m.start()]) or THEIRS_AFTER.match(plain[m.end():]) and is_count(plain, m):
        return True
    if theirs.get(number, set()) & counted(plain, m) and not MINE.search(plain) and not OWN_DEEDS.match(plain):
        return True
    return about_pay(plain, m) or number in posted and not is_count(plain, m) and bool(PAY_AGREED.search(plain))


def _whole_row(row):
    return " ".join(row.values()).lower()


def _confirmed(row):
    return said_yes(next((v for k, v in row.items() if "confirm" in k), ""))


def _figure_problem(number, text, plain, m, rows):
    """What is wrong with a number that claims something, by the rows of NUMBERS.md. None when nothing is."""
    where = f"in '{text[:40]}...'"
    mine = [row for figures, row in rows if number in figures]
    if not mine:
        return f"{number} {where} is not a locked figure"
    # 30% needs a locked 30%, and $30 a locked $30: "30 tickets" doesn't back them
    unit = "%" if PERCENT.match(plain, m.end()) else "$" if re.search(r"[$\u00a3\u20ac]$", plain[:m.start()]) else ""
    if unit:
        sign = PERCENT if unit == "%" else MONEY
        mine = [r for r in mine if sign.search(r.get("figure", next(iter(r.values()))))]
    if not mine:
        kind = "a percentage" if unit == "%" else "money"
        return f"{number} {where} is {kind} there, but not in NUMBERS.md. The Figure column writes the unit: 30%, $30 or 30"
    usable = [r for r in mine if "interview only" not in _whole_row(r) and _confirmed(r)]
    if not usable:
        why = ("for interviews only" if "interview only" in _whole_row(mine[0])
               else "not confirmed by the user yet. Their yes goes into 'Confirmed by user', as a date")
        return f"{number} {where} is " + why
    if all(re.match(r"identified", r.get("status", ""), re.I) for r in usable):
        if not FOUND_WORDS.search(text):
            return f"{number} {where} was found, not reached, so the line says identified or potential"
    elif all(re.match(r"estimated|identified", r.get("status", ""), re.I) for r in usable) and not ESTIMATE_WORDS.search(text):
        return f"{number} {where} is an estimate, so the line has to say so"
    return None


def check_numbers(lines: list, numbers_md: str, doc: dict | None = None, ad: tuple | None = None) -> list:
    """Every number must be a locked, confirmed figure, used the way it was locked. Numbers as words count too. -> list of problems.
    doc: the resume, whose dates show years and how long the user has worked. ad: for a letter, (the saved posting, the employer's name)."""
    rows, out = locked_figures(numbers_md), []
    work, school, years = dated(doc) if doc else (0, 0, set())
    plains = [NAMED.sub(" ", KNOWN.sub(" ", as_digits(text))) for text in lines]
    theirs = ad_numbers(plains, *ad) if ad else {}
    posted = {n.replace(",", "") for n in FIGURE.findall(ad[0])} if ad else set()
    for text, plain in zip(lines, plains):
        for m in FIGURE.finditer(plain):
            number = m.group().replace(",", "")
            if _names_no_claim(plain, m, years, work, school) or ad and _fine_in_a_letter(plain, m, number, theirs, posted):
                continue
            problem = _figure_problem(number, text, plain, m, rows)
            if problem:
                out.append(problem)
    return out


def sentences(text):
    return re.split(r"(?<=[.!?])\s+(?=[A-Z\"'\u201c])", text)          # not at "req. 4471"


def _word_starts(text):
    """The first five letters of every longer word, so that "depot" and "depots" match."""
    return {w[:5] for w in re.findall(r"[a-z]{4,}", text.lower())}


def number_meanings(lines, numbers_md):
    """Confirmed numbers in a line that shares no word with what they were confirmed for, like "14 depots" turned into "14 employees".
    A script can't judge meaning, so these are for the eye. -> list of notes."""
    rows, out = locked_figures(numbers_md), []
    for text in lines:
        said = CLOCK.sub(" ", as_digits(text))
        for m in FIGURE.finditer(said):
            n, percent = m.group().replace(",", ""), said[m.end():m.end() + 1] == "%"
            mine = [f"{row.get('figure', '')} {row.get('meaning', '')}" for figures, row in rows if n in figures]
            mine = [r for r in mine if (f"{n}%" in r.replace(",", "")) == percent] if percent else mine
            if any(n in figures for figures, _ in rows) and not any(_word_starts(text) & _word_starts(r) for r in mine):
                was = next(row.get("meaning") or row.get("figure", "") for figures, row in rows if n in figures)
                out.append(f"{m.group()}{'%' * percent} in '{text[:40]}...' was confirmed for: {was[:60]}")
    return out



def _letters_only(text):
    return re.sub(r"[\W_]+", "", text).lower()


def missing_text(doc, flat):
    """Parts of the resume that a machine can't read back from the PDF: contact details, dates and whole lines."""
    page = _letters_only(flat)
    lines = (x for s in doc["sections"] for _, a, b in s["items"] for x in (a, b))
    parts = [*re.split(r"\s*[|\u2022]\s*", doc["contact"]), doc["headline"], *lines]
    return [x for x in parts if _letters_only(x) and _letters_only(x) not in page]


def has_word(word, text):
    """The whole word or phrase, in lower case: "ai" is not in "trained"."""
    return bool(re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text))


# ---------- what else goes out with a Word file ----------

UNPACKED = 10 * 1024 * 1024      # of one part of a Word file. A resume needs far less, and a few kB can unpack to gigabytes
# The properties of a Word file that can tell something: the name of the XML element, and what it is called
_PROPERTIES = (("creator", "author"), ("lastModifiedBy", "last saved by"), ("title", "title"), ("subject", "subject"),
               ("description", "note"), ("keywords", "keywords"), ("Company", "company"), ("Manager", "manager"))


class TooBig(ValueError):
    pass


def _local(element):
    """The tag without its namespace."""
    return element.tag.rsplit("}", 1)[-1]


def _attribute(element, name):
    return next((v for k, v in element.attrib.items() if k.endswith("}" + name)), None)


def _text_of(element):
    """The text inside, taken-out text too, with single spaces."""
    return " ".join("".join(x.text or "" for x in element.iter() if _local(x) in ("t", "delText")).split())


def _examples(texts):
    """Up to three of the texts, to go behind a finding."""
    return "".join(f", '{t[:60]}'" for t in [t for t in texts if t][:3])


def _number_of(count, what):
    return f"{count} {what}{'' if count == 1 else 's'}"


def _properties(read):
    """The names in the file's properties. read(part) gives the elements of one part."""
    found = []
    for name in ("docProps/core.xml", "docProps/app.xml"):
        for e in read(name):
            for tag, label in _PROPERTIES:
                if _local(e) == tag and (e.text or "").strip():
                    found.append(f"{label} '{e.text.strip()}'")
    more = sum(_local(e) == "property" for e in read("docProps/custom.xml"))
    if more:
        found.append(f"{more} more that a program added, often an employer's computer")
    return found


def _read_word_file(path):
    """-> (elements of the pages, texts of the comments, properties, elements of the styles, number of files packed inside).
    Only reads. Raises ValueError for something that is not a Word file, TooBig for one that unpacks to too much."""
    with zipfile.ZipFile(path) as z:
        names, sizes = z.namelist(), []

        def read(name):
            if name not in names:
                return []
            if z.getinfo(name).compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):          # before 3.13, Python unpacks
                raise ValueError("packed in a way that Word never uses")                                  # all of a bzip2 or LZMA part at once
            with z.open(name) as f:
                data = f.read(UNPACKED + 1)          # never z.read(): the size that a file claims can be a lie
            sizes.append(len(data))
            if len(data) > UNPACKED or sum(sizes) > 3 * UNPACKED:          # many parts that are each small enough
                raise TooBig
            return list(ElementTree.fromstring(data).iter())

        def read_all(pattern):
            return [e for n in names if re.match(pattern, n) for e in read(n)]

        if not any(re.match(r"word/document\d*\.xml$", n) for n in names):
            raise ValueError("not a Word file")
        page = read_all(r"word/(document\d*|header\d*|footer\d*|footnotes|endnotes)\.xml$")
        comments = [_text_of(e) for e in read("word/comments.xml") if _local(e) == "comment"]
        props = _properties(read)
        looks = read_all(r"word/styles\d*\.xml$")
    inside = sum(n.startswith("word/embeddings/") for n in names)
    return page, comments, props, looks, inside


def _switched_off(element):
    return any(v in ("0", "false", "off") for k, v in element.attrib.items() if k.endswith("}val"))


def _hide_switches(element):
    """The "hidden" settings in the element's own run properties: True for on, False for switched off."""
    return [not _switched_off(x) for p in element if _local(p) == "rPr" for x in p if _local(x) in ("vanish", "specVanish")]


def _named_styles(element, properties, tag):
    """The style names that the element's properties point to."""
    return [_attribute(x, "val") for p in element if _local(p) == properties for x in p if _local(x) == tag]


def _hidden_texts(page, looks):
    """The text of every run that is hidden: by itself, by a style of its own, its paragraph or its table, or by the file's default."""
    styles = {_attribute(s, "styleId"): s for s in looks if _local(s) == "style"}

    def by_style(name, seen=()):
        """True when this style, or one it is based on, hides its text."""
        style = styles.get(name)
        if style is None or name in seen:
            return False
        switches = _hide_switches(style)
        if switches:
            return any(switches)
        based = next((_attribute(x, "val") for x in style if _local(x) == "basedOn"), None)
        return by_style(based, (*seen, name))

    usual = [name for name, s in styles.items()
             if _attribute(s, "type") == "paragraph" and _attribute(s, "default") in ("1", "true", "on")]
    around = {}             # run -> the styles it gets from its paragraph and its table
    for box in page:
        if _local(box) in ("p", "tbl"):
            mine = _named_styles(box, "pPr", "pStyle") + _named_styles(box, "tblPr", "tblStyle")
            mine = mine or (usual if _local(box) == "p" else [])
            for r in box.iter():
                around.setdefault(r, []).extend(mine)
    all_hidden = any(any(_hide_switches(e)) for e in looks if _local(e) == "rPrDefault")

    def unseen(run):
        switches = _hide_switches(run)
        if switches:
            return any(switches)
        return all_hidden or any(map(by_style, _named_styles(run, "rPr", "rStyle") + around.get(run, [])))

    hidden = [_text_of(r) for r in page if _local(r) == "r" and unseen(r)]
    return [t for t in hidden if t]


def word_leftovers(path: Path) -> tuple[list, list]:
    """What goes out with a Word file besides what its page shows. -> (findings, names in its properties). The file is only read."""
    page, comments, props, looks, inside = _read_word_file(path)
    changes = [e for e in page if _local(e) in ("ins", "del", "moveFrom", "moveTo", "cellIns", "cellDel") or _local(e).endswith("PrChange")]
    hidden = _hidden_texts(page, looks)
    found = []
    if comments:
        found.append(_number_of(len(comments), "comment") + _examples(comments))
    if changes:
        gone = [_text_of(e) for e in changes if _local(e) in ("del", "moveFrom")]
        taken_out = ", and read what was taken out" + _examples(gone) if any(gone) else ""
        found.append(_number_of(len(changes), "tracked change") + ". Anyone can see them" + taken_out)
    if hidden:
        found.append("hidden text" + _examples(hidden))
    if inside:
        found.append(_number_of(inside, "file") + " packed inside, which can be opened: an attached document, or the table behind a chart")
    return found, props


def check_docx(path):
    try:
        found, props = word_leftovers(path)
    except TooBig:
        die(f"{path.name} was not looked into: what is inside unpacks to more than {UNPACKED >> 20} MB, far more than a resume holds. "
            "Don't send it. Build a new one from resume.md.")
    except Exception:
        die(f"{path.name} could not be looked into. This reads Word files (.docx) without a password. "
            "Another kind? Save a copy as .docx and check that one.")
    if found:
        print(f"{path.name}: an employer gets this too, although the page may not show it:\n" + "\n".join(f"  - {x}" for x in found))
    else:
        print(f"{path.name}: No comments, tracked changes, hidden text or files inside.")
    if props:
        print(f"Its properties, which anyone can read: {', '.join(props)}. All of it about the user, and fine to show?")
    if found:
        die("\nDon't send this file. Build a new one from resume.md (it carries none of this), or the user cleans a COPY in Word: "
            "accept all changes, delete all comments, and on Windows File, Info, Check for Issues, Inspect Document. "
            "Then check the copy. This file was not changed.")



def _voice_section(voice, title):
    """The text under a heading of VOICE.md, up to the next one."""
    return voice.split(title, 1)[1].split("\n## ", 1)[0] if title in voice else ""


def _own_words(added):
    """The words that the user added to the banned list: "- rockstar, ninja" without quotes counts too, and anything in quotes."""
    own = []
    for line in re.findall(r"^\s*[-*]\s+([^\"\n(]+?)\s*$", added, re.M):
        parts = line.split(",")
        if not all(len(part.split()) < 4 for part in parts):          # a sentence with a comma, not a list
            parts = [line]
        own += [part.strip() for part in parts]
    return own + re.findall(r'"([^"]+)"', added)


def _banned_words(voice):
    """The usual banned words and those of VOICE.md, without what it allows."""
    banned_block = "\n".join(x for x in _voice_section(voice, "## Banned").splitlines() if not x.lower().startswith("punctuation"))
    added = _voice_section(voice, "## Added by the user")
    own = _own_words(added)
    words = re.findall(r'"([^"]+)"', banned_block + added) + own
    unquoted = re.sub(r'"[^"]*"', "", banned_block)
    words += [w for w in re.split(r",\s*|\n", unquoted) if re.fullmatch(r"[a-z][a-z -]+", w.strip())]
    banned = list(DEFAULT_BANNED)
    own_lower = [w.lower() for w in own]
    for word in (x.strip(" ,.;:").lower() for x in words):
        long_enough = len(word) > 3 or (len(word) > 1 and word in own_lower)          # two or three letters only when the user added them
        if long_enough and word not in banned:
            banned.append(word)
    allowed = _voice_section(voice, "## Allowed").partition("\n")[2].lower()
    return [w for w in banned if not has_word(w, allowed)]


def read_profile(folder: Path | None) -> dict:
    """Width band, bullets per role, banned words and locked numbers from the user's files."""
    prof = {"band": None, "per_role": None, "banned": list(DEFAULT_BANNED), "numbers": None, "paper": None}
    if not folder:
        return prof

    def read(name):
        return (folder / name).read_text(encoding="utf-8", errors="replace") if (folder / name).exists() else ""

    rules, voice = read("RESUME-RULES.md"), read("VOICE.md")
    m = re.search(r"line width band.*?(\d{2,3})\s*(?:-|to)\s*(\d{2,3})", rules, re.I)
    prof["band"] = (int(m.group(1)), int(m.group(2))) if m else None
    m = re.search(r"^\W*paper\b[^:\n]*:\s*(a4|letter)\b", rules, re.I | re.M)
    prof["paper"] = m.group(1).lower() if m else None
    m = re.search(r"bullets per role.*?current\s+(\d+).*?previous\s+(\d+)", rules, re.I)
    prof["per_role"] = (int(m.group(1)), int(m.group(2))) if m else None
    prof["banned"] = _banned_words(voice)
    ours = any((folder / name).exists() for name in ("NUMBERS.md", "RESUME-RULES.md", "VOICE.md"))
    prof["numbers"] = read("NUMBERS.md") if ours else None          # a user's folder without the table has no confirmed number
    return prof



WORK = ("experience", "employment", "work history", "volunteering", "volunteer experience", "projects")
LAZY = re.compile(r"(?:serv(?:e|ed)(?! (?:[a-z]+ ){0,2}\W?\d)|help(?:ed)?|assist(?:ed)?|work(?:ed)?(?! out)|handled?|did|do|"
                  r"made? sure|making sure|responsible|participat\w+|in charge|involved|tasked|various|other)\b", re.I)
ABSOLUTE = re.compile(r"\b(?:never|always|nothing|nobody|flawless\w*|perfect\w*|every single)\b", re.I)


def jobs_in(doc, sections=WORK):
    """The bullets of every job, newest first."""
    jobs = []
    for s in doc["sections"]:
        if s["title"].lower().endswith(sections):
            for kind, a, b in s["items"]:
                if kind == "role":
                    jobs.append([])
                elif kind in ("bullet", "labelled") and jobs:
                    jobs[-1].append(f"{a} {b}".strip())
    return jobs


def cut(x, n=46):
    return f"'{x[:n]}{'...' if len(x) > n else ''}'"


def rows_of(doc):
    """-> (the bullets of every section, the rows of the skills)"""
    bullets, skills = [], []
    for s in doc["sections"]:
        rows = skills if "skill" in s["title"].lower() else bullets
        rows.extend((k, a, b) for k, a, b in s["items"] if k in ("bullet", "labelled"))
    return [f"{a} {b}".strip() for _, a, b in bullets], skills


def short_lines(doc, tier="normal", paper="letter"):
    """Bullets under half a line say little. One or two that say it all are fine."""
    size, room = LAYOUTS[tier]["body"], line_room(paper, tier)
    short = [(inches(x, size) / room, x) for job in jobs_in(doc) for x in job if inches(x, size) < THIN_LINE * room]
    return [f"{cut(x)} fills {int(wide * 100)}%" for wide, x in short] if len(short) > 2 else []


def skill_rows(doc, tier="normal", paper="letter"):
    """-> [(row, the room beside its label)]"""
    size, room = LAYOUTS[tier]["body"], line_room(paper, tier) + INDENT
    out = []
    for s in (s for s in doc["sections"] if "skill" in s["title"].lower()):
        column = _column_of(s, size)
        out += [(b if k == "labelled" else a, room - (column or INDENT)) for k, a, b in s["items"] if k in ("bullet", "labelled")]
    return out


def long_lines(doc, tier="normal", paper="letter"):
    """A bullet takes one line or two, a skills row one."""
    size, room = LAYOUTS[tier]["body"], line_room(paper, tier)
    bullets = [f"{cut(x)} takes {len(broken(x, room, size))} lines" for x in rows_of(doc)[0] if len(broken(x, room, size)) > 2]
    return bullets + [f"{cut(x)} is too long for one line" for x, wide in skill_rows(doc, tier, paper) if len(broken(x, wide, size)) > 1]


def stub(tail):
    """A last line with only a word or two."""
    return len(tail.split()) < 3


def lonely_words(doc, tier="normal", paper="letter"):
    """Anything that runs on and leaves only a word or two on its last line."""
    size, room = LAYOUTS[tier]["body"], line_room(paper, tier)
    plain = [(a, room + INDENT) for s in doc["sections"] for k, a, _ in s["items"] if k == "text"]
    bullets = [(x, room) for x in rows_of(doc)[0]]
    out = []
    for text, wide in plain + bullets + skill_rows(doc, tier, paper):
        rows = broken(text, wide, size)
        if len(rows) > 1 and stub(rows[-1]):
            out.append(f"'{rows[-1]}' stands alone under {cut(text, 30)}")
    return out


def worth(doc, pages, fill, tier, paper="letter", allowed=1):
    """Which layout suits this text best: the right page count, then one that passes, then full but not packed. A line that is a little
    too long doesn't make the whole page small: it gets shortened."""
    faults = len(long_lines(doc, tier, paper)) + len(lonely_words(doc, tier, paper))
    passes = not faults and least_fill(allowed) <= fill <= TOO_FULL
    fullness = fill if fill <= 0.93 else 1.86 - fill          # past 93%, fuller is worse again
    return pages == allowed, passes, fullness - 0.03 * faults


def _job_roles(doc):
    """(title, dates, the two items below it) of every job under experience, employment and work history."""
    for s in doc["sections"]:
        if s["title"].lower().endswith(WORK[:3]):
            for n, (kind, a, b) in enumerate(s["items"]):
                if kind == "role":
                    yield a, b, s["items"][n + 1:n + 3]


def _bold_results(doc):
    """Each bullet -> the words of it that are printed bold, without a label like "Orders:"."""
    out = {}
    for s in doc["sections"]:
        for kind, a, b in s["items"]:
            if kind in ("bullet", "labelled"):
                bold = doc["bold"].get(b if kind == "labelled" else a, [])[1::2]
                if kind == "labelled" and ":" not in (a[-1:], b[:1]):          # a bold label that is not "Orders:" counts too
                    bold = [a] + bold
                out[f"{a} {b}".strip()] = bold
    return out


def _bold_spot(doc, lines):
    """About half of a job's lines show their result in bold. -> the note when far fewer or far more do, else None."""
    results = _bold_results(doc)
    bold = [x for x in lines if results[x]]
    if len(lines) > 5 and len(bold) * 4 < len(lines):
        return ("Nothing stands out", f"{len(bold)} of {len(lines)} lines have their result in bold. About half should, a few words each: "
                                      "fell from **11% to 4%**")
    if len(bold) * 4 > len(lines) * 3 or any(len(part) > 45 for x in bold for part in results[x]):
        return ("Too much bold", "about half of the lines, and only the few words that say what came of it. Otherwise nothing stands out again")
    return None


def weak_spots(doc):
    """What a script can't fail without pushing somebody to make up a number, but a reader notices. -> [(name, note)]"""
    jobs, out = jobs_in(doc), []
    newest = next((job for job in [*jobs_in(doc, WORK[:3]), *jobs] if job), [])
    lazy = [cut(x) for job in jobs for x in job if LAZY.match(x)]
    if lazy:
        out.append(("Weak verbs", "; ".join(lazy[:6]) + ". Say what they did"))
    if jobs and len(newest) < 6:
        count = f"{len(newest)} line{'' if len(newest) == 1 else 's'}"
        out.append(("Newest job", f"{count}. Seven to nine is right after a year in a job"))
    absolute = [cut(x) for job in jobs for x in job if ABSOLUTE.search(x)]
    if absolute:
        out.append(("Too perfect", "; ".join(absolute[:4]) + ". Never, always, nothing: nobody believes it. A count, or leave it out"))
    roles = list(_job_roles(doc))
    undated = [f"{title}, {dates}".strip(", ") for title, dates, _ in roles if not re.search(r"\d", dates)]
    if undated:
        out.append(("No dates", "; ".join(undated) + ". Ask for the years, or leave the job out"))
    no_scope = [title for title, _, below in roles[:2] if not any(kind == "text" for kind, _, _ in below)]
    if no_scope:
        out.append(("Scope line", "; ".join(no_scope) + ". One line under the employer, before the bullets: how big the place is, "
                                                       "their part in it, who they report to"))
    skills = next((s for s in doc["sections"] if s["title"].lower().endswith("skills")), None)
    if skills and len(skills["items"]) < 4:
        out.append(("Skills", f"{len(skills['items'])} rows. Four or five, grouped, are read first by people and by software"))
    lines = [x for job in jobs for x in job]
    bold_spot = _bold_spot(doc, lines)
    if bold_spot:
        out.append(bold_spot)
    bare = [x for x in newest if not re.search(r"\d", x)]
    if newest and len(bare) * 2 > len(newest):
        out.append(("Proof", f"{len(newest) - len(bare)} of the {len(newest)} lines of the newest job say how many or how much. "
                             "Ask for more: at least half should"))
    return out


# ---------- the quality gate ----------
# Each row is (name, PASS | FAIL | LOOK | WEAK | SHORT | TODO, note).

def _row(name, ok, note):
    return (name, "PASS" if ok else "FAIL", note)


def _counts_as_bullet(section, kind):
    return kind == "bullet" or (kind == "labelled" and _has_jobs(section))      # "- **Scheduling:** moved 14 staff" under a job


def _page_count_row(doc, res, allowed, paper, tier):
    agreed = f"{allowed} {'is' if allowed == 1 else 'are'} agreed"
    if res["pages"] is None:          # LibreOffice made the PDF, and no add-on is there to open it
        worked_out = estimate(doc, tier, paper)[0]
        status = "FAIL" if worked_out > allowed else "LOOK"
        return ("Page count", status, f"not counted. Open the PDF: {agreed}. By the letter widths it is {worked_out}")
    return _row("Page count", res["pages"] == allowed, f"{res['pages']}, and {agreed}")


def _page_fill_row(doc, res, fill, allowed, paper, tier, short_ok):
    least = least_fill(allowed)
    if fill is None:
        by_widths = estimate(doc, tier, paper)[1]
        return ("Page fill", "LOOK", f"no pillow. By the letter widths about {by_widths:.0%}. At least {least:.0%} is needed")
    t = LAYOUTS[tier]

    def more(goal):
        """How many more lines bring the page to `goal`."""
        return int(-(-(goal - fill) * PAPER[paper][1] * 72 // (t["body"] * 1.2207 * t["line"] + t["after"])))

    thin = fill < least and res["pages"] == allowed
    if thin and short_ok:
        status = "SHORT"
    else:
        status = "FAIL" if thin or fill > TOO_FULL + 0.01 else "PASS"
    note = f"{int(fill * 100)}% of the last page, {least:.0%} to {TOO_FULL:.0%} is right"
    if thin:
        note += f". Room for {max(1, more(least + 0.01))} to {max(1, more(0.95))} more lines of true facts"
    return ("Page fill", status, note)


def _starting(among, said):
    """The first text that starts with the words Word gave, or None."""
    return next((x for x in among if x.startswith(said[:40])), None)


def _line_faults(doc, wraps, tier, paper):
    """-> (what takes too many lines, what leaves a word or two alone). From Word's line breaks when there are any, else from the
    letter widths. Each wrap of Word is [its first words, how many lines, what stands on the last one]."""
    if wraps is None:
        return long_lines(doc, tier, paper), lonely_words(doc, tier, paper)
    long, alone = [], []
    texts, skills = rows_of(doc)
    skills = [f"{a} {b}".strip() for _, a, b in skills]
    paragraphs = [a for s in doc["sections"] for k, a, _ in s["items"] if k == "text"]
    for wrap in wraps:
        said, count, tail = (wrap, 2, "") if isinstance(wrap, str) else wrap          # a note of an older build has the words only
        said = said.replace("\t", " ")          # Word has a tab after "Software:", resume.md a space
        if _starting(skills, said) or _starting(texts, said) and count > 2:
            long.append(f"{cut(said)} takes {count} lines")
        if tail and stub(tail) and (_starting(texts, said) or _starting(paragraphs, said) or _starting(skills, said)):
            alone.append(f"'{tail.strip()}' stands alone under {cut(said, 30)}")
    return long, alone


def _width_band_row(band, bullets, paper, tier):
    lo, hi = band
    room, size = line_room(paper, tier), LAYOUTS[tier]["body"]
    off = [f"{len(b)}: {b[:40]}..." for b in bullets if not lo <= len(b) <= hi and len(broken(b, room, size)) == 1]
    if off:
        return (f"Width band {lo}-{hi}", "LOOK", "; ".join(off) + ". Shorter than the band is fine when it says it all")
    return (f"Width band {lo}-{hi}", "PASS", f"every one-line bullet of the {len(bullets)} is in band")


def _bullets_per_role_row(doc, per_role):
    counts = []
    for s in doc["sections"]:
        if s["title"].lower().endswith(("experience", "employment", "work history")):
            for kind, _, _ in s["items"]:
                if kind == "role":
                    counts.append(0)
                elif _counts_as_bullet(s, kind) and counts:
                    counts[-1] += 1
    cur, prev = per_role
    ok = counts[:1] == [cur] and all(c == prev for c in counts[1:2])
    return _row("Bullets per role", ok, f"have {counts}, rules say current {cur}, previous {prev}")


def _lines_beside_bullets(section):
    """The plain and labelled lines of a section that don't count as bullets."""
    return [f"{a} {b}".strip() for k, a, b in section["items"] if k in ("text", "labelled") and not _counts_as_bullet(section, k)]


def _number_rows(doc, bullets, numbers_md):
    claims = [doc["headline"]]
    for s in doc["sections"]:
        if not NO_CLAIMS.search(s["title"]):
            claims += _lines_beside_bullets(s)
    claims += bullets
    wrong = check_numbers(claims, numbers_md, doc)
    if wrong:
        note = "; ".join(wrong) + (TO_DO if any(" not " in x or "interviews only" in x for x in wrong) else "")
    else:
        note = "every number in the headline, summary, scope lines and bullets is confirmed, or is a date or a name"
    rows = [_row("Numbers in NUMBERS.md", not wrong, note)]
    odd = number_meanings([x for c in claims for x in ([c] if c in bullets else sentences(c))], numbers_md)
    if odd:
        rows.append(("What numbers mean", "LOOK", "; ".join(odd)))
    named = [f"'{m.strip()}'" for b in claims for m in NAMED.findall(CLOCK.sub(" ", b))]
    if named:
        note = "read as part of a name, like Windows 11. If one is a count, it belongs in NUMBERS.md: " + ", ".join(named)
        rows.append(("Numbers in names", "LOOK", note))
    skill_lines = [x for s in doc["sections"] if "skill" in s["title"].lower() for x in _lines_beside_bullets(s)]
    loose = check_numbers(skill_lines, numbers_md, doc)
    if loose:
        note = "in the skills and not in NUMBERS.md, so check each against PROFILE.md: " + "; ".join(loose)
        rows.append(("Other numbers", "LOOK", note))
    return rows


def _text_order_row(doc, text):
    """What software that reads the PDF gets: the name first, the headings in order and every line."""
    if text is None:
        return ("ATS text order", "LOOK", "install pypdf to check")
    flat, probs, pos = re.sub(r"\s+", " ", text), [], -1
    if doc["name"].lower() not in flat[:200].lower():
        probs.append("name is not first, or the text can't be selected")
    for s in doc["sections"]:
        i = flat.find(s["title"].upper(), max(pos, 0))       # headings are printed in capitals: "experience" in the summary is not one
        if i < 0 or i < pos:
            probs.append(f"'{s['title']}' missing or out of order")
        pos = max(pos, i)
    lost = missing_text(doc, text)
    probs += [f"can't be read back: '{x[:40]}'" for x in lost[:4]]
    return _row("ATS text order", not probs, "; ".join(probs) or "every line can be selected, name first, headings in order")


def gate(doc: dict, prof: dict, res: dict, text: str | None, fill: float | None, allowed: int, paper: str = "letter",
         tier: str = "normal", short_ok: bool = False, src: Path | None = None) -> list:
    """The quality gate. res is what make_pdf gave, text what a machine reads from the PDF, fill how full the last page is."""
    bullets = [f"{a} {b}".strip() for s in doc["sections"] for k, a, b in s["items"] if _counts_as_bullet(s, k)]
    rows = [_page_count_row(doc, res, allowed, paper, tier), _page_fill_row(doc, res, fill, allowed, paper, tier, short_ok)]
    short = short_lines(doc, tier, paper)
    if short:
        more = f"; and {len(short) - 6} more" if len(short) > 6 else ""
        rows.append(("Thin lines", "WEAK", "; ".join(short[:6]) + more
                     + ". Ask with what, for whom or what came of it. Never add words to fill a line"))
    long, alone = _line_faults(doc, res["wraps"], tier, paper)
    rows.append(_row("Lonely words", not alone, "; ".join(alone) or "none"))
    paragraphs = [a for s in doc["sections"] for k, a, _ in s["items"] if k == "text"]
    same = copied(bullets + paragraphs, src) if src else []
    if same:
        note = "; ".join(same) + ". That is a sentence from an example. Say it in the user's own way, with their facts"
        rows.append(_row("Copied", False, note))
    rows += [(name, "WEAK", note) for name, note in weak_spots(doc)]
    no_long = "no bullet over two lines" + (", by the width of the letters. Check it in the image" if res["wraps"] is None else "")
    rows.append(_row("Line count", not long, "; ".join(long) or no_long))
    if prof["band"]:
        rows.append(_width_band_row(prof["band"], bullets, paper, tier))
    if prof["per_role"]:
        rows.append(_bullets_per_role_row(doc, prof["per_role"]))
    full = " ".join([doc["headline"]] + [f"{a} {b}" for s in doc["sections"] for _, a, b in s["items"]]).lower()
    hits = sorted(w for w in prof["banned"] if has_word(w, full))
    rows.append(_row("Banned words", not hits, ", ".join(hits) or f"none of {len(prof['banned'])}"))
    rows.append(_row("No em or en dashes", "\u2014" not in full and "\u2013" not in full, "checked every line"))
    if prof["numbers"] is not None:
        rows += _number_rows(doc, bullets, prof["numbers"])
    bad_dates = [b for s in doc["sections"] for k, _, b in s["items"] if k == "role" and b and not DATE_RE.match(b)]
    usual_dates = "Mon YYYY or YYYY, to Mon YYYY, YYYY or Present. Seasons: May to Sep 2025, May to Sep 2026, or Summers 2025 and 2026"
    rows.append(_row("One date format", not bad_dates, "; ".join(bad_dates) or usual_dates))
    rows.append(_text_order_row(doc, text))
    rows.append(("Visual check", "TODO", "open every page image and work through the visual checklist (docs/03)"))
    return rows



THIN = """The page has too few lines. A full page holds 41 to 45. Only true facts may fill it, so now, in this order:
  1. Look for confirmed facts that are not on the page yet: PROFILE.md, STORIES.md, SKILLS.md, NUMBERS.md.
  2. Ask the user ONE tick list: eight things that people in exactly this job also do, "just the letters, and a number or a few words for each". \
From these
     corners: money and orders, stock, who does what, standing in for somebody, new people, complaints, records, machines, \
safety and first aid, events and social media, school or clubs.
     Talk about their work, never about percentages, builds or checks.
  3. Write one bullet for each new fact, in their words, not in the words of the list: one line, or two. A bullet that says little lacks a fact:
     with what, for whom, how many, since when. Ask for that. Never add words to reach the right edge.
  4. Build again and open the picture. "That is everything", from the user, ends the questions (docs/03, "When there is nothing more")."""
FINISHED = ('YYYY-MM-DD | finished as it is, nothing more to add after the tick list: "<what they said>" | '
            'revisit when: a new job, course or project')



def _six_word_runs(text):
    words = re.findall(r"[\w']+", text.lower())
    return {" ".join(words[i:i + 6]) for i in range(len(words) - 5)}


def copied(lines, src):
    """Six words in a row that also stand in an example. The examples show how good looks. Their facts and sentences belong to
    somebody else."""
    examples = Path(__file__).resolve().parent.parent / "examples"
    if examples in Path(src).resolve().parents:
        return []
    theirs = set()
    for file in examples.rglob("*.md"):
        if file.name in ("resume.md", "cover-letter.md"):
            for line in file.read_text(encoding="utf-8").splitlines():
                theirs |= _six_word_runs(line)
    return [cut(x, 60) for x in lines if _six_word_runs(x) & theirs]


# A line of DECISIONS.md: "2027-01-08 | finished as it is, ... tick list | to stop | like this ...: "their words" ...". <...> is the blank form
_DONE = re.compile(r"^[-*|\s]*(\d{4}-\d\d-\d\d)\s*\|[^|\n]*finished as it is[^|\n]*(?:tick list|to stop|like this)"
                   r"[^|\n]*[\"\u201c](?!<)[^\"\u201d\n]{2,}[\"\u201d]", re.I | re.M)


def user_is_done(folders: list, today: dt.date | None = None) -> bool:
    """The user's own words in DECISIONS.md, the only thing that ends the questions early: nothing more to tell after the tick list,
    or they want to stop. It has no end date: what the user said stays said until the line is taken out (docs/03)."""
    today = today or dt.date.today()
    texts = [(f / "DECISIONS.md").read_text(encoding="utf-8", errors="replace") for f in folders if (f / "DECISIONS.md").exists()]
    for day in _DONE.findall("\n".join(texts)):
        with contextlib.suppress(ValueError):
            if dt.date.fromisoformat(day) <= today:
                return True
    return False



# ---------- the draft ----------

def fingerprint(file: Path | str) -> str:
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def free(files):
    """Word and PDF viewers lock a file. Better to find out before anything is moved."""
    for f in files:
        try:
            if f.exists():
                open(f, "ab").close()
        except PermissionError:
            die(f"{f.name} is open in another program. Ask the user to close it, then run this again.")


def to_draft(built, draft, base, record):
    """A build that is not approved yet, with a note of how it was made. The live resume is not touched."""
    draft.mkdir(parents=True, exist_ok=True)
    goal = {end: draft / f"{base}{end}" for end in (".docx", ".pdf", ".check")}
    free(goal.values())
    # complete copies first: a full disk must not cost the last draft
    fresh = {f.suffix: Path(shutil.copy(f, draft / f"{base}{f.suffix}.new")) for f in built}
    note = draft / f"{base}.check.new"
    note.write_text(json.dumps({**record, **{end: fingerprint(f) for end, f in fresh.items()}}), encoding="utf-8")
    fresh[".check"] = note
    for end, target in goal.items():
        if end in fresh:
            os.replace(fresh[end], target)
        else:
            target.unlink(missing_ok=True)
    return [goal[f.suffix] for f in built]


def ready_draft(draft, base, src):
    """-> (Word file, PDF, how they were made). The Word file has to be the one that was built from this text."""
    word, pdf = draft / f"{base}.docx", draft / f"{base}.pdf"
    if not word.exists():
        die(f"There is no draft called {base} in {draft}.")
    if not pdf.exists():
        die("The draft needs a PDF of the same name too, or nobody has seen the page. "
            "Save one from Word, Google Docs or Pages, or build again.")
    try:
        note = dict(json.loads((draft / f"{base}.check").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):        # never built, or the computer stopped in the middle
        note = {}
    if (note.get("source"), note.get(".docx")) != (fingerprint(src), fingerprint(word)):
        die("The text or the Word file changed after the last build. "
            "Every change goes into resume.md: build again and look at the page, then --publish.")
    return word, pdf, note


def file_name(*parts: str) -> str:
    """'José García', 'nestlé-44' -> Jose_Garcia_nestle_44"""
    plain = unicodedata.normalize("NFKD", " ".join(parts)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", plain).strip("_")


def _letter_with_head(src, folder):
    """The letter's text with "# Name" and the contact line on top, taken from resume.md when the letter has none."""
    text = src.read_text(encoding="utf-8").strip()
    if text.startswith("# "):
        return text
    resume = folder / "resume" / "resume.md"
    if not resume.exists():
        die(f"{resume} is missing, so the name is unknown. "
            "Write it on top of the letter: a line '# First Last' and a line with the contact details.")
    head = parse(resume.read_text(encoding="utf-8"))
    return f"# {head['name']}\n{head['contact']}\n\n{text}"


def _write_letter(doc, body, out, paper):
    """The head of the resume, then the letter's paragraphs, with margins of an inch. -> the paragraphs as printed."""
    build_docx(doc, out, "large", None, paper)
    import docx
    from docx.shared import Inches, Pt
    d = docx.Document(str(out))
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(d.sections[0], side, Inches(1))
    parts = [clean(p) for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    for n, part in enumerate(parts):
        p = d.add_paragraph(part)
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(18 if n == 0 else 0), Pt(9)
    d.core_properties.title = f"{doc['name']} Cover Letter"
    d.save(str(out))
    return parts


def _unconfirmed_in_letter(src, folder, said, numbers_md):
    """-> the problems of the letter's numbers, by NUMBERS.md, the resumes' dates and the saved ad."""
    resumes = [s for f in sorted((folder / "resume").glob("*.md")) for s in parse_sections(f)]     # their dates show how long they worked
    posting = folder / "applications" / f"{src.stem}-posting.md"          # docs/07 saves the ad there
    if not posting.exists():          # northwind_clinics_4471.md finds northwind-clinics-4471-posting.md
        posting = posting.with_name(posting.name.replace("_", "-"))
    ad_text = posting.read_text(encoding="utf-8", errors="replace")[:20000] if posting.exists() else ""         # a huge one is slow
    ad = (ad_text, employer_name(src.stem))          # "acme-4471.md": the employer
    number = next(iter(re.findall(r"\d{3,}", src.stem)), None)          # acme-4471.md: the job's number
    lines = [re.sub(rf"\b{number}\b", " ", x) for x in said] if number else said
    return check_numbers(lines, numbers_md, {"sections": resumes}, ad)


def letter(src: Path, paper: str | None = None) -> None:
    """The letter's text -> First_Last_Cover_Letter_<Company>.docx and .pdf next to it, in the look of the resume."""
    folder = src.parent.parent
    text = _letter_with_head(src, folder)
    first, _, rest = text.partition("\n")
    contact, _, body = rest.strip().partition("\n")
    doc, prof = {"name": clean(first[2:]), "contact": clean(contact), "headline": "", "sections": []}, read_profile(folder)
    if prof["numbers"] is None and paths.inside(src, paths.data_dir()):
        prof["numbers"] = ""
    paper = (paper or prof["paper"] or "letter").lower()
    out = src.parent / (file_name(doc["name"], "Cover Letter", src.stem) + ".docx")
    free([out, out.with_suffix(".pdf")])          # an open PDF can't be written over, and the old letter would stay next to the new one
    parts = _write_letter(doc, body, out, paper)
    text, words = "\n".join(parts), len(" ".join(parts).split())
    note = out.with_suffix(".check")
    note.unlink(missing_ok=True)
    res = make_pdf(out, out.with_suffix(".pdf"))
    if res["ok"]:
        note.write_text(json.dumps({"source": fingerprint(src)}), encoding="utf-8")         # compare.py: which text this PDF holds
    pages = res["pages"] or (pdf_text(out.with_suffix(".pdf"))[1] if res["ok"] else None)
    imgs = render_pages(out.with_suffix(".pdf"), src.parent / "preview", 110, "letter") if res["ok"] else []
    bad = sorted(w for w in prof["banned"] if has_word(w, text.lower()))
    bad += [x for x in ("\u2014", "\u2013") if x in text] + re.findall(r"\[[^\]\n]*\]", text)          # dashes and open [placeholders]
    pdf_line = (f"PDF: {out.with_suffix('.pdf')}" if res["ok"] else
                f"No Word or LibreOffice answered, so no PDF.{BLOCKED} Otherwise the user opens the Word file and saves it as a PDF.")
    print(f"Word file: {out}\n" + pdf_line)
    print(f"Pages: {pages or '?'} (one is right). Words: {words} (more than 350 is too long). To take out: {', '.join(bad) or 'nothing'}.")
    said = [x for p in parts for x in sentences(p)]
    same = copied(said, src)
    if same:
        print("COPIED from an example letter, so say it in the user's own way: " + "; ".join(same))
    loose = _unconfirmed_in_letter(src, folder, said, prof["numbers"]) if prof["numbers"] is not None else []
    if loose:
        print("Numbers that nobody confirmed: " + "; ".join(loose) + TO_DO + ". What the ad says is fine in words like \"your 18 clinics\".")
    if bad or same or loose or words > 350 or (pages or 1) > 1:
        die("\nNOT DONE. Fix this in the letter's text and build it again. Too long? Cut the weakest sentence.")
    if imgs:
        look_at = str(imgs[0])
    else:
        look_at = "no picture could be made, so open the PDF." if res["ok"] else "as soon as there is a PDF."
    print("Now OPEN AND LOOK AT the page: " + look_at
          + f"\nThen compare it with an example: <python> tools/compare.py --with office (or new-field) --letter {src}\nThen show it to the user.")



def parse_sections(resume):
    text = resume.read_text(encoding="utf-8", errors="replace")
    return parse(text)["sections"] if text.lstrip().startswith("# ") else []


def build_parser() -> argparse.ArgumentParser:
    """The options that the docstring explains. --help prints that, so no help texts here."""
    p = argparse.ArgumentParser(prog="build_resume.py", add_help=False, allow_abbrev=False)
    p.add_argument("source", nargs="?")
    p.add_argument("-h", "--help", action="store_true")
    p.add_argument("--pages", type=int, default=1)
    p.add_argument("--spacing", choices=list(LAYOUTS))
    p.add_argument("--paper", type=str.lower, choices=list(PAPER))
    for name in ("--letter", "--check-docx"):
        p.add_argument(name, nargs="?", const="")          # "" when the file is missing, to say which one is meant
    for name in ("--suffix", "--profile", "--out", "--meta-date"):
        p.add_argument(name)
    for name in ("--no-pdf", "--publish", "--allow-short"):
        p.add_argument(name, action="store_true")
    p.add_argument("--skip-critic", "--user-approved", action="store_true")
    return p


def _output_folders(out):
    """-> (where the finished files go, where the page pictures go). out is the folder of --out, or None."""
    if out:
        live = Path(out).resolve()
        if paths.inside(live, paths.data_dir() / "resume"):
            die("--out is for samples. The user's own resume is built without it, and becomes live with --publish.")
        return live, live / "preview"
    live = paths.data_dir() / "resume" / "live"
    return live, live.parent / "preview"


@dataclass
class _Build:
    """What one run of the builder works with."""
    doc: dict
    src: Path
    source_hash: str            # of src as it was read for this build. Word takes a while, and the user can save it again meanwhile
    base: str                   # First_Last_Resume, with the --suffix
    prof: dict
    prof_dir: Path | None
    paper: str
    allowed: int                # pages
    short_ok: bool              # --allow-short
    created: dt.datetime | None
    live: Path
    draft: Path
    previews: Path
    decisions: list             # the folders where DECISIONS.md can be
    out: str | None             # --out

    @property
    def keep_history(self):
        return not self.out

    def record(self):
        """What the note next to a draft says about it."""
        return {"source": self.source_hash, "text": str(self.src), "passed": False, "paper": self.paper, "pages": self.allowed,
                "short": self.short_ok}


def _prepare(args):
    """The options of a resume build -> _Build. Stops the run when they don't fit."""
    if not args.source:
        die("Which resume? Give the resume's text file, like <data>/resume/resume.md")
    src = Path(args.source).resolve()
    if not src.exists():
        die(f"Not found: {src}")
    source_hash = fingerprint(src)
    doc = parse(src.read_text(encoding="utf-8"))
    live, previews = _output_folders(args.out)
    draft = live / "draft" if args.out else live.parent / "draft"
    live.mkdir(parents=True, exist_ok=True)
    candidates = [Path(args.profile).resolve()] if args.profile else [src.parent, src.parent.parent]
    decisions = [*candidates, paths.data_dir()]
    prof_dir = next((c for c in candidates if (c / "RESUME-RULES.md").exists()), None)
    prof = read_profile(prof_dir)
    base = file_name(doc["name"], "Resume")
    if args.suffix:
        base += "_" + re.sub(r"[^A-Za-z0-9]+", "_", args.suffix).strip("_")
    created = dt.datetime.strptime(args.meta_date, "%Y-%m-%d") if args.meta_date else None
    if args.spacing in OPEN and not args.allow_short:
        die(f"The layout {args.spacing} is only for a short page that was agreed: --allow-short.")
    paper = (args.paper or prof["paper"] or "letter").lower()
    if args.allow_short and not user_is_done(decisions):
        die("--allow-short is only for a page that holds every true fact. Ask the tick list first (docs/03, 'Lines that get a call') "
            "and write more lines from it. It brought nothing more, or the user wants to stop? Then add a line to DECISIONS.md "
            "with their words (\"..., the user wants to stop: ...\" works too):\n  " + FINISHED)
    return _Build(doc, src, source_hash, base, prof, prof_dir, paper, args.pages, args.allow_short, created,
                  live, draft, previews, decisions, args.out)


def _failed_checks(run, pdf, note, built):
    """All checks once more, on the real file: NUMBERS.md or VOICE.md may have changed since. built: the PDF is the one that the
    build made, so its note about pages and line breaks still holds. -> one line for each check that fails."""
    with tempfile.TemporaryDirectory() as tmp:
        (text, count), imgs = pdf_text(pdf), render_pages(pdf, Path(tmp))
        pages = count or len(imgs) or (note.get("count") if built else None)
        res = {"pages": pages, "wraps": note.get("wraps") if built else None}
        rows = gate(run.doc, run.prof, res, text, page_fill(imgs[-1]) if imgs else None, note.get("pages", run.allowed),
                    note.get("paper", run.paper), note.get("layout", "normal"), note.get("short", False), run.src)
    return [f"  {name}: {what}" for name, status, what in rows if status == "FAIL"]


def _comparison_warning(run, skip_critic):
    """compare.py has to have seen this page. -> None, or what to warn about after --skip-critic. Stops the run without it."""
    import compare
    problem, only_gaps = compare.still_open(run.live.parent, run.src, run.base)
    if not problem or (only_gaps and user_is_done(run.decisions)):        # their line excuses gaps, --skip-critic the critic
        return None
    if not skip_critic:
        die(problem + "\nThe user has seen the page and wants it live as it is, without that? The same command with --skip-critic.")
    return "the comparison found gaps that are still open" if only_gaps else "this page was not compared with an example"


def _approve(run, skip_critic):
    """--publish: the draft that the user approved becomes the live resume."""
    if not run.prof_dir:
        die("There is no RESUME-RULES.md next to the resume, so its numbers were not checked. Use --profile <data folder>.")
    word, pdf, note = ready_draft(run.draft, run.base, run.src)
    ready, built = [word, pdf], note.get(".pdf") == fingerprint(pdf)       # else the user saved the PDF by hand
    failed = _failed_checks(run, pdf, note, built)
    if failed:
        die("This draft does not pass the checks. Fix it in resume.md, build again, look at the page, then --publish.\n" + "\n".join(failed))
    warning = None
    if run.keep_history:
        warning = _comparison_warning(run, skip_critic)
        free([run.live / f.name for f in ready])
    moved = publish(ready, run.live, run.base, run.keep_history)
    for f in [*ready, run.draft / f"{run.base}.check"]:
        with contextlib.suppress(PermissionError):      # still open on the user's screen
            f.unlink()
    print(f"Live now: {', '.join(f.name for f in ready)}" + (f"\nThe previous version is in {moved}" if moved else ""))
    if warning:
        print(f"WARNING: {warning}. It is live because of --skip-critic, which is for when the user asked for that. "
              "Tell them in plain words.")


def _word_only_draft(run, tier):
    """--no-pdf"""
    with tempfile.TemporaryDirectory() as tmp:
        tdocx = Path(tmp) / f"{run.base}.docx"
        build_docx(run.doc, tdocx, tier, run.created, run.paper)
        made, = to_draft([tdocx], run.draft, run.base, {**run.record(), "layout": tier})
    print(f"Draft: {made}\nNo PDF and no quality gate. Build again without --no-pdf before calling it done.")


def _layout_score(run, tier, pages, fill):
    return worth(run.doc, pages, fill, tier, run.paper, run.allowed)


def _layouts_to_try(run, spacing):
    """The layouts worth making a PDF of, the likeliest first. Word is slow, so only three."""
    if spacing:
        return [spacing]

    def by_estimate(tier):
        return _layout_score(run, tier, *estimate(run.doc, tier, run.paper))

    return sorted(LAYOUTS if run.short_ok else TIERS, key=by_estimate, reverse=True)[:3]


def _try_layouts(run, tiers, tmp):
    """Makes each layout in tmp until one passes, and keeps the best one in tmp/best.
    -> ((score, tier, result of make_pdf, text of the PDF, page fill), None), or (None, the tier) when no PDF came out."""
    best = None
    for tier in tiers:
        tdocx, tpdf = tmp / f"{run.base}.docx", tmp / f"{run.base}.pdf"
        build_docx(run.doc, tdocx, tier, run.created, run.paper)
        res = make_pdf(tdocx, tpdf)
        if not res["ok"]:
            return None, tier
        text, n = pdf_text(tpdf)
        res["pages"] = res["pages"] or n
        imgs = render_pages(tpdf, tmp / tier)
        res["pages"] = res["pages"] or len(imgs) or None
        fill = page_fill(imgs[-1]) if imgs else None
        filled = estimate(run.doc, tier, run.paper)[1] if fill is None else fill
        score = _layout_score(run, tier, res["pages"] or run.allowed, filled)
        if best is None or score > best[0]:
            best = (score, tier, res, text, fill)
            done = tmp / "best"
            done.mkdir(exist_ok=True)
            shutil.copy(tdocx, done / tdocx.name)
            shutil.copy(tpdf, done / tpdf.name)
        if score[1]:          # it passes
            break
    return best, None


def _draft_without_pdf_maker(run, tier, tdocx):
    """Neither Word nor LibreOffice: the page can only be worked out, and the Word file becomes the draft."""
    pages, fill = estimate(run.doc, tier, run.paper)
    res = {"pages": pages, "wraps": None}
    checks = gate(run.doc, run.prof, res, None, fill, run.allowed, run.paper, tier, run.short_ok, run.src)
    rows = [r for r in checks if r[1] in ("FAIL", "WEAK")]
    made, = to_draft([tdocx], run.draft, run.base, {**run.record(), "layout": tier})
    print("\n".join(f"  {status:<5} {name}: {note}" for name, status, note in rows))
    if any(r[1] == "FAIL" for r in rows):
        print(THIN if any(r[0] == "Page fill" and r[1] == "FAIL" for r in rows) else "Fix these in resume.md and build again.")
        sys.exit(1)
    print(f"Draft: {made}\nNo Word or LibreOffice answered, so no PDF, and the page was only worked out.{BLOCKED} "
          "Otherwise open the .docx in Word, Google Docs or Pages, save it as a PDF with the same name next to it, "
          "and go on with steps 4 and 5 in docs/03. --publish checks that PDF.")


def _print_gate(rows):
    pad = max(len(r[0]) for r in rows)
    print("\nQUALITY GATE")
    for name, status, note in rows:
        print(f"  {status:<4}  {name:<{pad}}  {note}")


def _print_verdict(rows):
    fails = [r for r in rows if r[1] == "FAIL"]
    weak = [r[0] for r in rows if r[1] == "WEAK"]
    if fails:
        print(f"\nNOT DONE: {len(fails)} check{'' if len(fails) == 1 else 's'} failed ({', '.join(r[0] for r in fails)}). "
              "--publish is refused until all of them pass.")
        if any(r[0] == "Page fill" for r in fails):
            print(THIN)
        else:
            print("Fix it in resume.md and build again. Too long? Cut or join the weakest lines. Never squeeze.")
    elif any(r[1] == "SHORT" for r in rows):
        print("\nIt may go out like this, but the page is not full. Tell the user so in plain words, and that new facts can go in "
              "at any time.")
    elif weak:
        print(f"\nThe checks pass, but a recruiter would stumble over: {', '.join(weak)} (WEAK above). "
              "Make these stronger with the user first. Never make up a number.")
    else:
        print("\nThe checks pass. A script can't see whether it is good, so three things are left before the user sees it:")


def _print_next_steps(run, imgs):
    if imgs:
        print("1. OPEN AND LOOK AT every page image (Claude Code: read the PNG. Codex: view the image. Antigravity: read_file):")
        print("\n".join(f"  {p}" for p in imgs))
    else:
        print(f"No page image could be made. Ask the user's OK for '{paths.pip_line('pypdfium2', 'pillow')}' and build "
              "again, or open the PDF on screen, take a screenshot and look at it.")
    draft_note = ("" if run.out else
                  " This is a draft: the live resume only changes when the user approves it and you run this again with --publish.")
    print("2. Read each line and ask \"so what?\". A half sentence that adds no fact goes (\"alongside leading the team\"). "
          "A short true line is better.\n"
          "3. Compare it with the closest example: <python> tools/compare.py --with first-job, hands-on, office or new-field. "
          "Then show the page to the user." + draft_note)


def _build_resume(run, spacing):
    """Makes the page in the best layout, saves it, and prints the quality gate. Ends the run with 1 while a check fails."""
    tiers = _layouts_to_try(run, spacing)
    with tempfile.TemporaryDirectory() as tmp:
        best, no_pdf_tier = _try_layouts(run, tiers, Path(tmp))
        if best is None:
            return _draft_without_pdf_maker(run, no_pdf_tier, Path(tmp) / f"{run.base}.docx")
        _, tier, res, text, fill = best
        rows = gate(run.doc, run.prof, res, text, fill, run.allowed, run.paper, tier, run.short_ok, run.src)
        failed = any(r[1] == "FAIL" for r in rows)
        built, moved = sorted((Path(tmp) / "best").iterdir()), None
        if run.created:
            scrub_pdf(Path(tmp) / "best" / f"{run.base}.pdf", run.doc, run.created)
        if run.out:
            moved, files = publish(built, run.live, run.base, run.keep_history), [run.live / f.name for f in built]
        else:
            passed = not failed and bool(run.prof_dir)
            note = {**run.record(), "layout": tier, "count": res["pages"], "wraps": res["wraps"], "passed": passed}
            files = to_draft(built, run.draft, run.base, note)
    out_docx, out_pdf = files
    imgs = render_pages(out_pdf, run.previews)

    paper = run.paper.upper() if run.paper == "a4" else "Letter"
    print(f"Word file: {out_docx}\nPDF ({res['how']}): {out_pdf}\nLayout: {tier}, {paper} paper")
    if moved:
        print(f"Previous version moved to {moved}. Say what changed in history/README.md.")
    if not run.prof_dir:
        print("No RESUME-RULES.md found: band, bullet counts and numbers were not checked, so it can't be published. "
              "Use --profile <data folder>.")
    _print_gate(rows)
    _print_verdict(rows)
    if failed:
        print("What it looks like so far, not for the user yet: " + (str(imgs[0]) if imgs else str(out_pdf)))
        sys.exit(1)
    _print_next_steps(run, imgs)
    sys.exit(0)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:]
    args = build_parser().parse_args(argv)
    if not argv or args.help:
        print(__doc__)
        return
    if args.check_docx is not None:
        if not Path(args.check_docx).is_file():
            die("--check-docx needs the Word file, like <data>/source/resume.docx")
        return check_docx(Path(args.check_docx))
    if args.letter is not None:
        if not Path(args.letter).is_file():
            die("--letter needs the file with the letter's text, like <data>/cover-letters/acme.md")
        return letter(Path(args.letter).resolve(), args.paper)
    run = _prepare(args)
    if args.publish:
        return _approve(run, args.skip_critic)
    if args.no_pdf:
        return _word_only_draft(run, args.spacing or "normal")
    _build_resume(run, args.spacing)


if __name__ == "__main__":
    main()
