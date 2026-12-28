"""Find old resumes, CVs and cover letters on this computer and COPY them into <data folder>/source/harvest/.

Old documents are the best intake material: real titles, dates and wording the user wrote at the time.
This script never moves, renames or deletes the originals. It only reads and copies.

Usage:
  py tools/harvest.py --roots                 # only PRINT the folders it would search, then exit
  py tools/harvest.py                         # list candidates (default); writes candidates.md + manifest.json
  py tools/harvest.py --copy --pick 3,a1b2c3d4   # copy only these rows or ids from candidates.md
  py tools/harvest.py --copy --all            # copy every candidate in the manifest
  py tools/harvest.py --root "D:\\Old Laptop Backup"   # add a folder to search (repeatable)
  py tools/harvest.py --only "D:\\Old Laptop Backup"   # search ONLY this folder, no default folders (repeatable)
  py tools/harvest.py --evidence              # list PROOF documents instead (certificates, transcripts,
                                              # reviews, offer letters, references, awards, LinkedIn exports),
                                              # by file name only, into <data folder>/source/evidence/
  py tools/harvest.py --evidence --copy --pick 2,5   # copy from the evidence list

--copy does NOT rescan. It reads manifest.json written by the last listing, so the numbers and ids the
user approved always point at the same files. Before copying it checks each original still exists, hasn't
changed, and that its path still leads to the same place.

--evidence opens nothing before the user has picked it: it lists by name, size and date only.
Work storage ("OneDrive - Company") is never searched, however deep it lies, unless the user names that folder with --root or --only.
A link that leads out of the searched folders is not followed, and a file that is only in the cloud is not opened.
A .pages folder with any link inside is left out.

Searched by default: Documents, Downloads, Desktop (real Windows known-folder paths), OneDrive, Dropbox,
Google Drive, iCloud Drive and ~/Library/CloudStorage/* on a Mac. Matching: file name first (resume, cv,
cover letter, ...), then, for .pdf/.docx/.rtf files with unclear names, a look at the first page of text. Files whose name
says pay, tax, bank, contract, offer, medical, certificate, licence, transcript, portfolio and the like are never opened
to find out.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import zipfile
import zlib
from collections import Counter
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # odd characters in file names on Windows
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

KIT_ROOT = paths.kit_root()
DEST = paths.data_dir() / "source" / "harvest"
HOME = Path.home()
EXTS = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".pages"}
CONTENT_EXTS = {".pdf", ".docx", ".rtf"}  # plain-text notes and logs mention "experience" too often
SKIP_DIRS = {"node_modules", ".git", "appdata", "$recycle.bin", ".venv", "venv", "__pycache__",
             ".cache", "site-packages"}  # compared in lower case
LIBRARY_KEEP = {"CloudStorage", "Mobile Documents"}  # the only parts of ~/Library worth searching
NAME_HINT = re.compile(r"resume|résumé|curriculum|(^|[^a-z])cv([^a-z]|$)|cover[ _-]?letter|coverletter|"
                       r"lettre de motivation", re.I)
TEXT_HINT = re.compile(r"\b(experience|employment history|work history)\b.*\b(education|skills)\b|"
                       r"\bdear (hiring|recruit|sir|madam)|\bsincerely\b|\bcover letter\b", re.I | re.S)
# Papers that are never opened to see whether they might be a resume. evidence_kind sets some certificates, licences, transcripts and
# portfolios aside as no proof (EVIDENCE_NOT). They are just as private, so their words are here too.
PRIVATE_NAME = re.compile(r"\bpay\b|pay ?(?:slip|stub|roll)|salar(?:y|ies)|\bwages?\b|\btax|\bbank|statement|passport|\bvisa\b|"
                          r"(?:\bt ?4|\bw ?2|\b1040|\b1099|p ?60|p ?45)(?:(?:19|20)\d\d)?\b|"      # a tax form, also with its year stuck on
                          r"medical|health|insurance|"
                          r"\blast will\b|divorce|custody|court|invoice|receipt|mortgage|lease|contract|agreement|offer|"
                          r"\bnda\b|password|\bsin\b|\bssn\b|"
                          r"certificat|licen[cs]es?\b|transcripts?\b|portfolio|appraisal|brokerage|investments\b|"
                          r"investment(?: account| report| summary| \d|$)|\b(?:401 ?k|rrsp|tfsa)\b", re.I)


def plain_name(stem):
    """'2025_W-2' -> '2025 W 2', 'JohnCV' -> 'John CV', 'RRSP2025' -> 'RRSP 2025'."""
    stem = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", stem)
    stem = re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", stem)    # a number glued to a word hides where it ends
    return re.sub(r"[\W_]+", " ", stem)


MAX_MB = 20
PDFTOTEXT_SECONDS = 20
PROGRESS_SECONDS = 2.0

# ---------- evidence mode (docs/persona/1-evidence-sweep.md) ----------
# Proof documents, matched by file NAME only: no file is opened, so cloud-only files stay in the cloud.
EVIDENCE_DEST = paths.data_dir() / "source" / "evidence"
EVIDENCE_EXTS = EXTS | {".png", ".jpg", ".jpeg", ".heic", ".tif", ".tiff", ".zip", ".pptx"}
_S = r"[ _.-]*"
def _whole_word(words):
    """A regex for one of the words, where a prefix or suffix would mislead."""
    return rf"(?<![a-z])(?:{words})(?![a-z])"



EVIDENCE_KINDS = [(kind, re.compile(rx, re.I)) for kind, rx in [
    ("linkedin", rf"linked{_S}in"),
    ("transcript", rf"transcript|academic{_S}record|grade{_S}report|mark{_S}sheet|course{_S}(list|history)|"
                   rf"statement{_S}of{_S}(results|marks|grades)|degree{_S}audit|"
                   rf"enrol+ment{_S}(verification|confirmation)"),
    ("certificate", rf"certificat|certification|credential|diploma|degree|licensure|{_whole_word('licen[cs]e')}|"
                    rf"score{_S}report|exam{_S}result|{_whole_word('ielts|toefl|celpip|gmat|nclex|whmis|osha|cpr')}|"
                    rf"{_whole_word('certs?')}|course{_S}completion|training{_S}record"),
    ("review", rf"(performance|perf|employee|staff|teaching|teacher|probation(ary)?){_S}"
               rf"(review|appraisal|evaluation|eval|assessment|feedback|plan|summary)|appraisal|"
               rf"self{_S}(assessment|evaluation|review)|(year|mid){_S}(end|year){_S}review|annual{_S}review|"
               rf"end{_S}of{_S}year{_S}review|(peer|manager|360){_S}feedback"),
    ("offer or contract", rf"offer{_S}(letter|of{_S}employment)|letter{_S}of{_S}(offer|employment)|"
                          rf"employment{_S}(letter|agreement|contract|offer|verification|confirmation)|"
                          rf"(promotion|compensation|comp|merit|bonus|appointment){_S}letter|merit{_S}increase|"
                          rf"salary{_S}(increase|review|letter)|(job|position|role){_S}(description|profile)|"
                          rf"{_whole_word('jd|voe')}"),
    ("reference", rf"(reference|recommendation|rec){_S}letter|letter{_S}of{_S}(reference|recommendation|support)|"
                  rf"lettre{_S}de{_S}recommandation|{_whole_word('recommendations?|references|lor')}"),
    ("award", rf"{_whole_word('awards?')}|recognition|employee{_S}of{_S}the|kudos|commendation|dean'?s{_S}list|"
              rf"honou?r{_S}roll|scholarship"),
    ("portfolio", rf"portfolio|case{_S}stud(y|ies)|(work|writing){_S}samples?|thesis|capstone|dissertation"),
    ("bio", rf"bio{_S}data|{_whole_word('bio|biography')}"),
]]
# Names that match a word above but are something else: software licence files, product paperwork, money.
EVIDENCE_NOT = re.compile(
    rf"^(license|licence|copying|unlicense|notice)$|eula|end{_S}user|software{_S}licen|"
    rf"licen[cs]e{_S}(key|agreement|terms)|driver'?s?{_S}licen|"
    rf"certificate{_S}of{_S}(insurance|origin|analysis|authenticity|deposit|incorporation|title|occupancy)|"
    rf"(gift|birth|marriage|death|ssl|tls|root){_S}certificate|"
    rf"portfolio{_S}(statement|summary|holdings|valuation)|invest|brokerage|"
    rf"(meeting|zoom|teams|call|podcast|video|audio|interview|court|tax|irs|cra|chat){_S}transcript|"
    rf"certificate{_S}of{_S}(birth|death|marriage|divorce|citizenship|naturali[sz]ation|vaccination|"
    rf"immuni[sz]ation|residency)|(medical|covid|vaccine|vaccination|immuni[sz]ation){_S}certificat|"
    rf"(fishing|hunting|boating|pet|dog|marriage|gun|firearm|liquor|tv|business|radio){_S}licen[cs]e|"
    rf"(home|house|property|real{_S}estate|car|auto|vehicle|jewel+e?ry|art){_S}appraisal|"
    rf"(401k|ira|rrsp|tfsa|stock|crypto|retirement|pension){_S}portfolio|revenue{_S}recognition|"
    rf"(facial|face|speech|voice|image|character|pattern){_S}recognition|(360|180|90|45){_S}degree|"
    rf"bio{_S}(\d{{3}}(?!\d)|lab|exam|notes|chapter|quiz)|"
    rf"(movie|film|book|restaurant|hotel|travel|gift|music|product){_S}recommendations?", re.I)


def evidence_kind(path):
    """The kind of proof document a file name suggests, or None. Resumes and cover letters are left to the
    default mode, so the two lists don't overlap."""
    p = Path(path)
    stem = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", p.stem)  # NursingLicense -> Nursing License
    if NAME_HINT.search(stem) or EVIDENCE_NOT.search(stem):
        return None
    if re.fullmatch(r"profile(\s*\(\d+\))?", stem, re.I) and p.suffix.lower() == ".pdf":
        return "linkedin"  # LinkedIn's "Save to PDF" file name, also "Profile (1).pdf"
    if p.suffix.lower() == ".zip":  # of archives, only a LinkedIn data export
        return "linkedin" if re.search(rf"linked{_S}in", stem, re.I) else None
    for kind, rx in EVIDENCE_KINDS:
        if rx.search(stem):
            return kind
    return None


