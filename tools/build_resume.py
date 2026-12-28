"""build_resume.py: build the resume (.docx + .pdf) and run the quality gate on it.

Usage:
  <python> tools/build_resume.py <data>/resume/resume.md
  options: --pages 2 (allowed pages, default 1)   --spacing compact|snug|normal|roomy, and with --allow-short relaxed|airy|large|loose|open|wide (force a layout)
           --suffix Healthcare (variant name)       --profile <folder> (where RESUME-RULES, VOICE, NUMBERS live)
           --out <folder> (write elsewhere, for samples and tests)   --no-pdf (Word file only, no gate)
           --paper a4|letter (default: the "Paper:" line in RESUME-RULES.md, else letter, for the US and Canada)
           --publish (the user has approved the draft: it becomes the live resume. Refused while a check fails)
           --skip-critic (with --publish, when the user wants the page without the blind comparison of compare.py. It warns. Also --user-approved)
           --allow-short (a thin page or short lines may pass, only after the user said there is nothing more to tell: docs/03)
  <python> tools/build_resume.py --letter <data>/cover-letters/<company>.md     a one-page letter that matches the resume. The file holds
           only the letter's text, with an empty line between paragraphs. Name and contact line come from resume.md. Exits 1 while it has
           a banned word, an open [placeholder], a sentence from an example, more than 350 words or a second page.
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
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

FONT = "Calibri"
ACCENT = (0x1F, 0x3A, 0x5F)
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
FULL, TOO_FULL, LINE = 0.85, 0.96, 0.75      # how much of the last page and of each line has to be used
SECOND = 0.5                                  # the last page of a resume with two pages
EDGE, GOOD_EDGE = 0.85, 0.9                   # how far the bullets run to the right on average: less than the first fails, less than the second is weak
INDENT = 0.2
# How wide each letter of the font is, in 1/2048 of its size. So a script can tell how much of a line a bullet fills, without Word.
_WIDTHS = {452: "'", 463: " ", 470: "il", 490: "j", 511: ",\u2019", 516: "I", 517: ".", 548: ":;", 621: "()", 625: "f", 627: "-", 653: "J", 667: "!", 686: "t", 714: "r", 791: "/\\", 801: "s", 809: "z",
           821: '"', 861: "L", 866: "c\u00e7", 887: "x", 925: "v", 927: "y", 931: "k", 941: "FS", 943: "|", 949: "?", 959: "Z", 964: "g", 981: "a\u00e4", 998: "TY", 1000: "E", 1019: "e\u00e8\u00e9",
           1020: "#*+<=>~", 1038: "$0123456789\u00a3\u20ac", 1058: "P", 1063: "X", 1064: "K", 1076: "bdhnpqu\u00fc\u00f1", 1080: "o\u00f6", 1092: "C", 1112: "R", 1114: "B", 1162: "V", 1185: "A", 1260: "D",
           1276: "H", 1292: "G", 1314: "U", 1322: "N", 1356: "O", 1378: "Q", 1397: "&", 1464: "%w", 1636: "m", 1751: "M", 1822: "W", 1831: "@"}
WIDTH = {c: w for w, letters in _WIDTHS.items() for c in letters}
DEFAULT_BANNED = ["leveraged", "spearheaded", "streamlined", "seamless", "seamlessly", "synergy", "orchestrated",
                  "passionate", "dynamic", "results-driven", "go-getter", "in order to", "it is worth noting",
                  "responsible for", "helped to", "utilized", "cutting-edge", "best-in-class", "proven track record",
                  # words that fill a line and say nothing
                  "ensuring", "in a timely manner", "as needed", "on a daily basis", "a wide range of", "a variety of", "fast-paced", "successfully", "effectively",
                  "efficiently", "high-quality", "detail-oriented", "hardworking", "hard-working", "team player"]
MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
         r" \d{4}")
DATE_RE = re.compile(rf"^(({MONTH}|\d{{4}}) to ({MONTH}|\d{{4}}|Present)|(?:Expected )?(?:{MONTH}|\d{{4}})|In progress|Paused)$", re.I)
PAPER = {"letter": (8.5, 11), "a4": (8.27, 11.69)}       # inches


def inches(text, size=10.5):
    """The printed width of a text."""
    return sum(WIDTH.get(c, 1040) for c in text) / 2048 * size / 72


def broken(text, room, size=10.5):
    """The text as the page breaks it into lines."""
    lines = [""]
    for word in text.split():
        if lines[-1] and inches(f"{lines[-1]} {word}", size) > room:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def line_room(paper="letter", tier="normal"):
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


def estimate(doc, tier, paper="letter"):
    """-> (pages, share of the last page that is used), worked out from the letter widths. Within about 3% of the real page."""
    t = LAYOUTS[tier]
    size, room, row, y = t["body"], PAPER[paper][0] - 2 * t["lr"], t["body"] * 1.2207 * t["line"], t["name"] * 1.2207
    y += (1 + 12 * 1.2207 * t["line"] if doc["headline"] else 0) + (2 + 10 * 1.2207 * t["line"] if doc["contact"] else 0)
    for s in doc["sections"]:
        y += t["section"] + (size + 1) * 1.2207 + 5
        jobs, last, items = any(k == "role" for k, _, _ in s["items"]), "", list(s["items"])
        column = skill_column([a for k, a, _ in items if k == "labelled"], size) if not jobs else 0
        while items:
            kind, a, b = items.pop(0)
            if kind == "role":
                _, firm, place = items.pop(0) if items and items[0][0] == "org" else ("", "", "")
                where = ", ".join(x for x in (firm, place) if x)
                y += (t["role"] if last and last != "role" else 0) + row * (2 if on_two_lines(t, a, where, b, room, items) else 1) + t["after"]
            elif kind == "labelled" and not jobs:
                y += row * len(broken(b, room - (column or INDENT), size)) + t["after"]
            else:
                y += row * len(broken(f"{a} {b}".strip(), room - (INDENT if kind in ("bullet", "labelled") else 0), size)) + t["after"]
            last = kind
    space, high = (PAPER[paper][1] - 2 * t["tb"]) * 72, PAPER[paper][1] * 72
    pages = max(1, -(-int(y - t["after"]) // int(space)))
    return pages, (y - t["after"] - (pages - 1) * space + t["tb"] * 72) / high


def least_fill(allowed):
    return FULL if allowed == 1 else SECOND


def die(msg):
    print(msg)
    sys.exit(1)


def unlinked(s):
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", s).replace("__", "").strip()


def clean(s):
    return unlinked(s).replace("**", "").strip()


def parse(md):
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


def build_docx(doc, path, tier="normal", created=None, paper="letter"):
    try:
        import docx
        from docx.enum.text import WD_TAB_ALIGNMENT
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Inches, Pt, RGBColor
    except ImportError:
        die(f"python-docx is not installed. Ask the user, then run: {paths.pip_line('python-docx')}")
    t, navy, gray = LAYOUTS[tier], RGBColor(*ACCENT), RGBColor(0x40, 0x40, 0x40)
    d = docx.Document()
    s = d.sections[0]
    s.page_width, s.page_height = (Inches(x) for x in PAPER[paper])
    s.left_margin = s.right_margin = Inches(t["lr"])
    s.top_margin = s.bottom_margin = Inches(t["tb"])
    room = PAPER[paper][0] - 2 * t["lr"]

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
        st.font.name, st.font.size, st.font.bold, st.font.italic, st.font.color.rgb = FONT, Pt(size), True, False, navy
        st.paragraph_format.space_before = st.paragraph_format.space_after = Pt(0)
        st.paragraph_format.line_spacing = 1.0

    def para(before=0, after=0, style=None):
        p = d.add_paragraph(style=style)
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(before), Pt(after)
        return p

    def run(p, text, bold=False, size=None, color=None, spaced=0):
        r = p.add_run(text)
        r.bold = bold
        if size:
            r.font.size = Pt(size)
        if color is not None:
            r.font.color.rgb = color
        if spaced:
            gap = OxmlElement("w:spacing")
            gap.set(qn("w:val"), str(spaced))
            r._r.get_or_add_rPr().append(gap)

    def job(title, dates, employer="", place="", before=0, rest=()):
        """Title left and dates right. Below it the employer left and the place right, or everything on one line for a certificate."""
        where = ", ".join(x for x in (employer, place) if x)
        two = on_two_lines(t, title, where, dates, room, rest)

        def line(before, after):
            p = para(before=before, after=after)
            p.paragraph_format.tab_stops.add_tab_stop(Inches(room), WD_TAB_ALIGNMENT.RIGHT)
            p.paragraph_format.keep_with_next = True
            return p
        p = line(before, 0 if two else t["after"])
        run(p, title, bold=True)
        if where and not two:
            run(p, f", {where}")
        if dates:
            run(p, f"\t{dates}", bold=with_lines(rest), color=gray)
        if two:
            p = line(0, t["after"] + 0.5)
            run(p, employer or place, color=navy)
            if employer and place:
                run(p, f"\t{place}", color=gray)

    run(para(style="Title"), doc["name"], bold=True, size=t["name"], color=navy)
    if doc["headline"]:
        run(para(before=1), doc["headline"], bold=True, size=12, color=gray)
    if doc["contact"]:
        run(para(before=2), doc["contact"], size=10, color=gray)
    for sec in doc["sections"]:
        h = para(before=t["section"], after=4, style="Heading 1")
        h.paragraph_format.keep_with_next = True
        run(h, sec["title"].upper(), bold=True, color=navy, spaced=16)
        bdr, b = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
        for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "1F3A5F")):
            b.set(qn(k), v)
        bdr.append(b)
        h._p.get_or_add_pPr().append(bdr)
        items, last, has_jobs = list(sec["items"]), "", any(k == "role" for k, _, _ in sec["items"])
        column = skill_column([a for k, a, _ in items if k == "labelled"], t["body"]) if not has_jobs else 0
        while items:
            kind, a, b = items.pop(0)
            if kind == "role":
                _, employer, place = items.pop(0) if items and items[0][0] == "org" else ("", "", "")
                job(a, b, employer, place, before=t["role"] if last and last != "role" else 0, rest=items)      # certificates stay close together
            elif kind == "org":
                job(a, b)
            elif kind == "labelled" and not has_jobs:
                p = para(after=t["after"])
                p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Inches(column or INDENT), Inches(-(column or INDENT))
                if column:
                    p.paragraph_format.tab_stops.add_tab_stop(Inches(column))
                run(p, a, bold=True)
                run(p, ("\t" if column else " ") + b)
            elif kind in ("bullet", "labelled"):
                p = d.add_paragraph(style="List Bullet")
                pf = p.paragraph_format
                pf.space_after, pf.left_indent, pf.first_line_indent = Pt(t["after"]), Inches(INDENT), Inches(-0.15)
                pf.tab_stops.add_tab_stop(Inches(INDENT))
                if kind == "labelled":
                    run(p, a + " ", bold=True)
                words = b if kind == "labelled" else a
                for n, part in enumerate(doc["bold"].get(words, [words])):
                    if part:
                        run(p, part, bold=n % 2 == 1)
            else:
                run(para(after=t["after"]), a)
            last = kind

    cp = d.core_properties
    cp.title, cp.author, cp.last_modified_by = f"{doc['name']} Resume", doc["name"], doc["name"]
    cp.comments = cp.keywords = cp.subject = ""
    if created:
        cp.created = cp.modified = created
    d.save(str(path))
    if created:  # zip entry times otherwise carry the build computer's clock
        tmp = path.with_suffix(".tmp")
        with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                item.date_time = created.timetuple()[:6]
                zout.writestr(item, zin.read(item.filename))
        tmp.replace(path)


BLOCKED = " Word is on this computer? Then a sandbox may be blocking it: ask the user, and run the same command outside the sandbox." if sys.platform == "win32" else ""


def make_pdf(docx_path, pdf_path):
    """Returns dict(ok, pages, wraps, how). wraps lists paragraphs that run onto a second line (Word only)."""
    if sys.platform == "win32":
        ps = ("$w=$null;$d=$null;try{[Console]::OutputEncoding=[Text.Encoding]::UTF8}catch{};try{$w=New-Object -ComObject Word.Application;$w.Visible=$false;$w.DisplayAlerts=0;"
              "$d=$w.Documents.Open($env:JHA_DOCX,$false,$true,$false);$d.Repaginate();"
              "foreach($p in $d.Paragraphs){$t=$p.Range.Text.Trim();if(!$t){continue};"
              "$a=$p.Range.Characters.First;$b=$p.Range.Characters.Last;"
              "if(($a.Information(10) -ne $b.Information(10)) -or ($a.Information(3) -ne $b.Information(3))){"
              "Write-Output ('WRAP='+$t.Substring(0,[Math]::Min(70,$t.Length)))}};"
              "$d.ExportAsFixedFormat($env:JHA_PDF,17);Write-Output ('PAGES='+$d.ComputeStatistics(2))}"
              "catch{Write-Output ('ERR='+$_.Exception.Message)}"
              "finally{if($d){$d.Close(0)|Out-Null};if($w){$w.Quit()|Out-Null}}")
        try:        # the paths travel outside the script: PowerShell also ends a text at a curly quote, and then runs the rest of the folder's name
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], env={**os.environ, "JHA_DOCX": str(docx_path), "JHA_PDF": str(pdf_path)},
                                 capture_output=True, encoding="utf-8", errors="replace", timeout=240).stdout
            m = re.search(r"PAGES=(\d+)", out)
            if m and pdf_path.exists():
                return dict(ok=True, pages=int(m.group(1)), how="Microsoft Word",
                            wraps=[w.strip() for w in re.findall(r"WRAP=(.*)", out)])
        except Exception:
            pass
    soffice = paths.libre_office()
    if soffice:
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
    return dict(ok=False, pages=None, how=None, wraps=None)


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


def render_pages(pdf_path, out_dir, dpi=110, name="page"):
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


def has_pillow():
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
    used = [int(m.group(1)) for m in (re.match(r"(\d+)_", p.name) for p in hist.iterdir() if p.is_dir()) if m]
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
    fresh = [Path(shutil.copy(f, live / f"{f.name}.new")) for f in built]        # complete copies first: a full disk must not cost the approved resume
    moved = archive_live(live, base) if archive else None
    for f in fresh:
        os.replace(f, f.with_suffix(""))
    return moved


PERCENT = re.compile(r"\s?(?:%|per\s?cent\b)", re.I)
MONEY = re.compile(r"[$\u00a3\u20ac\u00a5\u20b9]|\b(?:USD|CAD|AUD|NZD|GBP|EUR|CHF|SEK|NOK|DKK|PLN|CZK|HUF|RON|INR|SGD|HKD|ZAR|JPY|kr|Rs)\b|\b(?:dollar|pound|euro|franc|rupee)", re.I)
FIGURE = re.compile(r"(?<![\w./])\d[\d,]*(?:\.\d+)?(?![\d/]|[A-Za-z]{2})")        # not the 3 in "S3", not "24/7"
# A number that belongs to a name: "I-9", "W-2s", "H-1B", "COVID-19", "ISO 9001:2015", "Microsoft 365", "Class 1 licence", "Tier 2". Not the first word: "Managed 14".
NAMED = re.compile(r"(?<![\w-])(?:[A-Z]{1,6}-\d+[sAB]?(?![\w%]|,\d)|ISO(?:/IEC)?[ -]\d+)(?::\d{4})?|(?<=\s)[A-Z][\w+.-]*\s+\d[\d.]*(?![\d%]|,\d|\s*(?:percent|hours?|people|staff|employees|sites|days|weeks|months|years))")
# Forms and plans that are called by a number, and a year that says when: "401(k) plans", "1099 forms", "the 2025 audit".
KNOWN = re.compile(r"\b40[13]\s?\(?[kb]\b\)?|\b501\s?\(c\)(?:\s?\(\d+\))?|\b(?:1040|1099)s?\b(?=\s+(?:form|return|filing|contractor|statement)s?\b)|\bform\s+\d+\b|"
                   r"\b(?:19|20)\d\d\s+to\s+(?:(?:19|20)\d\d|present)\b|"
                   rf"(?:\b(?:in|since|during|throughout|before|until|after|by|the|early|late|spring|summer|fall|autumn|winter|season|(?:all|half|start|end|rest|spring|summer|fall|autumn|winter)\s+of)\s+|\(|,\s*|\b{MONTH[:-6]}\s+)(?:19|20)\d\d\b(?!\s+(?:people|staff|employees|customers|patients|hours|orders|units))", re.I)
ESTIMATE_WORDS = re.compile(r"\b(?:estimated?|about|around|roughly|approximately|nearly|almost|up to|identified|potential|possible)\b|~", re.I)
# Money that was found and never got back: the line says so.
FOUND_WORDS = re.compile(r"\b(?:identif\w+|potential\w*|possible|found|flagged|spotted|uncovered|detected|discovered|could|proposed|recommended)\b", re.I)
SAID_YES = re.compile(r"[*_(\s]*(?:(?:yes|ok|okay|confirmed|approved|correct|right)\b|[\u2713\u2714\u2705])", re.I)
SAID_NO = re.compile(r"\?|[\u2715-\u2718\u274c]|n['\u2019]t\b|\b(?:no|not|never|nobody|none|but|except|unless|open|pending|wrong|incorrect|false|disputed|declined|withdrawn|rejected|"
                     r"unconfirmed|unsure|maybe|waiting|change|to (?:confirm|check|ask|verify))\b", re.I)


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
        rows.append(({n.replace(",", "") for n in FIGURE.findall(figure)}, row))
    return rows


def said_yes(cell):
    """The "Confirmed by user" column: a yes or the date of one, and nothing that takes it back."""
    day = re.match(r"[*_(\s]*(\d{4}-\d\d-\d\d)", cell)
    with contextlib.suppress(ValueError):
        if day and dt.date.fromisoformat(day[1]) or SAID_YES.match(cell):
            return not SAID_NO.search(cell)
    return False


def check_numbers(lines, numbers_md):
    """Every number in a bullet must be a locked, confirmed figure, used the way it was locked. -> list of problems."""
    rows, out = locked_figures(numbers_md), []
    for text in lines:
        plain = NAMED.sub(" ", KNOWN.sub(" ", text))
        for m in FIGURE.finditer(plain):
            n, where = m.group().replace(",", ""), f"in '{text[:40]}...'"
            mine = [row for figures, row in rows if n in figures]
            if not mine:
                out.append(f"{n} {where} is not a locked figure")
                continue
            # 30% needs a locked 30%, and $30 a locked $30: "30 tickets" doesn't back them
            unit = "%" if PERCENT.match(plain, m.end()) else "$" if re.search(r"[$\u00a3\u20ac]$", plain[:m.start()]) else ""
            mine = [r for r in mine if not unit or (PERCENT if unit == "%" else MONEY).search(r.get("figure", next(iter(r.values()))))]
            if not mine:
                out.append(f"{n} {where} is {'a percentage' if unit == '%' else 'money'} there, but not in NUMBERS.md. The Figure column writes the unit: 30%, $30 or 30")
                continue
            whole = lambda row: " ".join(row.values()).lower()

            def confirmed(row):
                said = next((v for k, v in row.items() if "confirm" in k), "")
                return said_yes(said)
            usable = [r for r in mine if "interview only" not in whole(r) and confirmed(r)]
            if not usable:
                out.append(f"{n} {where} is " + ("for interviews only" if "interview only" in whole(mine[0])
                                                 else "not confirmed by the user yet. Their yes goes into 'Confirmed by user', as a date"))
            elif all(re.match(r"identified", r.get("status", ""), re.I) for r in usable):
                if not FOUND_WORDS.search(text):
                    out.append(f"{n} {where} was found, not reached, so the line says identified or potential")
            elif all(re.match(r"estimated|identified", r.get("status", ""), re.I) for r in usable) and not ESTIMATE_WORDS.search(text):
                out.append(f"{n} {where} is an estimate, so the line has to say so")
    return out


def number_meanings(lines, numbers_md):
    """Confirmed numbers in a line that shares no word with what they were confirmed for, like "14 depots" turned into "14 employees".
    A script can't judge meaning, so these are for the eye. -> list of notes."""
    rows, out = locked_figures(numbers_md), []
    stems = lambda s: {w[:5] for w in re.findall(r"[a-z]{4,}", s.lower())}
    for text in lines:
        for m in FIGURE.finditer(text):
            n, percent = m.group().replace(",", ""), text[m.end():m.end() + 1] == "%"
            mine = [f"{row.get('figure', '')} {row.get('meaning', '')}" for figures, row in rows if n in figures]
            mine = [r for r in mine if (f"{n}%" in r.replace(",", "")) == percent] if percent else mine
            if any(n in figures for figures, _ in rows) and not any(stems(text) & stems(r) for r in mine):
                was = next(row.get("meaning") or row.get("figure", "") for figures, row in rows if n in figures)
                out.append(f"{m.group()}{'%' * percent} in '{text[:40]}...' was confirmed for: {was[:60]}")
    return out


