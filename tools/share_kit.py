"""For the owner of the project: make a ZIP of the kit from a clean git checkout. Everybody else shares the link.

It copies ONLY the public kit files (an allowlist), and only when git says they are unchanged, because a resume
typed into a template keeps the template's name. It never includes the data folder or the old profile/ folder,
and refuses if git tracks any file in profile/ or if the data folder sits inside the kit folder and holds files.

Usage: python tools/share_kit.py            -> job-search-assistant-share.zip next to the kit folder
"""
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

ROOT = paths.kit_root()
# The public files of the kit, one per line. Only these are shared, so a personal file saved in the wrong folder can't
# ride along. After adding a file to the kit: git ls-files > tools/kit_files.txt (a test checks that they match).
LIST = ROOT / "tools" / "kit_files.txt"
LINK = "https://github.com/CafeOps/job-search-assistant"


def kit_files():
    return [line.strip() for line in LIST.read_text(encoding="utf-8").splitlines() if line.strip()]


def strangers(listed):
    """Files in the kit folder that are not part of the kit."""
    skip = {".git", "__pycache__", "profile"}
    found = (p.relative_to(ROOT) for p in ROOT.rglob("*") if p.is_file())
    return sorted(p.as_posix() for p in found if not skip & set(p.parts) and p.as_posix() not in listed)


def unchanged(listed):
    """True only when git can say that every listed file is as it was committed."""
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        return False
    r = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=all", "--ignored", "--", *listed],
                       capture_output=True)
    return r.returncode == 0 and not r.stdout.strip()


def tracked_profile_files():
    if not shutil.which("git") or not (ROOT / ".git").exists():
        return []
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "profile"], capture_output=True, text=True)
    return [x for x in r.stdout.splitlines() if x.strip()]


def data_folder_problem():
    """The data folder must not sit inside the kit folder with files in it (they could ride along or be committed)."""
    data = paths.data_dir()
    if paths.inside(data, ROOT) and data.is_dir() and any(f.is_file() for f in data.rglob("*")):
        return (f"STOP: the data folder {data} is inside the kit folder and holds files. "
                "Move it outside the kit (for example to a Job Hunt folder in your home folder), set it with: "
                "python tools/setup_check.py --data-dir <new path> and then run this again.")
    return None


def main():
    listed = kit_files()
    if not unchanged(listed):
        sys.exit("No ZIP made. A file here may hold something you typed, like your resume. "
                 f"Send the other person this link instead: {LINK}")
    problem = data_folder_problem()
    if problem:
        sys.exit(problem)
    bad = tracked_profile_files()
    if bad:
        sys.exit("STOP: git is tracking personal files:\n  " + "\n  ".join(bad) +
                 "\nRemove them from git first: git rm -r --cached profile")
    out = ROOT.parent / "job-search-assistant-share.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in listed:
            z.write(ROOT / f, Path(ROOT.name) / f)
    print(f"Wrote {out} with {len(listed)} files, all from the kit's own list. Easier still: share {LINK}")
    extra = strangers(set(listed))
    if extra:
        print(f"Left out {len(extra)} files that are not part of the kit. If any is personal, move it to your job-hunt folder:\n  "
              + "\n  ".join(extra[:20]))


if __name__ == "__main__":
    main()