# ---------- roots ----------

def _inside_kit(p):
    """True for the kit folder and the user's data folder: neither is searched."""
    return paths.inside(p, KIT_ROOT) or paths.inside(p, paths.data_dir())


def windows_known_folders():
    """Real Documents / Downloads / Desktop paths from the registry (they move when OneDrive backs them up)."""
    found = []
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        names = {"Personal": "Documents", "{374DE290-123F-4565-9164-39C4925E467B}": "Downloads",
                 "Desktop": "Desktop"}
        for value_name in names:
            try:
                raw, _ = winreg.QueryValueEx(key, value_name)
                found.append(Path(os.path.expandvars(raw)))
            except OSError:
                continue
        winreg.CloseKey(key)
    except Exception:
        pass
    return found


def is_work_storage(path):
    """'OneDrive - Company' (on a Mac 'OneDrive-Company'), 'Dropbox (Company)' and Google's shared drives belong to an employer. A job
    search stays out of them unless the user says otherwise."""
    own = r"(?:my|old|personal|family|home|new|from|backup(?: of)?|copy of)\s"          # "Old Dropbox" is the person's own
    work = rf"onedrive\s*-\s*(?!(?:personal|copy|backup|old|home)\b)\S|dropbox\s*\((?!personal\))|(?!{own}).+\sdropbox$|shared drives$"
    return any(re.match(work, part, re.I) for part in Path(path).parts)