def missing_text(doc, flat):
    """Parts of the resume that a machine can't read back from the PDF: contact details, dates and whole lines."""
    squash = lambda s: re.sub(r"[\W_]+", "", s).lower()
    page = squash(flat)
    parts = [*re.split(r"\s*[|\u2022]\s*", doc["contact"]), doc["headline"], *(x for s in doc["sections"] for _, a, b in s["items"] for x in (a, b))]
    return [x for x in parts if squash(x) and squash(x) not in page]


def has_word(word, text):
    """The whole word or phrase, in lower case: "ai" is not in "trained"."""
    return bool(re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text))


UNPACKED = 10 * 1024 * 1024      # of one part of a Word file. A resume needs far less, and a few kB can unpack to gigabytes


class TooBig(ValueError):
    pass


def word_leftovers(path):
    """What goes out with a Word file besides what its page shows. -> (findings, names in its properties). The file is only read."""
    local = lambda e: e.tag.rsplit("}", 1)[-1]
    att = lambda e, name: next((v for k, v in e.attrib.items() if k.endswith("}" + name)), None)
    words = lambda e: " ".join("".join(x.text or "" for x in e.iter() if local(x) in ("t", "delText")).split())
    shown = lambda texts: "".join(f", '{t[:60]}'" for t in [t for t in texts if t][:3])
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
        if not any(re.match(r"word/document\d*\.xml$", n) for n in names):
            raise ValueError("not a Word file")
        page = [e for n in names if re.match(r"word/(document\d*|header\d*|footer\d*|footnotes|endnotes)\.xml$", n) for e in read(n)]
        comments = [words(e) for e in read("word/comments.xml") if local(e) == "comment"]
        props = [f"{label} '{e.text.strip()}'" for name in ("docProps/core.xml", "docProps/app.xml") for e in read(name)
                 for tag, label in (("creator", "author"), ("lastModifiedBy", "last saved by"), ("title", "title"), ("subject", "subject"), ("description", "note"),
                                    ("keywords", "keywords"), ("Company", "company"), ("Manager", "manager"))
                 if local(e) == tag and (e.text or "").strip()]
        more = sum(local(e) == "property" for e in read("docProps/custom.xml"))
        looks = [e for n in names if re.match(r"word/styles\d*\.xml$", n) for e in read(n)]
        styles = {att(s, "styleId"): s for s in looks if local(s) == "style"}
    if more:
        props.append(f"{more} more that a program added, often an employer's computer")
    changes = [e for e in page if local(e) in ("ins", "del", "moveFrom", "moveTo", "cellIns", "cellDel") or local(e).endswith("PrChange")]
    off = lambda e: any(v in ("0", "false", "off") for k, v in e.attrib.items() if k.endswith("}val"))
    named = lambda e, props, tag: [att(x, "val") for p in e if local(p) == props for x in p if local(x) == tag]
    says = lambda e: [not off(x) for p in e if local(p) == "rPr" for x in p if local(x) in ("vanish", "specVanish")]

    def by_style(name, seen=()):
        """True when this style, or one it is based on, hides its text."""
        style = styles.get(name)
        if style is None or name in seen:
            return False
        based = next((att(x, "val") for x in style if local(x) == "basedOn"), None)
        return any(says(style)) if says(style) else by_style(based, (*seen, name))

    usual = [name for name, s in styles.items() if att(s, "type") == "paragraph" and att(s, "default") in ("1", "true", "on")]
    around = {}             # run -> the styles it gets from its paragraph and its table
    for box in page:
        if local(box) in ("p", "tbl"):
            mine = named(box, "pPr", "pStyle") + named(box, "tblPr", "tblStyle") or (usual if local(box) == "p" else [])
            for r in box.iter():
                around.setdefault(r, []).extend(mine)
    all_hidden = any(any(says(e)) for e in looks if local(e) == "rPrDefault")
    unseen = lambda r: any(says(r)) if says(r) else all_hidden or any(map(by_style, named(r, "rPr", "rStyle") + around.get(r, [])))
    hidden = [words(r) for r in page if local(r) == "r" and unseen(r)]
    hidden = [t for t in hidden if t]
    inside = sum(n.startswith("word/embeddings/") for n in names)
    many = lambda n, what: f"{n} {what}{'' if n == 1 else 's'}"
    found = []
    if comments:
        found.append(many(len(comments), "comment") + shown(comments))
    if changes:
        gone = [words(e) for e in changes if local(e) in ("del", "moveFrom")]
        found.append(many(len(changes), "tracked change") + ". Anyone can see them" + (", and read what was taken out" + shown(gone) if any(gone) else ""))
    if hidden:
        found.append("hidden text" + shown(hidden))
    if inside:
        found.append(many(inside, "file") + " packed inside, which can be opened: an attached document, or the table behind a chart")
    return found, props


