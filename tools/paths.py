"""Where the user's job-hunt files live. One resolver, shared by every tool and the scanner.

The kit folder holds only code. The user's personal files (profile, resumes, scan state, email settings)
live in a separate DATA FOLDER the user chooses. data_dir() finds it, in this order:
  1. the environment variable JOBHUNT_DATA_DIR
  2. the per-user config file, key "data_dir":
       Windows:    %APPDATA%/job-search-assistant/config.json
       macOS/Linux: ~/.config/job-search-assistant/config.json
  3. the old default: <kit>/profile (kept so earlier installs keep working)

Set it once with:  python tools/setup_check.py --data-dir <path>
"""
import json
import os
import re
import shlex
import shutil
import sys
import sysconfig
from pathlib import Path

APP = "job-search-assistant"
ENV_VAR = "JOBHUNT_DATA_DIR"
if sys.platform == "darwin" and not os.environ.get("SSL_CERT_FILE") and os.path.exists("/etc/ssl/cert.pem"):
    import ssl
    if not ssl.get_default_verify_paths().cafile:
        os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"        # a new Python on a Mac has no certificates of its own yet, so no email could be sent

CLOUD_MARKERS = ("onedrive", "icloud", "clouddocs", "mobile documents", "dropbox", "google drive", "googledrive")


def kit_root():
    return Path(__file__).resolve().parent.parent


def config_path():
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP / "config.json"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP / "config.json"


def legacy_dir():
    return kit_root() / "profile"


def _from_config():
    p = config_path()
    try:
        value = json.loads(p.read_text(encoding="utf-8")).get("data_dir")
    except (OSError, ValueError, AttributeError):
        return None
    return Path(value).expanduser() if value else None


def is_chosen():
    """True when the user (or the environment) picked a data folder; False when only the legacy default applies."""
    return bool(os.environ.get(ENV_VAR, "").strip()) or _from_config() is not None


def data_dir():
    env = os.environ.get(ENV_VAR, "").strip()
    if env:
        return Path(env).expanduser()
    return _from_config() or legacy_dir()


def _filled_before(folder):
    """True when this program filled the folder earlier: it holds the settings or the progress notes."""
    if (folder / "scanner-config.json").is_file():
        return True
    try:
        return "\n- setup:" in (folder / "PROGRESS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


OLD_PAPERS = (".docx", ".doc", ".pdf", ".txt", ".rtf", ".odt", ".pages", ".jpg", ".jpeg", ".png")


def _for_everything(folder):
    """Documents, the home folder and other places with a life of their own. A new folder with an old resume in it is none of them."""
    if folder == Path.home().resolve() or folder == folder.parent:
        return True
    inside = [x for x in folder.iterdir() if not x.name.startswith(".") and x.name.lower() not in ("desktop.ini", "thumbs.db")]
    if len(inside) > 5 or any(x.is_dir() or x.suffix.lower() not in OLD_PAPERS for x in inside):
        return True
    return bool(inside) and folder.name.lower() in ("documents", "desktop", "downloads", "onedrive")


def own_folder(path):
    """The folder to use when the user names `path`. They may delete all of it one day, so a folder that holds other
    things is not taken: the files go into "Job Hunt" inside it."""
    folder = Path(path).expanduser().resolve()
    while folder.is_dir() and not _filled_before(folder) and _for_everything(folder):
        folder = folder / "Job Hunt"
    return folder


def set_data_dir(path):
    """Create the folder and remember it in the per-user config file. Returns the absolute path."""
    p = Path(path).expanduser().resolve()
    p.mkdir(parents=True, exist_ok=True)
    cfg_file = config_path()
    cfg_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            cfg = {}
    except (OSError, ValueError):
        cfg = {}
    cfg["data_dir"] = str(p)
    cfg_file.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def in_cloud_sync(path):
    """True when the path looks like it sits inside OneDrive, iCloud, Dropbox or Google Drive."""
    try:
        text = str(Path(path).expanduser().resolve()).lower()
    except OSError:
        text = str(path).lower()
    return any(m in text for m in CLOUD_MARKERS)


VERSIONS = Path(__file__).resolve().parent / "constraints.txt"
TRIED = (3, 15)         # the newest Python that those versions were tried with. For a newer one they may not exist, so it gets the newest


def pip_install(*names):
    """The command that adds packages to this Python, in the versions of constraints.txt. Homebrew's Python on a Mac, and the one that
    belongs to Linux, refuse a plain pip install ("externally managed"). There the packages go into the user's own folder, and the
    system's stay as they are."""
    managed = sys.prefix == sys.base_prefix and (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists()
    exact = ["-c", str(VERSIONS)] if sys.version_info[:2] <= TRIED else []
    return [sys.executable, "-m", "pip", "install", *(["--user", "--break-system-packages"] if managed else []), *exact, *names]


def as_line(*parts):
    """A command as a line to paste into PowerShell (Windows) or bash and zsh (Mac, Linux). A part with a sign that means something to the
    shell goes in quotes: double ones where they are enough, else single ones, in which nothing is run. PowerShell needs an & before a quote."""
    windows = os.name == "nt"
    line = " ".join(_quoted(str(x), windows) for x in parts)
    return "& " + line if windows and line.startswith(('"', "'")) else line


def _quoted(word, windows):
    if re.fullmatch(r"[\w.:\\/=+-]+" if windows else r"[\w.:/=+-]+", word):
        return word
    # These are still read inside double quotes. PowerShell takes the curly quotes for quotes too.
    if not re.search('[$`"\u201c\u201d\u201e]' if windows else r'[$`"\\!]', word):
        return f'"{word}"'
    if windows:
        return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", word) + "'"
    return shlex.quote(word)


def pip_line(*names):
    return as_line(*pip_install(*names))


def libre_office():
    """LibreOffice's program, or None. Its installers for Windows and Mac don't put it where a command is looked for."""
    usual = [Path(os.environ[x]) / "LibreOffice" / "program" / "soffice.exe" for x in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(x)]
    usual.append(Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"))
    return shutil.which("soffice") or shutil.which("libreoffice") or next((str(p) for p in usual if p.exists()), None)


def inside(child, parent):
    """True when child is the same as, or inside, parent."""
    a = os.path.normcase(os.path.realpath(str(child)))
    b = os.path.normcase(os.path.realpath(str(parent)))
    return a == b or a.startswith(b + os.sep)


if __name__ == "__main__":
    print(data_dir())
