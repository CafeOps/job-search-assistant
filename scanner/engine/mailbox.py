"""Reads job alert emails: from a mailbox over IMAP, or from files the user or their assistant saved.

The mailbox is opened read only and only mail from the listed senders is fetched. Nothing is marked as read,
moved or deleted. It uses the app password that tools/email_setup.py saved for sending the daily email."""
from __future__ import annotations

import datetime as dt
import email
import email.policy
import email.utils
import html
import imaplib
import re
import ssl
from pathlib import Path

UTC = dt.timezone.utc
SERVICE = "job-search-assistant-smtp"
HOSTS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "yahoo.com": "imap.mail.yahoo.com",
         "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com", "aol.com": "imap.aol.com",
         "fastmail.com": "imap.fastmail.com"}


class MailError(Exception):
    """The mailbox could not be read. The message is for the user."""


def saved_password(address):
    try:
        import keyring
        return keyring.get_password(SERVICE, address)
    except Exception:       # no keyring package, or no password store on this computer
        return None


def other_server(address, host):
    """The mail server that the password was saved for, when the settings name one of somebody else now. "" when all is well."""
    try:
        import keyring
        saved = keyring.get_password(SERVICE + "-server", address)
    except Exception:
        return ""
    return saved if saved and _house(saved) != _house(str(host)) else ""


def _house(name):
    """smtp.gmail.com and imap.gmail.com belong together."""
    return name.partition(".")[2] if name.count(".") > 1 else name


def not_genuine(m):
    """Did the mail server find that the sender is not who it says? It writes its note above any that the sender wrote."""
    notes = [re.sub(r"\([^()]*\)", "", str(h)).lower() for h in m.get_all("Authentication-Results") or []]

    def verdicts(check):
        found = (re.findall(rf"(?:^|;)\s*{check}\s*=\s*(\w+)", note) for note in notes)
        return next((x for x in found if x), [])
    dmarc, dkim = verdicts("dmarc"), verdicts("dkim")
    return "fail" in dmarc or "pass" not in dmarc and "fail" in dkim and "pass" not in dkim


def message_text(raw):
    """A raw email -> (sent time, sender address, plain text). The text is None when the sender failed the mail server's check."""
    m = email.message_from_bytes(raw, policy=email.policy.default)
    try:
        sent = email.utils.parsedate_to_datetime(str(m["Date"]))
        sent = sent.astimezone(UTC) if sent.tzinfo else sent.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        sent = dt.datetime.now(UTC)
    part = m.get_body(preferencelist=("plain", "html"))
    body = part.get_content() if part else ""
    if part and part.get_content_type() == "text/html":     # keep each link under its text
        body = re.sub(r"""(?is)<a\b[^>]*href=["']([^"']+)["'][^>]*>(.*?)</a>""", r"\n\2\n\1\n", body)
        body = html.unescape(re.sub(r"<[^>]+>", "\n", body))
    return sent, email.utils.parseaddr(str(m["From"]))[1].lower(), None if not_genuine(m) else body


def secure(host, timeout):
    """A connection to a mail server that proved who it is. Python doesn't ask for that by itself."""
    return imaplib.IMAP4_SSL(host, timeout=timeout, ssl_context=ssl.create_default_context())


def quoted(s):
    """A quoted string for a mail command. A command ends at a line break, so none gets through."""
    return '"' + re.sub(r"[\r\n\0]", "", str(s)).replace("\\", "\\\\").replace('"', '\\"') + '"'


class ImapBox:
    def __init__(self, address, host, password, connect=secure, folder="INBOX"):
        self.address, self.host, self.password, self.connect, self.folder = address, host, password, connect, folder

    def messages(self, senders, days):
        since = (dt.datetime.now(UTC) - dt.timedelta(days=days)).strftime("%d-%b-%Y")
        out, box = [], None
        try:
            box = self.connect(self.host, timeout=30)
            box.login(self.address, self.password)
            if box.select(quoted(self.folder), readonly=True)[0] != "OK":
                raise MailError(f"there is no mail folder called {self.folder}. Set job_alerts.folder")
            for sender in senders:
                _, found = box.search(None, "FROM", quoted(sender), "SINCE", since)
                for number in (found[0] or b"").split()[-20:]:
                    _, data = box.fetch(number, "(BODY.PEEK[])")
                    raw = next((x[1] for x in data if isinstance(x, tuple)), None)
                    if raw:
                        sent, address, body = message_text(raw)
                        if address in senders:      # the search also finds the name, and anyone can put an address in their name
                            out.append((sent, body))
        except imaplib.IMAP4.error as e:
            raise MailError(f"{self.host} refused the sign-in or the search for {self.address} ({e}). "
                            "Check the app password with tools/email_setup.py") from None
        except OSError as e:
            raise MailError(f"could not reach {self.host} ({e})") from None
        finally:
            if box is not None:
                try:
                    box.logout()
                except Exception:
                    pass
        return out


class FolderBox:
    """Alert emails saved as .eml or .txt files. For people whose mail can't be read with an app password."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def messages(self, senders, days):
        out, oldest = [], dt.datetime.now(UTC) - dt.timedelta(days=days)
        for f in sorted(self.folder.glob("*")) if self.folder.is_dir() else []:
            if f.suffix.lower() == ".eml":
                sent, sender, body = message_text(f.read_bytes())
                if sender not in senders:
                    continue
            elif f.suffix.lower() in (".txt", ".md"):
                sent, body = dt.datetime.fromtimestamp(f.stat().st_mtime, UTC), f.read_text(encoding="utf-8", errors="replace")
            else:
                continue
            if sent >= oldest:
                out.append((sent, body))
        return out


def open_box(settings, folder):
    """The mailbox the settings ask for."""
    cfg = settings.job_alerts
    where = str(cfg.get("read_from") or "mailbox").strip().lower()
    if where not in ("mailbox", "folder"):
        raise MailError(f"job_alerts.read_from is '{where}'. It can be mailbox or folder, so nothing was opened")
    if where == "folder":
        return FolderBox(folder)
    address = str(cfg.get("address") or settings.email.get("from") or "").strip()
    if not address:
        raise MailError("no address to read. Set job_alerts.address, or email.from")
    host = str(cfg.get("imap_host") or HOSTS.get(address.rsplit("@", 1)[-1].lower()) or "")
    if not host:
        raise MailError(f"the mail server for {address} is not known. Set job_alerts.imap_host")
    saved_for = other_server(address, host)
    if saved_for:
        raise MailError(f"the settings name the mail server {host}, but the password was saved for {saved_for}, so the mailbox stays closed. "
                        "Did you change it? Then run tools/email_setup.py --configure and --password")
    password = saved_password(address)
    if not password:
        raise MailError(f"no saved app password for {address}. Run tools/email_setup.py --password, or set "
                        "job_alerts.read_from to \"folder\"")
    return ImapBox(address, host, password, folder=str(cfg.get("folder") or "INBOX"))