def check_docx(path):
    try:
        found, props = word_leftovers(path)
    except TooBig:
        die(f"{path.name} was not looked into: what is inside unpacks to more than {UNPACKED >> 20} MB, far more than a resume holds. "
            "Don't send it. Build a new one from resume.md.")
    except Exception:
        die(f"{path.name} could not be looked into. This reads Word files (.docx) without a password. Another kind? Save a copy as .docx and check that one.")
    if found:
        print(f"{path.name}: an employer gets this too, although the page may not show it:\n" + "\n".join(f"  - {x}" for x in found))
    else:
        print(f"{path.name}: No comments, tracked changes, hidden text or files inside.")
    if props:
        print(f"Its properties, which anyone can read: {', '.join(props)}. All of it about the user, and fine to show?")
    if found:
        die("\nDon't send this file. Build a new one from resume.md (it carries none of this), or the user cleans a COPY in Word: accept all changes, delete all "
            "comments, and on Windows File, Info, Check for Issues, Inspect Document. Then check the copy. This file was not changed.")


def read_profile(folder):
    """Width band, bullets per role, banned words and locked numbers from the user's files."""
    prof = {"band": None, "per_role": None, "banned": list(DEFAULT_BANNED), "numbers": None, "paper": None}
    if not folder:
        return prof
    read = lambda name: (folder / name).read_text(encoding="utf-8", errors="replace") if (folder / name).exists() else ""
    rules, voice = read("RESUME-RULES.md"), read("VOICE.md")
    m = re.search(r"line width band.*?(\d{2,3})\s*(?:-|to)\s*(\d{2,3})", rules, re.I)
    prof["band"] = (int(m.group(1)), int(m.group(2))) if m else None
    m = re.search(r"^\W*paper\b[^:\n]*:\s*(a4|letter)\b", rules, re.I | re.M)
    prof["paper"] = m.group(1).lower() if m else None
    m = re.search(r"bullets per role.*?current\s+(\d+).*?previous\s+(\d+)", rules, re.I)
    prof["per_role"] = (int(m.group(1)), int(m.group(2))) if m else None
    section = lambda title: voice.split(title, 1)[1].split("\n## ", 1)[0] if title in voice else ""
    banned_block = "\n".join(l for l in section("## Banned").splitlines() if not l.lower().startswith("punctuation"))
    added = section("## Added by the user")
    words = re.findall(r'"([^"]+)"', banned_block + added)
    bare = re.findall(r"^\s*[-*]\s+([^\"\n(]+?)\s*$", added, re.M)      # "- rockstar, ninja" without quotes counts too
    own = [w.strip() for line in bare for w in (line.split(",") if all(len(w.split()) < 4 for w in line.split(",")) else [line])]
    own += re.findall(r'"([^"]+)"', added)
    words += own
    words += [w for w in re.split(r",\s*|\n", re.sub(r'"[^"]*"', "", banned_block)) if re.fullmatch(r"[a-z][a-z -]+", w.strip())]
    for w in (x.strip(" ,.;:").lower() for x in words):
        if (len(w) > 3 or (len(w) > 1 and w in map(str.lower, own))) and w not in prof["banned"]:
            prof["banned"].append(w)
    allowed = section("## Allowed").partition("\n")[2].lower()
    prof["banned"] = [w for w in prof["banned"] if not has_word(w, allowed)]
    prof["numbers"] = read("NUMBERS.md") or None
    return prof