def discover_roots(extra=(), only=()):
    """Return a list of (path, label). Only existing folders, de-duplicated, never the kit itself.
    With `only`, search just those folders and none of the default ones."""
    if only:
        cands = [(Path(x).expanduser(), "chosen with --only") for x in only]
    else:
        cands = [(p, "known folder") for p in windows_known_folders()] if sys.platform == "win32" else []
        for name in ("Documents", "Downloads", "Desktop"):
            cands.append((HOME / name, "home folder"))
        for env in ("OneDrive", "OneDriveConsumer"):
            v = os.environ.get(env)
            if v:
                cands.append((Path(v), "OneDrive"))
        for p in sorted(HOME.glob("OneDrive*")):
            cands += [(p, "OneDrive"), (p / "Documents", "OneDrive"), (p / "Desktop", "OneDrive")]
        for p in sorted(HOME.glob("Dropbox*")):
            cands.append((p, "Dropbox"))
        for name in ("Google Drive", "My Drive", "iCloud Drive"):
            cands.append((HOME / name, name))
        cs = HOME / "Library" / "CloudStorage"
        if sys.platform == "darwin" or cs.exists():
            if cs.is_dir():
                try:
                    for p in sorted(cs.iterdir()):
                        if p.is_dir():
                            cands.append((p, "Mac cloud drive"))
                except OSError:
                    pass
            cands.append((HOME / "Library" / "Mobile Documents" / "com~apple~CloudDocs", "iCloud Drive"))
        cands = [(p, label) for p, label in cands if not is_work_storage(p)]
        cands += [(Path(x).expanduser(), "added with --root") for x in extra]

    seen, out = set(), []
    for p, label in cands:
        try:
            if not p.is_dir() or _inside_kit(p):
                continue
            key = os.path.normcase(os.path.realpath(str(p)))
        except OSError:
            continue
        if label not in ("added with --root", "chosen with --only") and is_work_storage(key):
            continue                        # a default folder that is really a link into work storage
        if key in seen:
            continue
        seen.add(key)
        out.append((p, label))
    return out


# ---------- links and cloud files ----------

def _real(path):
    return os.path.join(os.path.normcase(os.path.realpath(str(path))), "")


def _is_link(e):
    """A symlink, or on Windows a junction."""
    if e.is_symlink():
        return True
    return os.name == "nt" and e.stat(follow_symlinks=False).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT


def _leads_out(path, searched):
    """True when a link leads out of the searched folders, or from one of them into work storage."""
    real = _real(path)
    return not any(real.startswith(r) and is_work_storage(real) == is_work_storage(r) for r in searched)


