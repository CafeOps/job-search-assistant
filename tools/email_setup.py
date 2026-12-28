"""Daily-email setup wizard (SMTP). The AI runs the steps. The USER types the password.

Steps:
  python tools/email_setup.py --configure --provider gmail --from me@gmail.com --to me@gmail.com
      writes the new settings aside, under email.new in <data folder>/scanner-config.json (stops if `keyring` is
      missing). The daily email goes on as before until --turn-on
  python tools/email_setup.py --install-deps
      installs `keyring` into this Python. Ask the user first. Nothing else installs anything.
  python tools/email_setup.py --password
      THE USER runs this themselves, in a terminal on their own computer. A small password box opens (a
      hidden prompt if there is no screen) and the user pastes the app password there. It is saved in Windows
      Credential Manager / macOS Keychain, and never printed, logged, passed as an argument or environment
      variable, or shown to the AI. With no secure store, or no GUI and no interactive terminal, it refuses
      and prints the exact command for the user to run.
  python tools/email_setup.py --test
      sends one test email (only after the user said yes to a test)
  python tools/email_setup.py --turn-on
      THE DAILY EMAIL USES THE NEW SETTINGS FROM HERE ON. Until then it stays off, or goes on as before.
      Run this once the user has said that the test email arrived.
  python tools/email_setup.py --remove
      deletes the saved password

Gmail needs 2-Step Verification on, then an app password: https://myaccount.google.com/apppasswords
Some accounts can't make app passwords (work or school accounts, Advanced Protection, security-key-only
sign-in). Then use another address, or skip email and read the digest file.
"""
import argparse
import contextlib
import importlib
import json
import os
import site
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scanner"))
import paths  # noqa: E402
from engine.store import write_text  # noqa: E402

ROOT = paths.kit_root()
CFG = paths.data_dir() / "scanner-config.json"
SERVICE = "job-search-assistant-smtp"
OPENS = "It opens this whole mailbox. An extra address just for the job search is safer."
CONNECTORS = ("claude", "codex")         # these send the daily email without the app password
PROVIDERS = {
    "gmail": ("smtp.gmail.com", 465),
    "outlook": ("smtp-mail.outlook.com", 587),
    "yahoo": ("smtp.mail.yahoo.com", 465),
    "icloud": ("smtp.mail.me.com", 587),
}


def load():
    """The scanner config if there is one, else an empty dict. The example config is never copied in:
    its made-up search settings would silently become the user's real ones."""
    if CFG.exists():
        return json.loads(CFG.read_text(encoding="utf-8-sig"))
    return {}


def block(cfg):
    """The email settings. What --configure wrote waits in them under "new" until --turn-on."""
    email = cfg.get("email")
    return email if isinstance(email, dict) else {}


def newest(cfg):
    """The settings that --password and --test work on."""
    email = block(cfg)
    return {**email, **email.get("new", {})}


def addresses(cfg):
    """Every address that may have a password in the store: the one in use, the new one, and those before them."""
    return {block(cfg).get("from"), newest(cfg).get("from"), *(newest(cfg).get("earlier") or [])} - {None}


def as_before(email):
    """-> what the daily email does until --turn-on"""
    mode = email.get("mode", "smtp")
    if mode in CONNECTORS:
        return "still goes through the mail connector"
    return f"still goes to {email.get('to')} as before" if mode == "smtp" and email.get("smtp_host") else "stays off"


def command(flag):
    """This tool with that flag, as a line that runs from any folder."""
    return paths.as_line(sys.executable, ROOT / "tools" / "email_setup.py", flag)


def ensure_keyring():
    """Return the keyring module, or stop. Never installs anything (that is --install-deps, with the user's OK)."""
    try:
        import keyring
    except ImportError:
        sys.exit(f"The 'keyring' package is missing. Run: {command('--install-deps')} (ask the user first)")
    try:
        name = type(keyring.get_keyring()).__name__.lower()
    except Exception as e:
        sys.exit(f"The password store could not start ({type(e).__name__}). Email can't be set up safely. "
                 "Skip email and use digest-only mode (email mode none).")
    if "fail" in name or "plaintext" in name or "null" in name:
        sys.exit(f"No secure password store is available here ({name}). Email can't be set up safely. "
                 "Skip email and use digest-only mode (email mode none).")
    return keyring


def install_deps():
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    cmd = paths.pip_install("keyring")
    if not in_venv and "--user" not in cmd:
        cmd.insert(4, "--user")
    print("Installing the 'keyring' package into this Python: " + " ".join(cmd), flush=True)
    if subprocess.run(cmd).returncode != 0:
        other = " Debian and Ubuntu also have it as: sudo apt install python3-keyring" if sys.platform.startswith("linux") else ""
        sys.exit("The install did not work. The lines above say why." + other)
    if "--user" in cmd:
        site.addsitedir(site.getusersitepackages())     # the first package makes that folder, and a running Python doesn't look again
    importlib.invalidate_caches()
    ensure_keyring()
    print(f"keyring is installed and a secure password store is available. Next: {command('--configure')}")