WORK = ("experience", "employment", "work history", "volunteering", "volunteer experience", "projects")
LAZY = re.compile(r"(?:serv(?:e|ed)(?! (?:[a-z]+ ){0,2}\W?\d)|help(?:ed)?|assist(?:ed)?|work(?:ed)?(?! out)|handled?|did|do|made? sure|making sure|responsible|participat\w+|in charge|involved|tasked|various|other)\b", re.I)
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


def short_lines(doc, tier="normal", paper="letter"):
    """Bullets that leave more than a quarter of their line empty. Two that say it all in fewer words are fine: a stretched line is worse."""
    size, room = LAYOUTS[tier]["body"], line_room(paper, tier)
    short = [(inches(x, size) / room, x) for job in jobs_in(doc) for x in job if inches(x, size) < LINE * room]
    return [f"{cut(x)} fills {int(wide * 100)}%" for wide, x in short] if len(short) > 2 else []


def held_back(doc, tier="normal", paper="letter"):
    """Bullets that stop well before the right edge leave a white strip down the page. -> (how far they run on average, the shortest ones)"""
    size, room = LAYOUTS[tier]["body"], line_room(paper, tier)
    runs = sorted((min(1, inches(x, size) / room), x) for job in jobs_in(doc) for x in job)
    return (sum(w for w, _ in runs) / len(runs) if runs else 1), [f"{cut(x)} stops at {int(w * 100)}%" for w, x in runs[:6] if w < GOOD_EDGE]