def _holds_a_link(folder):
    """True for a .pages folder with a link or a junction anywhere inside. It can point anywhere, so the whole document is left alone."""
    with os.scandir(folder) as entries:
        return any(_is_link(e) or (e.is_dir() and _holds_a_link(e.path)) for e in entries)


def cloud_only(st):
    """True for a file that is only in the cloud (OneDrive, iCloud). Opening it would download it."""
    return bool(getattr(st, "st_file_attributes", 0) & 0x441000 or getattr(st, "st_flags", 0) & 0x40000000)


# ---------- reading content ----------

# A string in a PDF, and a list of them. The limits keep a crafted file from taking hours or filling the memory.
_PDF_STRING = rb"\(([^\\()]*(?:\\.[^\\()]*){0,5000})\)"
PDF_TEXT = re.compile(rb"(?<!\\)" + _PDF_STRING + rb"\s*(?:Tj|TJ|'|\")|"
                      rb"\[([^\[\]()\\]*(?:\([^\\()]*(?:\\.[^\\()]*){0,5000}\)[^\[\]()\\]*){0,5000})\]\s*TJ")
_PDF_PIECE = re.compile(_PDF_STRING + rb"|<[0-9A-Fa-f\s]*>|(-?\d*\.?\d+)")     # in a TJ list: a string, one in hex (not read), or a step between two


def _tj_text(pieces):
    """One TJ list as it reads. Its strings are parts of one word, unless the numbers between two of them make a big step forward,
    about the width of a narrow space: -120 or less."""
    out, step = [], 0.0
    for m in _PDF_PIECE.finditer(pieces):
        if m.group(2):
            step += float(m.group(2))
            continue
        if m.group(1) is None:
            continue
        if step <= -120:
            out.append(b" ")
        out.append(m.group(1))
        step = 0.0
    return b"".join(out)


def _pdf_fallback_text(p):
    """Tiny stdlib PDF text grab: plain and flate-compressed streams, simple (text) strings only."""
    try:
        with open(p, "rb") as f:
            data = f.read(4 << 20)
    except OSError:
        return ""
    chunks, room = [data], 10 << 20                       # for all streams together: a small file can unpack to gigabytes
    for part in data.split(b"endstream")[:-1]:            # one regex from "stream" to "endstream" takes hours on a crafted file
        m = re.search(rb"stream\r?\n", part)
        if not m or re.search(rb"/Subtype\s*/Image\b", part[part.rfind(b"obj", 0, m.start()):m.start()]):
            continue                                      # a picture has no text, and would use up the room
        try:
            chunks.append(zlib.decompressobj().decompress(part[m.end():], min(room, 5_000_000)))
        except Exception:
            continue
        room -= len(chunks[-1])
        if room <= 0:
            break
    parts, size = [], 0
    for c in chunks:
        for match in PDF_TEXT.finditer(c):                # one at a time: a small file can hold millions of them
            s = match.groups(b"")
            raw = s[0] or _tj_text(s[1])
            if not raw:
                continue
            raw = re.sub(rb"\\([()\\])", rb"\1", raw)
            parts.append(raw.decode("latin-1", "ignore"))
            size += len(raw)
            if size > 6000:
                break
        if size > 6000:
            break
    text = " ".join(parts)
    return text if len(re.findall(r"[A-Za-z]{3,}", text)) >= 5 else ""