def gui_available():
    try:
        import tkinter  # noqa: F401
    except Exception:
        return False
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return False
    return True


def interactive():
    return sys.stdin is not None and sys.stdin.isatty()


def configure(a):
    ensure_keyring()        # stop before writing anything if the password store is not ready
    cfg = load()
    had_config = CFG.exists()
    if a.smtp_host or a.smtp_port:  # explicit settings win over the provider preset
        host, port = a.smtp_host, a.smtp_port
    else:
        host, port = PROVIDERS.get(a.provider, (None, None))
    if not host or not port:
        sys.exit("Unknown provider. Pass --smtp-host and --smtp-port.")
    email = {k: v for k, v in block(cfg).items() if v != "you@example.com"}      # the example's stand-ins are nobody's settings
    if not email.get("smtp_host"):
        email.setdefault("mode", "none")
    new = {"from": a.sender, "to": a.to or a.sender, "smtp_host": host, "smtp_port": int(port)}
    earlier = addresses(cfg) - {a.sender, "you@example.com"}
    if earlier:
        new["earlier"] = sorted(earlier)        # so that --remove finds their passwords too
    if email.get("mode", "smtp") != "smtp":
        # The app password sends nothing yet. The job alert reader and the menu in start.py look for these two here.
        # Without a port nothing is sent, also when an old schedule insists on the app password.
        email.update({"from": a.sender, "smtp_host": host})
        email.pop("smtp_port", None)
    cfg["email"] = {"subject_prefix": "Job picks", **email, "new": new}
    write_text(CFG, json.dumps(cfg, indent=2))
    if "outlook" in host:
        print("NOTE: Microsoft often refuses app passwords for personal Outlook.com, Hotmail and Live accounts now. If the "
              "test email fails, send from another address (Gmail works) or use digest-only mode.")
    if not had_config:
        print(f"NOTE: {CFG} now holds ONLY the email settings. The scanner settings (keywords, places, pay) "
              "do not exist yet: the intake interview still has to create them before a scan can run.")
    print(f"Email configured: from {a.sender} to {new['to']} via {host}:{port}. Until --turn-on, the daily email "
          f"{as_before(email)}. Next: {command('--password')} (the user types the password).")


def password_box(sender):
    """Ask for the app password in a local window. Fallback: hidden terminal input."""
    try:
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        pw = simpledialog.askstring("Job search assistant: email password",
                                    f"Paste the APP PASSWORD for {sender}.\n"
                                    f"It is saved in your computer's password store, not shown to the AI.\n{OPENS}",
                                    show="*", parent=root)
        root.destroy()
        return pw
    except Exception:
        import getpass
        print(OPENS)
        return getpass.getpass(f"App password for {sender} (typing is hidden): ")


def clean_password(cfg, pw):
    """Gmail shows app passwords in groups of four with spaces, so strip them. Other providers: keep as typed."""
    if cfg.get("email", {}).get("smtp_host") == "smtp.gmail.com":
        return pw.replace(" ", "")
    return pw


def keep_password(keyring, sender, pw, host):
    """Saved with its server, because it goes to no other one. While the daily email works with this address on another server, the
    new password waits beside the old one: only --test uses it, until --turn-on."""
    live = block(load())
    if live.get("mode", "smtp") == "smtp" and live.get("from") == sender and live.get("smtp_host") not in (None, host):
        return keyring.set_password(SERVICE + "-new", sender, pw)
    keyring.set_password(SERVICE, sender, pw)
    keyring.set_password(SERVICE + "-server", sender, host)


def save_password():
    cfg = {"email": newest(load())}
    sender = cfg["email"].get("from")
    if not sender:
        sys.exit("Run --configure first.")
    keyring = ensure_keyring()
    if not gui_available() and not interactive():
        sys.exit("STOP: this environment has no screen and no interactive terminal, so the password can't be typed "
                 "safely here. The USER must run this command themselves, in a terminal on their own computer "
                 f"(not through the AI tool): {command('--password')}")
    pw = password_box(sender)
    if not pw:
        sys.exit("No password entered. Nothing saved.")
    try:
        keep_password(keyring, sender, clean_password(cfg, pw), cfg["email"].get("smtp_host") or "")
    except Exception as e:  # never echo the password, only the store's error type
        sys.exit(f"The password store refused to save it ({type(e).__name__}). Nothing was saved.")
    print(f"Password for {sender} saved in the system password store. To revoke it completely, also delete the app "
          "password in your email account's security settings.")
    if sender != block(load()).get("from"):
        print(f"{sender} is the new setup, not turned on yet. For another address, run --configure with it first.")
    print(f"Next, with the user's yes, send one test email: {command('--test')}")