def long_lines(doc, tier="normal", paper="letter"):
    size, room = LAYOUTS[tier]["body"], line_room(paper, tier)
    return [f"{cut(x)} is {inches(x, size) / room - 1:.0%} too long" for job in jobs_in(doc) for x in job if inches(x, size) > room]


def lonely_words(doc, tier="normal", paper="letter"):
    """A paragraph or a skills line whose last printed line holds only a word or two."""
    size, room, out = LAYOUTS[tier]["body"], line_room(paper, tier) + INDENT, []
    for s in doc["sections"]:
        jobs = any(k == "role" for k, _, _ in s["items"])
        column = skill_column([a for k, a, _ in s["items"] if k == "labelled"], size) if not jobs else 0
        for kind, a, b in s["items"]:
            text, wide = (a, room) if kind == "text" else (b, room - (column or INDENT)) if kind == "labelled" and not jobs else ("", room)
            rows = broken(text, wide, size)
            if len(rows) > 1 and (inches(rows[-1], size) < 0.15 * wide or len(rows[-1].split()) < 3):
                out.append(f"'{rows[-1]}' stands alone under {cut(text, 30)}")
    return out


def worth(doc, pages, fill, tier, paper="letter", allowed=1, short_ok=True):
    """Which layout suits this text best: the right page count, then one that passes, then full but not packed. A line that is a little too long doesn't make
    the whole page small: it gets shortened."""
    faults = len(long_lines(doc, tier, paper)) + len(lonely_words(doc, tier, paper)) + (0 if short_ok else len(short_lines(doc, tier, paper)) + (held_back(doc, tier, paper)[0] < EDGE))
    return pages == allowed, not faults and least_fill(allowed) <= fill <= TOO_FULL, (fill if fill <= 0.93 else 1.86 - fill) - 0.03 * faults


def weak_spots(doc):
    """What a script can't fail without pushing somebody to make up a number, but a reader notices. -> [(name, note)]"""
    jobs, out = jobs_in(doc), []
    newest, lazy = next((job for job in [*jobs_in(doc, WORK[:3]), *jobs] if job), []), [cut(x) for job in jobs for x in job if LAZY.match(x)]
    if lazy:
        out.append(("Weak verbs", "; ".join(lazy[:6]) + ". Say what they did"))
    if jobs and len(newest) < 6:
        out.append(("Newest job", f"{len(newest)} line{'' if len(newest) == 1 else 's'}. Seven to nine is right after a year in a job"))
    absolute = [cut(x) for job in jobs for x in job if ABSOLUTE.search(x)]
    if absolute:
        out.append(("Too perfect", "; ".join(absolute[:4]) + ". Never, always, nothing: nobody believes it. A count, or leave it out"))
    undated = [f"{a}, {b}".strip(", ") for s in doc["sections"] if s["title"].lower().endswith(WORK[:3]) for k, a, b in s["items"] if k == "role" and not re.search(r"\d", b)]
    if undated:
        out.append(("No dates", "; ".join(undated) + ". Ask for the years, or leave the job out"))
    named = [(s["items"][n][1], s["items"][n + 1:n + 3]) for s in doc["sections"] if s["title"].lower().endswith(WORK[:3]) for n, i in enumerate(s["items"]) if i[0] == "role"][:2]
    no_scope = [title for title, below in named if not any(k == "text" for k, _, _ in below)]
    if no_scope:
        out.append(("Scope line", "; ".join(no_scope) + ". One line under the employer, before the bullets: how big the place is, their part in it, who they report to"))
    skills = next((s for s in doc["sections"] if s["title"].lower().endswith("skills")), None)
    if skills and len(skills["items"]) < 4:
        out.append(("Skills", f"{len(skills['items'])} rows. Four or five, grouped, are read first by people and by software"))
    lines = [x for job in jobs for x in job]
    results = {f"{a} {b}".strip(): ([a] if k == "labelled" and ":" not in (a[-1:], b[:1]) else []) + doc["bold"].get(b if k == "labelled" else a, [])[1::2]       # "Orders:" is a label
               for s in doc["sections"] for k, a, b in s["items"] if k in ("bullet", "labelled")}
    bold = [x for x in lines if results[x]]
    if len(lines) > 5 and len(bold) * 4 < len(lines):
        out.append(("Nothing stands out", f"{len(bold)} of {len(lines)} lines have their result in bold. About half should, a few words each: fell from **11% to 4%**"))
    elif len(bold) * 4 > len(lines) * 3 or any(len(part) > 45 for x in bold for part in results[x]):
        out.append(("Too much bold", "about half of the lines, and only the few words that say what came of it. Otherwise nothing stands out again"))
    bare = [x for x in newest if not re.search(r"\d", x)]
    if newest and len(bare) * 2 > len(newest):
        out.append(("Proof", f"{len(newest) - len(bare)} of the {len(newest)} lines of the newest job say how many or how much. Ask for more: at least half should"))
    return out