def _pdftotext(p):
    """The first two pages through poppler. Only the start of what it prints is kept: a small file can print gigabytes."""
    with subprocess.Popen(["pdftotext", "-l", "2", "--", str(p), "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as run:
        stop = threading.Timer(PDFTOTEXT_SECONDS, run.kill)
        stop.start()
        try:
            out = run.stdout.read(24000)                       # 6000 characters, at up to 4 bytes each
        finally:
            stop.cancel()
            run.kill()
    return out.decode("utf-8", "replace")[:6000]


def read_content(p):
    """First page or so of text. Returns None when a PDF could not be read at all."""
    ext = p.suffix.lower()
    try:
        if ext == ".docx":
            with zipfile.ZipFile(p) as z:
                if z.getinfo("word/document.xml").compress_type > zipfile.ZIP_DEFLATED:
                    return ""                   # Word never packs it so, and Python 3.9 would unpack it all at once
                with z.open("word/document.xml") as f:
                    xml = f.read(4 << 20).decode("utf-8", "ignore")    # a small file can unpack to gigabytes
            return re.sub(r"<[^<>]+>", " ", xml)[:6000]
        if ext == ".rtf":
            raw = p.read_bytes()[:4 << 20].decode("utf-8", "ignore")
            start = raw.find("\\pard")
            body = raw[start:] if start > 6000 else raw    # long lists of fonts and styles can come before the text
            if "\\pict" in body:
                body = re.sub(r"[0-9a-fA-F]{64,}\s*", "", body)    # and so can a picture
            text = re.sub(r"\\(?:'..|[A-Za-z]+-?\d* ?)|[{}\\]", " ", body[:100000])
            return " ".join(text.split())[:6000]
        if ext in (".txt", ".md"):
            return p.read_text("utf-8", "ignore")[:6000]
        if ext == ".pdf":
            if shutil.which("pdftotext"):
                try:
                    text = _pdftotext(p)
                    if text.strip():
                        return text
                except Exception:
                    pass
            text = _pdf_fallback_text(p)
            return text[:6000] if text else None
    except Exception:
        return ""
    return ""


# ---------- hashing ----------

def _feed(h, path):
    """Adds a file to the hash, a megabyte at a time."""
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)


def sha_of(p):
    """SHA-256 of a file, or of a bundle directory (.pages on macOS can be a folder)."""
    p = Path(p)
    h = hashlib.sha256()
    if p.is_dir():
        for sub in sorted(x for x in p.rglob("*") if x.is_file()):
            h.update(sub.relative_to(p).as_posix().encode("utf-8", "ignore"))
            _feed(h, sub)
    else:
        _feed(h, p)
    return h.hexdigest()



def _bundle_size(p):
    total = 0
    for sub in Path(p).rglob("*"):
        try:
            if sub.is_file():
                total += sub.stat().st_size
        except OSError:
            continue
    return total


def _in_cloud(p, st, is_bundle):
    if is_bundle:
        return any(cloud_only(x.stat()) for x in p.rglob("*") if x.is_file())
    return cloud_only(st)


# ---------- scanning ----------

class Progress:
    def __init__(self, stream=None, every=PROGRESS_SECONDS):
        self.stream = stream if stream is not None else sys.stderr
        self.every = every
        self.last = time.monotonic()
        self.folders = 0
        self.cands = 0

    def tick(self, folder):
        if self.stream is None:
            return
        now = time.monotonic()
        if now - self.last >= self.every:
            self.last = now
            print(f"scanned {self.folders} folders, {self.cands} candidates, now in {folder}",
                  file=self.stream, flush=True)


def _library_folders(library, searched):
    """The parts of a Library folder that are worth searching."""
    found = []
    for keep in LIBRARY_KEEP:
        sub = Path(library) / keep
        if sub.is_dir() and not _leads_out(sub, searched):
            found.append(sub)
    return found


def _walk(roots, visited, skipped, links, work, progress, exts=EXTS):
    """Yield (path, is_bundle). Each real folder is visited once, so loops and overlaps are harmless."""
    searched = [_real(r) for r in roots]
    for root in roots:
        stack = [Path(root)]
        while stack:
            d = stack.pop()
            try:
                real = os.path.normcase(os.path.realpath(str(d)))
                if real in visited or _inside_kit(d):
                    continue
                visited.add(real)
                progress.folders += 1
                progress.tick(d)
                entries = list(os.scandir(d))
            except (PermissionError, OSError) as e:
                skipped.append((str(d), type(e).__name__))
                continue
            for e in entries:
                try:
                    name = e.name
                    is_dir = e.is_dir()
                    ext = os.path.splitext(name)[1].lower()
                    is_bundle = is_dir and ext == ".pages"          # macOS bundle: a document, not a folder to search
                    is_folder = is_dir and not is_bundle
                    if is_folder and (name.lower() in SKIP_DIRS or name.startswith(".")):
                        continue
                    if (is_dir or ext in exts) and _is_link(e) and _leads_out(e.path, searched):
                        links.append(e.path)
                        continue
                except OSError:
                    continue
                if is_folder and is_work_storage(name):
                    work.append(e.path)                      # also inside a searched folder. One the user named is a root itself
                elif is_folder and name == "Library":
                    stack.extend(_library_folders(e.path, searched))
                elif is_folder:
                    stack.append(Path(e.path))
                elif is_bundle or ext in exts:
                    yield Path(e.path), is_bundle


def _why_listed(f, is_bundle, st, evidence, counts):
    """Why a file goes on the list, or None. counts gets the files that are only in the cloud and the PDFs that could not be read."""
    if evidence:
        return evidence_kind(f)
    if NAME_HINT.search(f.stem) or NAME_HINT.search(plain_name(f.stem)):
        return "name"
    if PRIVATE_NAME.search(plain_name(f.stem)) or evidence_kind(f):
        return None            # the name says it is something private, so it is not opened to find out
    if f.suffix.lower() not in CONTENT_EXTS or is_bundle:
        return None
    if cloud_only(st):
        counts["in_cloud"] += 1
        return None
    text = read_content(f)
    if text is None:
        counts["unreadable_pdfs"] += 1
        return None
    return "content" if TEXT_HINT.search(text) else None


def _entry(f, is_bundle, st, size, reason, evidence, counts):
    """-> (the hash that tells two copies of a file apart, one row of the list).
    Proof documents can be very private, so nothing is opened (or pulled down from a cloud) before the user has picked it.
    Its id comes from the name, size and date. The same goes for a cloud-only file."""
    cloud = not evidence and _in_cloud(f, st, is_bundle)
    counts["in_cloud"] += cloud
    unopened = evidence or cloud
    h = hashlib.sha256(f"{f.name}|{size}|{st.st_mtime}".encode()).hexdigest() if unopened else sha_of(f)
    return h, {"path": str(f), "size": size, "mtime": st.st_mtime, "reason": reason,
               "sha256": "" if unopened else h, "id": h[:8], "bundle": is_bundle, "real": _real(f)}


def scan(roots, progress_stream=None, quiet=False, evidence=False):
    """Walk the roots and return a result dict. Ctrl+C stops cleanly and keeps what was found.
    With evidence=True, list proof documents by file name only (see evidence_kind)."""
    progress = Progress(None if quiet else progress_stream)
    visited, skipped, links, work, found, hashes = set(), [], [], [], [], set()
    counts = Counter()
    interrupted = False
    try:
        for f, is_bundle in _walk([Path(r) for r in roots], visited, skipped, links, work, progress,
                                  EVIDENCE_EXTS if evidence else EXTS):
            try:
                if is_bundle and _holds_a_link(f):     # before anything in it is looked at
                    skipped.append((str(f), "a link inside"))
                    continue
                st = f.stat()
                size = _bundle_size(f) if is_bundle else st.st_size
            except OSError:
                continue
            if size > MAX_MB * 1024 * 1024 or size == 0:
                continue
            reason = _why_listed(f, is_bundle, st, evidence, counts)
            if not reason:
                continue
            try:
                digest, entry = _entry(f, is_bundle, st, size, reason, evidence, counts)
            except OSError as e:
                skipped.append((str(f), type(e).__name__))
                continue
            if digest in hashes:  # same file saved twice
                continue
            hashes.add(digest)
            found.append(entry)
            progress.cands = len(found)
    except KeyboardInterrupt:
        interrupted = True
        print("\nStopped by Ctrl+C. Writing what was found so far.", file=sys.stderr)
    work = [p for p in work if os.path.normcase(os.path.realpath(p)) not in visited]      # not the ones searched as named folders
    found.sort(key=lambda c: (-c["mtime"], c["path"]))
    for i, c in enumerate(found, 1):
        c["n"] = i
    return {"candidates": found, "skipped": skipped, "unreadable_pdfs": counts["unreadable_pdfs"], "links": links, "work": work,
            "in_cloud": counts["in_cloud"], "interrupted": interrupted, "folders": progress.folders, "roots": [str(r) for r in roots],
            "pdftotext": bool(shutil.which("pdftotext")), "evidence": evidence}



def write_listing(result, dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    cands = result["candidates"]
    manifest = {"generated": datetime.now().isoformat(timespec="seconds"), "roots": result["roots"],
                "candidates": [{**c, "mtime_iso": datetime.fromtimestamp(c["mtime"]).isoformat(timespec="seconds")}
                               for c in cands]}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    evidence = result.get("evidence", False)
    lines = ["# Evidence candidates (matched by file name only)" if evidence else "# Harvest candidates", ""]
    if result["interrupted"]:
        lines += ["**Scan was stopped early (Ctrl+C). This list is partial.**", ""]
    flag = "--evidence " if evidence else ""
    lines += [f"Pick rows by number or by id: `{flag}--copy --pick 3,a1b2c3d4`" +
              ("." if evidence else ", or `--copy --all`."), "",
              f"| # | id | Modified | {'Kind' if evidence else 'Matched by'} | File |", "|---|---|---|---|---|"]
    lines += [f"| {c['n']} | {c['id']} | {datetime.fromtimestamp(c['mtime']):%Y-%m-%d} | {c['reason']} | "
              f"{c['path']} |" for c in cands]
    lines += ["", f"Scanned {result['folders']} folders in {len(result['roots'])} roots."]
    sk = result["skipped"]
    if sk:
        lines += ["", f"**{len(sk)} folders could not be read** (permission or disk errors, or a link inside). First {min(10, len(sk))}:"]
        lines += [f"- {p} ({why})" for p, why in sk[:10]]
    links = result.get("links", [])
    if links:
        lines += ["", f"**{len(links)} links that lead somewhere else were not followed.** If the user wants one "
                      f"searched, add it with `--root`. First {min(10, len(links))}:"]
        lines += [f"- {p}" for p in links[:10]]
    work = result.get("work", [])
    if work:
        lines += ["", f"**{len(work)} folders that look like an employer's, or a copy of one, were left out.** If the user wants one "
                      "searched, add it with `--root`:"]
        lines += [f"- {p}" for p in work[:100]]
    if result.get("in_cloud"):
        lines += ["", f"{result['in_cloud']} files are only in the cloud, so they were not opened; only their names "
                      "were checked. Copying a listed one downloads it. To search inside them, set their folder to "
                      "Always keep on this device (iCloud on a Mac: Keep Downloaded), then list again."]
    if result["unreadable_pdfs"]:
        lines += ["", f"{result['unreadable_pdfs']} PDFs could not be read for content; only their names were checked."]
        if not result["pdftotext"]:
            lines += ["(Installing poppler's `pdftotext` would let the scan read most of them.)"]
    (dest / "candidates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "\n".join(lines)


# ---------- copying ----------

class PickError(Exception):
    pass


def parse_picks(spec, candidates):
    """Turn '3,a1b2c3d4' into a list of candidates. Raises PickError on empty or unknown tokens."""
    tokens = [t.strip().lower() for t in (spec or "").split(",") if t.strip()]
    if not tokens:
        raise PickError("--pick is empty. Give row numbers or ids from candidates.md (e.g. --pick 1,3), "
                        "or use --all to copy everything. Nothing was copied.")
    by_id = {c["id"]: c for c in candidates}
    by_n = {str(c["n"]): c for c in candidates}
    chosen, bad = [], []
    for t in tokens:
        c = by_id.get(t) or by_n.get(t)
        if c is None:
            bad.append(t)
        elif c not in chosen:
            chosen.append(c)
    if bad:
        raise PickError(f"Not in the list: {', '.join(bad)}. Use row numbers or ids from candidates.md. "
                        "Nothing was copied.")
    return chosen


def safe_name(stem):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-.") or "file"


def changed(src, c):
    """True when the original is not the file the user saw in the list."""
    if c["sha256"]:
        return sha_of(src) != c["sha256"]
    st = src.stat()
    return st.st_mtime != c["mtime"] or (not src.is_dir() and st.st_size != c["size"])


def _moved(src, c, roots):
    """True when the path no longer leads to the file that was listed, for example because a folder above it became a link."""
    real = _real(src)
    if "real" in c:
        return real != c["real"]
    return not any(real.startswith(_real(r)) for r in roots)      # a list made by an older version has no "real"


def _remove_copy(target):
    """Take back a copy that is not good. copy2 also copies "read only", and Windows does not delete such a file."""
    try:
        for f in [target, *target.rglob("*")]:
            if f.is_file():
                os.chmod(f, stat.S_IREAD | stat.S_IWRITE)
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
    except OSError:
        pass                                  # for example open in another program: the caller says so


def _arrived(folder, copy):
    """True when every file of a copied folder is in the copy with the same content. More files in the copy are fine."""
    for f in folder.rglob("*"):
        if f.is_file():
            made = copy / f.relative_to(folder)
            if not made.is_file() or sha_of(made) != sha_of(f):
                return False
    return True


def dest_name(c):
    p = Path(c["path"])
    date = datetime.fromtimestamp(c["mtime"]).strftime("%Y-%m-%d")
    return f"{date}_{safe_name(p.stem)[:80]}_{c['sha256'][:8]}{p.suffix.lower()}"  # Windows limits a path's length


def _chosen_rows(candidates, pick, copy_all):
    """What --pick or --all ask for. Raises PickError when it is neither or both."""
    if copy_all and pick is not None:
        raise PickError("Use either --all or --pick, not both. Nothing was copied.")
    if copy_all:
        return candidates
    if pick is not None:
        return parse_picks(pick, candidates)
    raise PickError("Say what to copy: --pick 1,3 (rows or ids from candidates.md) or --all. "
                    "Nothing was copied.")


def _check_original(src, c, roots):
    """Is the original still the file that was listed? -> (why it is not copied, None), or (None, its sha256)."""
    if not src.exists():
        return "original no longer exists", None
    try:
        if _moved(src, c, roots):
            return "its path now leads somewhere else; re-run the listing", None
        if src.is_dir() and _holds_a_link(src):
            return "it has a link inside, which can point anywhere", None
        if changed(src, c):
            return "original changed since the list was made; re-run the listing", None
        return None, c["sha256"] or sha_of(src)
    except OSError as e:
        return f"cannot read original ({type(e).__name__})", None


def _reserve(src, target):
    """Takes the name before anything is written: what another run put there is never removed. -> why it can't, or None."""
    try:
        if src.is_dir():
            target.mkdir()
        else:
            open(target, "xb").close()
    except FileExistsError:
        return "already copied"
    except OSError as e:
        return f"could not copy ({type(e).__name__})"
    return None


def _copy_checked(src, c, target, roots):
    """Copy to the reserved place and check what arrived. -> what went wrong, or None."""
    try:
        if src.is_dir():
            shutil.copytree(src, target, dirs_exist_ok=True)
        else:
            shutil.copy2(src, target)
        # What arrived must be what was checked. A copied folder can gain system files on some disks, so there the original is read
        # again, and then each of its files is looked up in the copy.
        if sha_of(src if src.is_dir() else target) != c["sha256"] or _moved(src, c, roots):
            return "original changed while it was being copied; re-run the listing"
        if src.is_dir() and not _arrived(src, target):
            return "the copy is not the same as the original; copy it again"
    except OSError as e:
        return f"could not copy ({type(e).__name__})"
    return None


def _copy_one(src, c, dest, roots):
    """-> (the name of the copy, why there is none). The second is None when the copy is good."""
    name = dest_name(c)
    target = dest / name
    problem = _reserve(src, target)
    if problem:
        return name, problem
    problem = _copy_checked(src, c, target, roots)
    if problem:
        _remove_copy(target)                               # half a copy would count as "already copied"
        if target.exists():
            problem += f". Delete {name} from {dest} yourself: it is not a good copy"
    return name, problem


def _add_to_index(dest, rows):
    index = dest / "INDEX.md"
    if not index.exists():
        index.write_text("# Harvested files (copies; originals untouched)\n\n"
                         "| copy | original | modified | sha256 |\n|---|---|---|---|\n", encoding="utf-8")
    with open(index, "a", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")


def copy_from_manifest(dest, pick=None, copy_all=False, out=print):
    """Copy manifest entries. Returns (copied, skipped) lists; raises PickError for bad input."""
    dest = Path(dest)
    mf = dest / "manifest.json"
    if not mf.exists():
        raise PickError("No manifest.json found. Run the listing first (py tools/harvest.py), "
                        "review it with the user, then copy.")
    manifest = json.loads(mf.read_text(encoding="utf-8"))
    cands, roots = manifest["candidates"], manifest.get("roots", [])
    copied, skipped = [], []
    index_rows = []
    for c in _chosen_rows(cands, pick, copy_all):
        src = Path(c["path"])
        why, sha = _check_original(src, c, roots)
        if why:
            skipped.append((c, why))
            continue
        c = {**c, "sha256": sha}
        name, why = _copy_one(src, c, dest, roots)
        if why:
            skipped.append((c, why))
            continue
        copied.append((c, name))
        modified = datetime.fromtimestamp(c["mtime"])
        index_rows.append(f"| {name} | {c['path']} | {modified:%Y-%m-%d} | {c['sha256']} |")
    if index_rows:
        _add_to_index(dest, index_rows)
    return copied, skipped



# ---------- CLI ----------

def main(argv=None):
    ap = argparse.ArgumentParser(description="Find old resumes and cover letters and copy them (never move).")
    ap.add_argument("--roots", action="store_true", help="only print the folders that would be searched")
    ap.add_argument("--root", action="append", default=[], help="add a folder to search (repeatable)")
    ap.add_argument("--only", action="append", default=[],
                    help="search only this folder, none of the default ones (repeatable)")
    ap.add_argument("--copy", action="store_true", help="copy files listed in manifest.json (no rescan)")
    ap.add_argument("--pick", default=None, help="comma-separated row numbers or ids from candidates.md")
    ap.add_argument("--all", action="store_true", help="with --copy: copy every candidate")
    ap.add_argument("--evidence", action="store_true",
                    help="proof documents (certificates, transcripts, reviews, offers, references, awards) "
                         "by file name, listed and copied in source/evidence/")
    args = ap.parse_args(argv)
    dest = EVIDENCE_DEST if args.evidence else DEST
    flag = "--evidence " if args.evidence else ""

    if args.roots:
        found = discover_roots(args.root, args.only)
        if not found:
            print("No folders found to search. Add one with --root \"<folder>\".")
        for p, label in found:
            print(f"{p}    ({label})")
        print(f"\n{len(found)} folders. Nothing was scanned.")
        return 0

    if args.copy:
        if args.evidence and args.all:
            print("Error: --all is not available with --evidence. Name matching also catches private papers, "
                  "so have the user pick each row: --evidence --copy --pick 1,3. Nothing was copied.",
                  file=sys.stderr)
            return 2
        try:
            copied, skipped = copy_from_manifest(dest, args.pick, args.all)
        except PickError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 2
        for c, why in skipped:
            print(f"Skipped {c['path']}: {why}")
        print(f"\nCopied {len(copied)} files, skipped {len(skipped)}. Folder: {dest}")
        if copied:
            print(f"Index: {dest / 'INDEX.md'}")
        return 0

    roots = [p for p, _ in discover_roots(args.root, args.only)]
    if args.only and not roots:
        print("None of the --only folders exist (or they are the kit or data folder). Nothing searched.",
              file=sys.stderr)
        return 2
    print(f"Searching {len(roots)} folders. This can take a few minutes; progress prints every 2 seconds.",
          file=sys.stderr)
    result = scan(roots, progress_stream=sys.stderr, evidence=args.evidence)
    print(write_listing(result, dest))
    print(f"\n{len(result['candidates'])} candidates. Nothing copied. Review the list with the user, then run "
          f"{flag}--copy --pick 1,2 (rows or ids)" + ("." if args.evidence else " or --copy --all."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