def send_test():
    code = subprocess.run([sys.executable, str(ROOT / "scanner" / "send_email.py"), "--test"]).returncode
    email = block(load())
    mode = email.get("mode", "smtp")
    if email.get("new") or mode != "smtp":
        daily = as_before(email)
        if code:
            print(f"The daily email {daily}. Next: fix what the lines above say, then run --test again.")
        else:
            then = (". If they want it sent with the app password from now on, run" if mode in CONNECTORS else
                    " until they say yes. Then run")
            print(f"Next: ask the user whether the test email arrived (spam folder too). The daily email {daily}{then}: "
                  f"{command('--turn-on')}")
    sys.exit(code)


def turn_on():
    cfg = load()
    email = newest(cfg)
    email.pop("new", None)
    earlier = addresses(cfg) - {email.get("from"), "you@example.com"}
    if earlier:
        email["earlier"] = sorted(earlier)      # also when an older version wrote these settings
    if not all(email.get(k) for k in ("from", "to", "smtp_host", "smtp_port")):
        sys.exit("Run --configure first.")
    old_server = None
    try:
        import keyring
        waits = keyring.get_password(SERVICE + "-new", email["from"])
        if waits:       # the server first: should the second line fail, the old password still goes to no new server
            old_server = keyring.get_password(SERVICE + "-server", email["from"])
            keyring.set_password(SERVICE + "-server", email["from"], email["smtp_host"])
            keyring.set_password(SERVICE, email["from"], waits)
    except Exception as e:      # never echo the password, only the store's error type
        if old_server:
            with contextlib.suppress(Exception):        # the email that works today goes on
                keyring.set_password(SERVICE + "-server", email["from"], old_server)
        sys.exit(f"The daily email is not turned on: the password store did not let the new password be looked up and moved ({type(e).__name__}). "
                 f"Unlock the store, or run {command('--install-deps')} if the 'keyring' package is missing. Then run: {command('--turn-on')}")
    if waits:
        with contextlib.suppress(Exception):    # it is in place. A copy that stays behind is found by --remove
            keyring.delete_password(SERVICE + "-new", email["from"])
    cfg["email"] = {**email, "mode": "smtp"}
    write_text(CFG, json.dumps(cfg, indent=2))
    print(f"The daily email is on, to {email['to']}. Next: the daily search sends it. If none is scheduled yet, see "
          "docs/06-daily-scan.md, section 6.")


def remove():
    keyring = ensure_keyring()
    cfg, removed, kept = load(), [], []
    alerts = cfg.get("job_alerts")
    mailbox = alerts.get("address") if isinstance(alerts, dict) else None       # the job alerts can come to an address of their own
    names = {str(x) for x in addresses(cfg)} | ({str(mailbox)} if mailbox else set())
    for sender in sorted((names | {x.strip() for x in names}) - {""}):     # the mailbox reader looks a password up without the spaces around it
        found = False
        for more in ("", "-server", "-new"):
            with contextlib.suppress(Exception):        # nothing is saved there, or the store says no: looked at next
                keyring.delete_password(SERVICE + more, sender)
                found = True
        try:
            left = any(keyring.get_password(SERVICE + more, sender) is not None for more in ("", "-new"))
        except Exception:       # a store that can't be looked into may still hold it
            left = True
        if left:
            kept.append(sender)
        elif found:
            removed.append(sender)
    if removed:
        print(f"Saved password removed: {', '.join(removed)}.")
    if kept:
        sys.exit(f"NOT removed for sure: the password store refused, for {', '.join(kept)}. Delete it by hand (Windows: Credential Manager, "
                 f"Mac: Keychain Access): look for {SERVICE}.")
    if not removed:
        print("No saved password found.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configure", action="store_true")
    ap.add_argument("--provider", default="gmail")
    ap.add_argument("--from", dest="sender")
    ap.add_argument("--to")
    ap.add_argument("--smtp-host")
    ap.add_argument("--smtp-port", type=int)
    ap.add_argument("--install-deps", action="store_true")
    ap.add_argument("--password", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--turn-on", action="store_true")
    ap.add_argument("--remove", action="store_true")
    a = ap.parse_args()
    if a.install_deps:
        install_deps()
    elif a.configure:
        if not a.sender:
            sys.exit("--from is required")
        configure(a)
    elif a.password:
        save_password()
    elif a.test:
        send_test()
    elif a.turn_on:
        turn_on()
    elif a.remove:
        remove()
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