def gate(doc, prof, res, text, fill, allowed, paper="letter", tier="normal", short_ok=False, src=None):
    rows = []
    add = lambda name, ok, note: rows.append((name, "PASS" if ok else "FAIL", note))
    has_roles = lambda s: any(k == "role" for k, _, _ in s["items"])
    counts_as_bullet = lambda s, k: k == "bullet" or (k == "labelled" and has_roles(s))      # "- **Scheduling:** moved 14 staff" under a job
    bullets = [f"{a} {b}".strip() for s in doc["sections"] for k, a, b in s["items"] if counts_as_bullet(s, k)]
    lines = bullets + [f"{a} {b}" for s in doc["sections"] for k, a, b in s["items"] if k == "labelled" and not has_roles(s)]

    least, agreed = least_fill(allowed), f"{allowed} {'is' if allowed == 1 else 'are'} agreed"
    if res["pages"] is None:          # LibreOffice made the PDF, and no add-on is there to open it
        worked_out = estimate(doc, tier, paper)[0]
        status = "FAIL" if worked_out > allowed else "LOOK"
        rows.append(("Page count", status, f"not counted. Open the PDF: {agreed}. By the letter widths it is {worked_out}"))
    else:
        add("Page count", res["pages"] == allowed, f"{res['pages']}, and {agreed}")
    if fill is None:
        rows.append(("Page fill", "LOOK", f"no pillow. By the letter widths about {estimate(doc, tier, paper)[1]:.0%}. At least {least:.0%} is needed"))
    else:
        t = LAYOUTS[tier]
        more = lambda goal: int(-(-(goal - fill) * PAPER[paper][1] * 72 // (t["body"] * 1.2207 * t["line"] + t["after"])))
        thin = fill < least and res["pages"] == allowed
        rows.append(("Page fill", "SHORT" if thin and short_ok else "FAIL" if thin or fill > TOO_FULL + 0.01 else "PASS", f"{int(fill * 100)}% of the last page, {least:.0%} to {TOO_FULL:.0%} is right" + (
            f". Room for {max(1, more(least + 0.01))} to {max(1, more(0.95))} more full lines of true facts" if thin else "")))
    short, alone = short_lines(doc, tier, paper), lonely_words(doc, tier, paper)
    rows.append(("Short bullets", "PASS" if not short else "SHORT" if short_ok else "FAIL", ("; ".join(short[:8]) + (f"; and {len(short) - 8} more" if len(short) > 8 else "") + f". Each needs {LINE:.0%}")
                 if short else f"every bullet fills at least {LINE:.0%} of its line, or no more than two are shorter"))
    run, early = held_back(doc, tier, paper)
    rows.append(("Right edge", "PASS" if run >= GOOD_EDGE else "SHORT" if short_ok else "FAIL" if run < EDGE else "WEAK", f"the bullets run to {int(run * 100)}% of the width on average" + (
        "" if run >= GOOD_EDGE else f". {GOOD_EDGE:.0%} looks full, and under {EDGE:.0%} a white strip runs down the page. " + "; ".join(early) + ". Add the fact that is missing: with what, for whom, since when, what came of it")))
    add("Lonely words", not alone, "; ".join(alone) or "none")
    same = copied(bullets + [a for s in doc["sections"] for k, a, _ in s["items"] if k == "text"], src) if src else []
    if same:
        add("Copied", False, "; ".join(same) + ". That is a sentence from an example. Say it in the user's own way, with their facts")
    rows += [(name, "WEAK", note) for name, note in weak_spots(doc)]
    if res["wraps"] is None:
        long = long_lines(doc, tier, paper)
        add("Wrapped bullets", not long, "; ".join(long) or "none, by the width of the letters. Check it in the image")
    else:
        wraps = [w.replace("\t", " ") for w in res["wraps"]]          # Word has a tab after "Software:", resume.md a space
        bad = [w for w in wraps if any(b.startswith(w[:40]) for b in lines)]
        add("Wrapped bullets", not bad, "; ".join(w[:45] + "..." for w in bad) or "none")
    if prof["band"]:
        lo, hi = prof["band"]
        off = [f"{len(b)}: {b[:40]}..." for b in bullets if not lo <= len(b) <= hi]
        rows.append((f"Width band {lo}-{hi}", "LOOK" if off else "PASS", "; ".join(off) or f"all {len(bullets)} bullets in band"))
    if prof["per_role"]:
        counts = []
        for s in (s for s in doc["sections"] if s["title"].lower().endswith(("experience", "employment", "work history"))):
            for k, _, _ in s["items"]:
                if k == "role":
                    counts.append(0)
                elif counts_as_bullet(s, k) and counts:
                    counts[-1] += 1
        cur, prev = prof["per_role"]
        add("Bullets per role", counts[:1] == [cur] and all(c == prev for c in counts[1:2]),
            f"have {counts}, rules say current {cur}, previous {prev}")
    full = " ".join([doc["headline"]] + [f"{a} {b}" for s in doc["sections"] for _, a, b in s["items"]]).lower()
    hits = sorted(w for w in prof["banned"] if has_word(w, full))
    add("Banned words", not hits, ", ".join(hits) or f"none of {len(prof['banned'])}")
    add("No em or en dashes", "\u2014" not in full and "\u2013" not in full, "checked every line")
    if prof["numbers"]:
        wrong = check_numbers(bullets, prof["numbers"])
        add("Numbers in NUMBERS.md", not wrong, "; ".join(wrong) or "every number in a bullet is a confirmed, locked figure")
        odd = number_meanings(bullets, prof["numbers"])
        if odd:
            rows.append(("What numbers mean", "LOOK", "; ".join(odd)))
        named = [f"'{m.strip()}'" for b in bullets for m in NAMED.findall(b)]
        if named:
            rows.append(("Numbers in names", "LOOK", "read as part of a name, like Windows 11. If one is a count, it belongs in NUMBERS.md: " + ", ".join(named)))
        others = [f"{a} {b}".strip() for s in doc["sections"] for k, a, b in s["items"] if k in ("text", "labelled") and not counts_as_bullet(s, k)
                  and s["title"].lower() in ("summary", "projects", "experience")]
        loose = check_numbers(others, prof["numbers"])
        if loose:
            rows.append(("Other numbers", "LOOK", "not in NUMBERS.md, so check each against PROFILE.md: " + "; ".join(loose)))
    bad_dates = [b for s in doc["sections"] for k, _, b in s["items"] if k == "role" and b and not DATE_RE.match(b)]
    add("One date format", not bad_dates, "; ".join(bad_dates) or "Mon YYYY or YYYY, to Mon YYYY, YYYY or Present")
    if text is None:
        rows.append(("ATS text order", "LOOK", "install pypdf to check"))
    else:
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
        add("ATS text order", not probs, "; ".join(probs) or "every line can be selected, name first, headings in order")
    rows.append(("Visual check", "TODO", "open every page image and work through the visual checklist (docs/03)"))
    return rows


THIN = """The page has too few lines, or lines that stop too early. A full page holds 41 to 45 lines, and they run to the right edge. Only true facts may do that, so now, in this order:
  1. Look for confirmed facts that are not on the page yet: PROFILE.md, STORIES.md, SKILLS.md, NUMBERS.md.
  2. Ask the user ONE tick list: eight things that people in exactly this job also do, "just the letters, and a number or a few words for each". From these
     corners: money and orders, stock, who does what, standing in for somebody, new people, complaints, records, machines, safety and first aid, events and social media, school or clubs.
     Talk about their work, never about percentages, builds or checks.
  3. Write one full line for each new fact, in their words, not in the words of the list. A line is too short? Join it with another fact, or cut it.
     A line that stops early lacks a fact: with what, for whom, how many, since when. Ask for that, never add words.
  4. Build again and open the picture. "That is everything", from the user, ends the questions (docs/03, "When there is nothing more")."""
FINISHED = 'YYYY-MM-DD | finished as it is, nothing more to add after the tick list: "<what they said>" | revisit when: a new job, course or project'


def copied(lines, src):
    """Six words in a row that also stand in an example. The examples show how good looks. Their facts and sentences belong to somebody else."""
    examples = Path(__file__).resolve().parent.parent / "examples"
    if examples in Path(src).resolve().parents:
        return []
    runs = lambda text: {" ".join(w[i:i + 6]) for w in [re.findall(r"[\w']+", text.lower())] for i in range(len(w) - 5)}
    theirs = set().union(*(runs(x) for f in examples.rglob("*.md") if f.name in ("resume.md", "cover-letter.md") for x in f.read_text(encoding="utf-8").splitlines()))
    return [cut(x, 60) for x in lines if runs(x) & theirs]


def user_is_done(folders, today=None):
    """The user's own words in DECISIONS.md, the only thing that ends the questions early: nothing more to tell after the tick list, or they want to stop.
    It has no end date: what the user said stays said until the line is taken out (docs/03)."""
    today, texts = today or dt.date.today(), [(f / "DECISIONS.md").read_text(encoding="utf-8", errors="replace") for f in folders if (f / "DECISIONS.md").exists()]
    for day in re.findall(r"^[-*|\s]*(\d{4}-\d\d-\d\d)\s*\|[^|\n]*finished as it is[^|\n]*(?:tick list|to stop|like this)[^|\n]*[\"\u201c](?!<)[^\"\u201d\n]{2,}[\"\u201d]", "\n".join(texts), re.I | re.M):
        with contextlib.suppress(ValueError):
            if dt.date.fromisoformat(day) <= today:
                return True
    return False


# ---------- the draft ----------

def fingerprint(file):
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
    fresh = {f.suffix: Path(shutil.copy(f, draft / f"{base}{f.suffix}.new")) for f in built}        # complete copies first: a full disk must not cost the last draft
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
        die("The draft needs a PDF of the same name too, or nobody has seen the page. Save one from Word, Google Docs or Pages, or build again.")
    try:
        note = dict(json.loads((draft / f"{base}.check").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):        # never built, or the computer stopped in the middle
        note = {}
    if (note.get("source"), note.get(".docx")) != (fingerprint(src), fingerprint(word)):
        die("The text or the Word file changed after the last build. Every change goes into resume.md: build again and look at the page, then --publish.")
    return word, pdf, note


def file_name(*parts):
    """'José García', 'nestlé-44' -> Jose_Garcia_nestle_44"""
    return re.sub(r"[^A-Za-z0-9]+", "_", unicodedata.normalize("NFKD", " ".join(parts)).encode("ascii", "ignore").decode()).strip("_")


def letter(src, paper=None):
    """The letter's text -> First_Last_Cover_Letter_<Company>.docx and .pdf next to it, in the look of the resume."""
    text = src.read_text(encoding="utf-8").strip()
    folder = src.parent.parent
    if not text.startswith("# "):
        resume = folder / "resume" / "resume.md"
        if not resume.exists():
            die(f"{resume} is missing, so the name is unknown. Write it on top of the letter: a line '# First Last' and a line with the contact details.")
        head = parse(resume.read_text(encoding="utf-8"))
        text = f"# {head['name']}\n{head['contact']}\n\n{text}"
    first, _, rest = text.partition("\n")
    contact, _, body = rest.strip().partition("\n")
    doc, prof = {"name": clean(first[2:]), "contact": clean(contact), "headline": "", "sections": []}, read_profile(folder if (folder / "VOICE.md").exists() else None)
    paper = (paper or prof["paper"] or "letter").lower()
    out = src.parent / (file_name(doc["name"], "Cover Letter", src.stem) + ".docx")
    free([out, out.with_suffix(".pdf")])          # an open PDF can't be written over, and the old letter would stay next to the new one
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
    text, words = "\n".join(parts), len(" ".join(parts).split())
    note = out.with_suffix(".check")
    note.unlink(missing_ok=True)
    res = make_pdf(out, out.with_suffix(".pdf"))
    if res["ok"]:
        note.write_text(json.dumps({"source": fingerprint(src)}), encoding="utf-8")         # compare.py: which text this PDF holds
    pages = res["pages"] or (pdf_text(out.with_suffix(".pdf"))[1] if res["ok"] else None)
    imgs = render_pages(out.with_suffix(".pdf"), src.parent / "preview", 110, "letter") if res["ok"] else []
    bad = sorted(w for w in prof["banned"] if has_word(w, text.lower())) + [x for x in ("\u2014", "\u2013") if x in text] + re.findall(r"\[[^\]\n]*\]", text)
    print(f"Word file: {out}\n" + (f"PDF: {out.with_suffix('.pdf')}" if res["ok"] else
          f"No Word or LibreOffice answered, so no PDF.{BLOCKED} Otherwise the user opens the Word file and saves it as a PDF."))
    print(f"Pages: {pages or '?'} (one is right). Words: {words} (more than 350 is too long). To take out: {', '.join(bad) or 'nothing'}.")
    said = [x for p in parts for x in re.split(r"(?<=[.!?])\s+", p)]
    same = copied(said, src)
    if same:
        print("COPIED from an example letter, so say it in the user's own way: " + "; ".join(same))
    loose = check_numbers(said, prof["numbers"]) if prof["numbers"] else []
    if loose:
        print("Check these numbers with the user's files, and ask when they are not there: " + "; ".join(loose))
    if bad or same or words > 350 or (pages or 1) > 1:
        die("\nNOT DONE. Fix this in the letter's text and build it again. Too long? Cut the weakest sentence.")
    print("Now OPEN AND LOOK AT the page: " + (str(imgs[0]) if imgs else "no picture could be made, so open the PDF." if res["ok"] else "as soon as there is a PDF.")
          + f"\nThen compare it with an example: <python> tools/compare.py --with office (or new-field) --letter {src}\nThen show it to the user.")


def build_parser():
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
    if not args.source:
        die("Which resume? Give the resume's text file, like <data>/resume/resume.md")
    src = Path(args.source).resolve()
    if not src.exists():
        die(f"Not found: {src}")
    doc, allowed = parse(src.read_text(encoding="utf-8")), args.pages
    if args.out:
        live = Path(args.out).resolve()
        previews = live / "preview"
        if paths.inside(live, paths.data_dir() / "resume"):
            die("--out is for samples. The user's own resume is built without it, and becomes live with --publish.")
    else:
        live = paths.data_dir() / "resume" / "live"
        previews = live.parent / "preview"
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
    keep_history = not args.out
    paper = (args.paper or prof["paper"] or "letter").lower()

    short_ok = args.allow_short
    if short_ok and not user_is_done(decisions):
        die("--allow-short is only for a page that holds every true fact. Ask the tick list first (docs/03, 'Lines that get a call') and write fuller lines from it. "
            "It brought nothing more, or the user wants to stop? Then add a line to DECISIONS.md with their words (\"..., the user wants to stop: ...\" works too):\n  " + FINISHED)

    if args.publish:
        if not prof_dir:
            die("There is no RESUME-RULES.md next to the resume, so its numbers were not checked. Use --profile <data folder>.")
        word, pdf, note = ready_draft(draft, base, src)
        ready, built = [word, pdf], note.get(".pdf") == fingerprint(pdf)       # else the user saved the PDF by hand
        with tempfile.TemporaryDirectory() as tmp:          # all checks once more, on the real file: NUMBERS.md or VOICE.md may have changed since
            (text, count), imgs = pdf_text(pdf), render_pages(pdf, Path(tmp))
            rows = gate(doc, prof, {"pages": count or len(imgs) or (note.get("count") if built else None), "wraps": note.get("wraps") if built else None}, text,
                        page_fill(imgs[-1]) if imgs else None, note.get("pages", allowed), note.get("paper", paper), note.get("layout", "normal"), note.get("short", False), src)
        failed = [f"  {name}: {what}" for name, status, what in rows if status == "FAIL"]
        if failed:
            die("This draft does not pass the checks. Fix it in resume.md, build again, look at the page, then --publish.\n" + "\n".join(failed))
        warning = None
        if keep_history:
            import compare
            problem, only_gaps = compare.still_open(live.parent, src, base)
            if problem and not (only_gaps and user_is_done(decisions)):        # their line excuses gaps, --skip-critic the critic
                if not args.skip_critic:
                    die(problem + "\nThe user has seen the page and wants it live as it is, without that? The same command with --skip-critic.")
                warning = "the comparison found gaps that are still open" if only_gaps else "this page was not compared with an example"
            free([live / f.name for f in ready])
        moved = publish(ready, live, base, keep_history)
        for f in [*ready, draft / f"{base}.check"]:
            with contextlib.suppress(PermissionError):      # still open on the user's screen
                f.unlink()
        print(f"Live now: {', '.join(f.name for f in ready)}" + (f"\nThe previous version is in {moved}" if moved else ""))
        if warning:
            print(f"WARNING: {warning}. It is live because of --skip-critic, which is for when the user asked for that. Tell them in plain words.")
        return

    record = {"source": fingerprint(src), "text": str(src), "passed": False, "paper": paper, "pages": allowed, "short": short_ok}
    if args.no_pdf:
        with tempfile.TemporaryDirectory() as tmp:
            tdocx = Path(tmp) / f"{base}.docx"
            tier = args.spacing or "normal"
            build_docx(doc, tdocx, tier, created, paper)
            made, = to_draft([tdocx], draft, base, {**record, "layout": tier})
        print(f"Draft: {made}\nNo PDF and no quality gate. Build again without --no-pdf before calling it done.")
        return

    value = lambda pages, fill, tier: worth(doc, pages, fill, tier, paper, allowed, short_ok)
    order = [args.spacing] if args.spacing else sorted(LAYOUTS if short_ok else TIERS, key=lambda t: value(*estimate(doc, t, paper), t), reverse=True)[:3]      # Word is slow, so the likely ones only
    best = None  # (value, tier, result, text, fill)
    with tempfile.TemporaryDirectory() as tmp:
        for tier in order:
            tdocx, tpdf = Path(tmp) / f"{base}.docx", Path(tmp) / f"{base}.pdf"
            build_docx(doc, tdocx, tier, created, paper)
            res = make_pdf(tdocx, tpdf)
            if not res["ok"]:
                pages, fill = estimate(doc, tier, paper)
                rows = [r for r in gate(doc, prof, {"pages": pages, "wraps": None}, None, fill, allowed, paper, tier, short_ok, src) if r[1] in ("FAIL", "WEAK")]
                made, = to_draft([tdocx], draft, base, {**record, "layout": tier})
                print("\n".join(f"  {status:<5} {name}: {note}" for name, status, note in rows))
                if any(r[1] == "FAIL" for r in rows):
                    print(THIN if any(r[0] in ("Page fill", "Short bullets", "Right edge") for r in rows) else "Fix these in resume.md and build again.")
                    sys.exit(1)
                print(f"Draft: {made}\nNo Word or LibreOffice answered, so no PDF, and the page was only worked out.{BLOCKED} Otherwise open the .docx in Word, Google Docs or Pages, save "
                      "it as a PDF with the same name next to it, and go on with steps 4 and 5 in docs/03. --publish checks that PDF.")
                return
            text, n = pdf_text(tpdf)
            res["pages"] = res["pages"] or n
            imgs = render_pages(tpdf, Path(tmp) / tier)
            res["pages"] = res["pages"] or len(imgs) or None
            fill = page_fill(imgs[-1]) if imgs else None
            score = value(res["pages"] or allowed, estimate(doc, tier, paper)[1] if fill is None else fill, tier)
            if best is None or score > best[0]:
                best = (score, tier, res, text, fill)
                done = Path(tmp) / "best"
                done.mkdir(exist_ok=True)
                shutil.copy(tdocx, done / tdocx.name)
                shutil.copy(tpdf, done / tpdf.name)
            if score[1]:
                break
        _, tier, res, text, fill = best
        rows = gate(doc, prof, res, text, fill, allowed, paper, tier, short_ok, src)
        fails = [r for r in rows if r[1] == "FAIL"]
        built, moved = sorted((Path(tmp) / "best").iterdir()), None
        if created:
            scrub_pdf(Path(tmp) / "best" / f"{base}.pdf", doc, created)
        if args.out:
            moved, files = publish(built, live, base, keep_history), [live / f.name for f in built]
        else:
            files = to_draft(built, draft, base, {**record, "layout": tier, "count": res["pages"], "wraps": res["wraps"], "passed": not fails and bool(prof_dir)})
    out_docx, out_pdf = files
    imgs = render_pages(out_pdf, previews)

    print(f"Word file: {out_docx}\nPDF ({res['how']}): {out_pdf}\nLayout: {tier}, {paper.upper() if paper == 'a4' else 'Letter'} paper")
    if moved:
        print(f"Previous version moved to {moved}. Say what changed in history/README.md.")
    if not prof_dir:
        print("No RESUME-RULES.md found: band, bullet counts and numbers were not checked, so it can't be published. Use --profile <data folder>.")
    pad = max(len(r[0]) for r in rows)
    print("\nQUALITY GATE")
    for name, status, note in rows:
        print(f"  {status:<4}  {name:<{pad}}  {note}")
    weak = [r[0] for r in rows if r[1] == "WEAK"]
    if fails:
        print(f"\nNOT DONE: {len(fails)} check{'' if len(fails) == 1 else 's'} failed ({', '.join(r[0] for r in fails)}). --publish is refused until all of them pass.")
        if any(r[0] in ("Page fill", "Short bullets", "Right edge") for r in fails):
            print(THIN)
        else:
            print("Fix it in resume.md and build again. Too long? Cut or join the weakest lines. Never squeeze.")
    elif any(r[1] == "SHORT" for r in rows):
        empty = any(r[0] == "Page fill" and r[1] == "SHORT" for r in rows)
        print(f"\nIt may go out like this, but {'the page is not full' if empty else 'some lines stop early'}. Tell the user so in plain words, and that new facts can go in at any time.")
    elif weak:
        print(f"\nThe checks pass, but a recruiter would stumble over: {', '.join(weak)} (WEAK above). Make these stronger with the user first. Never make up a number.")
    else:
        print("\nThe checks pass. A script can't see whether it is good, so three things are left before the user sees it:")
    if fails:
        print("What it looks like so far, not for the user yet: " + (str(imgs[0]) if imgs else str(out_pdf)))
        sys.exit(1)
    if imgs:
        print("1. OPEN AND LOOK AT every page image (Claude Code: read the PNG. Codex: view the image. Antigravity: read_file):")
        print("\n".join(f"  {p}" for p in imgs))
    else:
        print(f"No page image could be made. Ask the user's OK for '{paths.pip_line('pypdfium2', 'pillow')}' and build "
              "again, or open the PDF on screen, take a screenshot and look at it.")
    print("2. Read each line and ask \"so what?\". A half sentence that adds no fact goes (\"alongside leading the team\"). A short true line is better.\n"
          "3. Compare it with the closest example: <python> tools/compare.py --with first-job, hands-on, office or new-field. Then show the page to the user."
          + ("" if args.out else " This is a draft: the live resume only changes when the user approves it and you run this again with --publish."))
    sys.exit(0)


if __name__ == "__main__":
    main()
