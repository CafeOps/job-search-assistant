"""The program of start.py as a page in the user's own browser. start.py opens it. Standard library only.

Other pages in the same browser may be hostile, and so may other programs on this computer. The rules:
  1. The server listens on 127.0.0.1 only, which no other computer can reach. Each request has to name this address.
  2. The address that opens the page holds a secret that works once and becomes a cookie. Browsers send a cookie to
     every port of 127.0.0.1, so ours is only for a folder with a secret name, and the whole page lives in that folder.
  3. A request that changes something has to come from our own page, and to bring one more secret.
  4. Words from job ads are sent as plain JSON, and the page (ui.html) shows them as text, never as HTML. A link comes
     from the job itself, never out of such words.
  5. Every answer has the safety headers, and one that says no has no details in it.

App is the state: what is going on right now, and one method for each thing that the page can ask for. Handler checks
each request before anything else happens. What the page says and shows comes from web_view.py. What is decided, saved
and sent stays in start.py, engine/ and tools/."""
from __future__ import annotations

import contextlib
import hmac
import json
import os
import re
import secrets
import signal
import socket
import socketserver
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import parse_qs, urlsplit

import start
import web_view as view
from engine.settings import load_config
from engine.store import Busy, NotNoted, Store, disk_is_full, why_not
from web_view import Json, Refused, for_page, one_line

PAGE = start.HERE / "ui.html"
MOST_BYTES = 64 * 1024
SHORT = 3.0                     # seconds that one request waits for another that is done soon
BUSY = {"start": "The program is still starting.", "search": "A search is running.",
        "daily": "The daily search is being set up."}
WENT_WRONG = "Something went wrong. Try again. If it happens twice, the black window says more."
KEPT = " Your answers are kept."
NOT_SAVED = " Your new answers are not saved yet. What you typed stays here until you close the program."
OUT_OF_DATE = ("This page showed something old: what is noted about this job was changed in another tab or window. Nothing was "
               "changed now. The list is loaded again, so look at the job once more.")
BROKEN = ("Your settings can't be read. Somebody changed the file by hand, and something in it is not right. Repair "
          "it, or give it another name to start with an empty form. Then load this page again. The file: {}")


class Stopped(BaseException):
    """The user clicked Stop. Not an Exception, because a scan carries on after those."""


class App:
    """The state of the program, and what the page can ask for. `change` guards the state, and wakes up who waits for an
    answer."""

    def __init__(self, data: Path | None = None, client: start.PoliteClient | None = None,
                 open_page: Callable = webbrowser.open, find_ai: Callable = start.LocalModel) -> None:
        self.data, self.open_page, self.find_ai = data, open_page, find_ai
        self.client = client or start.PoliteClient(pace=1.0, sleep=self.nap)
        self.change, self.stopping = threading.Condition(), threading.Event()
        self.talk: view.WebTalk | None = None
        self.worker: threading.Thread | None = None
        self.busy = self.over = False
        self.running, self.doing, self.began = "", "", 0.0
        self.step: list[int] = []
        self.notes: list[str] = []
        self.unsaved: dict[str, str] | None = None         # a form that no search has saved yet
        self.question: Json | None = None
        self.answer: str | None = None
        self.ended: Json = {"id": 0, "what": "", "problem": ""}
        self.ticket, self.session, self.csrf, folder = (secrets.token_urlsafe(32) for _ in range(4))
        self.home = f"/{folder}/"
        self.server = Server(self)

    # ---------- work that takes a while ----------

    def claim(self) -> None:
        """One thing at a time, because two could overwrite each other's settings. Something short is worth a moment of
        waiting: two clicks can come at once."""
        with self.change:
            self.change.wait_for(lambda: not self.busy or self.running or self.over, SHORT)
            if self.busy or self.over:
                raise Refused(409, f"{BUSY.get(self.running, 'One moment.')} Try again when it is done.")
            self.busy = True
            self.stopping.clear()

    def release(self) -> None:
        """Free for the next thing."""
        with self.change:
            self.busy, self.running, self.question = False, "", None
            self.change.notify_all()

    @contextlib.contextmanager
    def alone(self) -> Iterator[None]:
        """For something short that is done before the page gets its answer."""
        self.claim()
        try:
            yield
        finally:
            self.release()

    def work(self, name: str, job: Callable, *args: Any) -> Json:
        """Start something long in the background. The page asks for state() until it is done."""
        self.claim()
        with self.change:
            self.running, self.doing, self.step, self.notes, self.began = name, "", [], [], time.monotonic()
        self.worker = threading.Thread(target=self.do, args=(name, job, *args), daemon=True)
        self.worker.start()
        return {}

    def do(self, name: str, job: Callable, *args: Any) -> None:
        """However the job ends, the page is free again and says what happened."""
        problem, answers, old_page = "It stopped.", KEPT, False
        try:
            job(*args)
            problem = ""
        except Stopped:
            problem = "You stopped it."
        except Exception as e:
            problem, answers = plain_words(e), "" if is_worded(e) else KEPT
            old_page = isinstance(e, Refused) and e.out_of_date         # then the sentence says what happened to the answers
        finally:
            if problem and name == "search" and not old_page:
                problem += NOT_SAVED if self.unsaved else answers
            with self.change:
                self.ended = {"id": self.ended["id"] + 1, "what": name, "problem": problem}
                self.release()

    def ask(self, question: Json) -> str:
        """Show a question on the page and wait. -> what was typed"""
        with self.change:
            self.question = {"id": secrets.token_hex(4), **question, "question": for_page(question["question"]),
                             "help": for_page(question.get("help", ""))}
            self.answer = None
            self.change.wait_for(lambda: self.answer is not None or self.stopping.is_set())
            self.question = None
            if self.stopping.is_set():
                raise Stopped
            return str(self.answer)

    def note(self, text: str = "") -> None:
        """What the program says while it works. It ends with the answers, and the page shows those already."""
        lines = [for_page(line) for line in str(text).splitlines() if line.strip() and "\nSaved in " not in text]
        with self.change:
            self.notes += [line for line in lines if not line.endswith("...")]
            self.doing = next((line for line in lines if line.endswith("...")), self.doing)

    def progress(self, line: str) -> None:
        """One line of a running search. "Opening posting 3 of up to 24: Nurse" also says how far it is."""
        if self.stopping.is_set():
            raise Stopped
        step, colon, name = line.partition(":")
        far = re.search(r"(\d+) of (?:up to )?(\d+)", step)
        with self.change:
            self.doing, self.step = for_page(step) + colon + name, [int(far[1]), int(far[2])] if far else []

    def nap(self, seconds: float) -> None:
        """The wait between two requests to a website. Stop ends it."""
        if self.stopping.wait(seconds):
            raise Stopped

    def end(self, patience: float = 5.0) -> None:
        """The program ends: nothing new begins, and what is running gets a moment to stop. leave() has to come after this."""
        with self.change:
            self.over = True
            self.stop({})
            self.change.wait_for(lambda: not self.busy, patience)

    def leave(self) -> None:
        """The very last step of the program. A search that hangs in a website still has its lock, and the next search would be
        refused for hours. Without the lock it may not go on for a moment, so the program ends right here."""
        if self.busy and self.talk:
            with contextlib.suppress(Exception):
                sys.stdout.flush()
            with contextlib.suppress(Exception):
                self.talk.store.unlock()
            os._exit(0)

    # ---------- the start ----------

    def begin(self) -> None:
        """Get ready in the background, because it may have a question for the page."""
        self.work("start", self.get_ready)

    def get_ready(self) -> None:
        """The folder of the user, and what may have changed since the last time."""
        data = self.data or view.choose_folder(self.ask, self.note)
        self.talk = view.WebTalk(self, Store(data / "scan"))
        cfg = self.settings()
        if cfg and not cfg.get("_unfinished"):
            self.talk.fresh_start()
            self.talk.welcome_back(cfg)

    def ready(self) -> view.WebTalk:
        """The conversation, as soon as the program has its folder."""
        if not self.talk:
            raise Refused(409, BUSY["start"] if self.busy else "The program is not ready. Load this page again.")
        return self.talk

    def settings(self) -> Json | None:
        """The settings as the file has them now: an AI or another window may have changed them."""
        file = self.ready().file
        try:
            cfg = start.in_one_shape(load_config(file)) if file.exists() else {}
        except ValueError:
            raise Refused(409, BROKEN.format(file)) from None
        wrong = start.unreadable(cfg)
        if wrong:
            raise Refused(409, f"{BROKEN.format(file)} What is not right in it: {', '.join(wrong)}")
        return cfg or None

    def saved(self) -> Json:
        """The same, for what makes no sense without them."""
        cfg = self.settings()
        if not cfg:
            raise Refused(409, "First say what you are looking for, under Search.")
        return cfg

    # ---------- what the page shows ----------

    def state(self) -> Json:
        """What is going on. The page asks for it every second while something runs."""
        with self.change:
            return {"running": self.running, "stopping": bool(self.running) and self.stopping.is_set(),
                    "doing": self.doing, "step": self.step, "seconds": int(time.monotonic() - self.began),
                    "notes": self.notes[-12:], "question": self.question, "ended": self.ended, "unsaved": bool(self.unsaved)}

    def preview(self, body: Json) -> Json:
        """What a search with this form looks for. Nothing is saved."""
        return {"lines": view.preview(self.filled(body), self.settings())}

    @staticmethod
    def filled(body: Json) -> dict[str, str]:
        """The form as it came: every field is there, and nothing else."""
        form = body.get("answers")
        if not isinstance(form, dict):
            raise Refused(400, "The form did not arrive. Load the page again.")
        return {key: one_line(form.get(key)) for key in view.KEYS}

    # ---------- what the page can do ----------

    def stop(self, _body: Json) -> Json:
        """End what is running. It stops at its next step."""
        with self.change:
            if self.running:
                self.stopping.set()
                self.change.notify_all()
        return {}

    def reply(self, body: Json) -> Json:
        """The answer to the question that is open."""
        with self.change:
            if not self.question or body.get("id") != self.question["id"] or self.answer is not None:
                raise Refused(409, "This question is answered already.")
            self.answer = one_line(body.get("answer"))
            self.change.notify_all()
        return {}

    def search(self, body: Json) -> Json:
        """Find jobs. A form is saved first. "loaded" is the form as the page got it: the rest is what the person changed. A
        title that the last list offered is added first."""
        form, loaded = self.filled(body) if "answers" in body else None, body.get("loaded")
        if form:
            view.check_form(form)
        elif not self.unsaved:
            self.saved()
        loaded = {key: one_line(typed) for key, typed in loaded.items()} if isinstance(loaded, dict) else {}
        return self.work("search", self.ready().find_jobs, form, loaded, str(body.get("title") or ""))

    @staticmethod
    def list_of(body: Json) -> str:
        """The list that the page shows, by the time it was made. A daily search may have made a newer one meanwhile."""
        run = str(body.get("run"))
        if not re.fullmatch(r"\d{8}-\d{6}", run):
            raise Refused(400, "There is no such list.")
        return run

    def clicked(self, body: Json) -> Json:
        """The job that a click is about: always the one of the list that the page shows."""
        picks = self.talk.numbers(self.list_of(body))
        x = next((x for x in picks.values() if x["id"] == body.get("id")), None)
        if not x:
            raise Refused(409, "The record of this list is gone, so nothing can be noted about its jobs.")
        return x

    def seen(self, body: Json) -> Json:
        """The page shows this list, so its jobs don't come again. Not when the record of one is gone: nobody saw that one."""
        run = self.list_of(body)
        with self.alone():
            self.saved()
            known = {x["id"] for x in self.talk.numbers(run).values()}
            if not known.issuperset(self.talk.store.outbox()["batches"].get(run, [])):
                raise Refused(409, "This list can't be shown whole, so its jobs come again.")
            self.talk.tick_off(run)
        return {}

    def opinion(self, body: Json) -> Json:
        """Good fit, Not for me or I applied. "undo" takes it back. "said" is the opinion that the card shows: when another one is
        noted by now, the person clicked on something old."""
        with self.alone():
            cfg, x = self.saved(), self.clicked(body)
            if self.talk.noted(x) != body.get("said"):
                raise Refused(409, OUT_OF_DATE, out_of_date=True)
            said = self.talk.judge(cfg, x, str(body.get("answer")), one_line(body.get("reason")))
            return {"said": said, "listed": view.is_listed(x, said, view.applications_text(self.talk.store))}

    def question_for_ai(self, body: Json) -> Json:
        """The text of "Copy for AI", for a job of the list or for a LinkedIn link."""
        with self.alone():
            cfg, link = self.saved(), one_line(body.get("link"))
            x = self.clicked(body) if "link" not in body else None
            if not x and ("linkedin.com/" not in link or not start.job_number(link)):
                raise Refused(400, "Paste the link of a job on LinkedIn, like: linkedin.com/jobs/view/1234567890")
            return self.talk.for_ai(cfg, x, link, one_line(body["experience"]) if "experience" in body else None)

    def loosen(self, body: Json) -> Json:
        """"Do that" under an idea of health()."""
        with self.alone():
            return {"jobs": self.talk.follow(self.saved(), body.get("step"))}

    def daily(self, body: Json) -> Json:
        """Switch the daily search on, to another time, or off ("stop"). Off works without settings too."""
        at = str(body.get("at"))
        if at == "stop":
            return self.work("daily", self.ready().no_daily)
        self.saved()
        if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", at):
            raise Refused(400, "Choose a time first.")
        return self.work("daily", self.talk.set_daily, at)


# ---------- the server ----------

def is_worded(e: Exception) -> bool:
    """These come with a sentence for the user."""
    return isinstance(e, (Refused, Busy, NotNoted, ValueError)) and not isinstance(e, UnicodeError)


def plain_words(e: Exception) -> str:
    """What went wrong, for the person. What is no trouble with a file and has no sentence is a mistake in the program, so its
    details go to the window."""
    if is_worded(e):
        return for_page(str(e))
    if isinstance(e, PermissionError) or disk_is_full(e):
        return f"That did not work. {why_not(e)}"
    traceback.print_exception(type(e), e, e.__traceback__)
    return WENT_WRONG


class Server(ThreadingHTTPServer):
    """On this computer only, on a port that is free right now."""
    daemon_threads, allow_reuse_address = True, False
    patience = 20.0         # seconds for a request to arrive and to show the cookie

    def __init__(self, app: App) -> None:
        self.app = app
        self.arriving: dict[Any, float] = {}
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"

    def process_request(self, request: Any, client_address: Any) -> None:
        """A new connection. Nobody knows yet who it is."""
        self.arriving[request] = time.monotonic() + self.patience
        super().process_request(request, client_address)

    def service_actions(self) -> None:
        """Called again and again while the server runs: hang up on who takes too long."""
        for request, until in list(self.arriving.items()):
            if time.monotonic() > until:
                self.arriving.pop(request, None)
                with contextlib.suppress(OSError):
                    request.shutdown(socket.SHUT_RDWR)

    def shutdown_request(self, request: Any) -> None:
        self.arriving.pop(request, None)
        super().shutdown_request(request)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A connection that broke off is nothing to tell the user about."""
        if not isinstance(sys.exc_info()[1], OSError):
            super().handle_error(request, client_address)

    def server_bind(self) -> None:
        """On Windows no other program may share the port. And no name is looked up, which http.server does here."""
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Handler(BaseHTTPRequestHandler):
    """Checks first, then the work. A request that fails a check gets a short sentence, and nothing happens."""
    server: Server
    timeout = 20            # seconds without a single letter
    GET = {"/api/state": App.state, "/api/form": view.form, "/api/jobs": view.newest_list, "/api/health": view.health,
           "/api/applications": view.applications, "/api/privacy": view.privacy}
    POST = {"/api/preview": App.preview, "/api/search": App.search, "/api/stop": App.stop, "/api/reply": App.reply,
            "/api/opinion": App.opinion, "/api/question": App.question_for_ai, "/api/loosen": App.loosen,
            "/api/daily": App.daily, "/api/seen": App.seen}
    END = "/api/end"

    def do_GET(self) -> None:
        self.guarded(self.get)

    def do_POST(self) -> None:
        self.guarded(self.post)

    def guarded(self, action: Callable[[], None]) -> None:
        """Do it, and turn what goes wrong into a short answer. The details stay in the window."""
        try:
            action()
        except Refused as e:
            self.send_problem(e.status, str(e), e.out_of_date)
        except NotNoted as e:
            self.send_problem(500, str(e))
        except OSError as e:                        # the browser is gone, or a file can't be written
            with contextlib.suppress(OSError):
                self.send_problem(500, f"That did not work. {why_not(e)}")
        except Exception as e:
            words = plain_words(e)
            self.send_problem(500 if words == WENT_WRONG else 409, words)

    def get(self) -> None:
        """The page and what it shows."""
        self.check_host()
        app, url = self.server.app, urlsplit(self.path)
        if url.path == "/" and self.first_visit(parse_qs(url.query).get("token", [""])[0]):
            cookie = f"{self.cookie}={app.session}; HttpOnly; SameSite=Strict; Path={app.home}"
            return self.send(302, b"", "text/plain", {"Location": app.home, "Set-Cookie": cookie})
        path = self.checked_path()
        if path in self.GET:
            return self.send_json(self.GET[path](app))
        self.check_path(path == "/", path in self.POST or path == self.END)
        if not app.talk:                            # the first visit, or the start did not work out
            with contextlib.suppress(Refused):
                app.begin()
        nonce = secrets.token_urlsafe(16)
        page = PAGE.read_text(encoding="utf-8").replace("{{nonce}}", nonce).replace("{{csrf}}", app.csrf)
        return self.send(200, page.encode("utf-8"), "text/html; charset=utf-8", nonce=nonce)

    def post(self) -> None:
        """What changes something."""
        length, raw = self.body()
        self.check_host()
        path = self.checked_path()
        self.check_path(path in self.POST or path == self.END, path in self.GET or path == "/")
        body = self.checked_body(length, raw)
        self.send_json(self.POST[path](self.server.app, body) if path != self.END else {})
        if path == self.END:
            self.server.shutdown()

    # ---------- the checks ----------

    @property
    def cookie(self) -> str:
        """The port is in its name, so two running programs don't overwrite each other's cookie."""
        return f"job_search_{self.server.server_port}"

    @staticmethod
    def same(given: str | None, secret: str) -> bool:
        """Compared in a time that tells nothing about the secret."""
        return hmac.compare_digest((given or "").encode("utf-8", "replace"), secret.encode("ascii"))

    @staticmethod
    def check_path(right: bool, other_method: bool) -> None:
        """Only the known addresses."""
        if not right:
            raise Refused(405 if other_method else 404, "There is no such page.")

    def check_host(self) -> None:
        """A website can point its own name at 127.0.0.1, but the browser still sends that name."""
        if self.request_version == "HTTP/0.9" or self.headers.get_all("Host") != [self.server.host]:
            raise Refused(403, "This address is not allowed.")

    def first_visit(self, ticket: str) -> bool:
        """The secret in the address works once."""
        app = self.server.app
        with app.change:
            right = bool(app.ticket) and self.same(ticket, app.ticket)
            app.ticket = "" if right else app.ticket
            return right

    def checked_path(self) -> str:
        """Only the browser that opened the page has the cookie, and knows the folder. -> the address inside it"""
        app = self.server.app
        sent = [part.strip().partition("=") for part in "; ".join(self.headers.get_all("Cookie") or []).split(";")]
        ours = any(name == self.cookie and self.same(value, app.session) for name, _, value in sent)
        if not self.same(self.path[:len(app.home)], app.home) or not ours:
            raise Refused(403, "This address works only once. Go back to the tab with the page, or close the program "
                               "and start it again.")
        self.server.arriving.pop(self.connection, None)         # our own page may take its time
        return self.path[len(app.home) - 1:]

    def body(self) -> tuple[int, bytes]:
        """What came with the request, before any check: Windows cuts a connection with something unread in it, and then a
        "no" gets lost on its way. -> (its length, or -1, and the start of it)"""
        size = self.headers.get("Content-Length") or ""
        length = int(size) if re.fullmatch(r"[0-9]{1,9}", size) else -1
        return length, self.rfile.read(min(length, MOST_BYTES + 1)) if length > 0 else b""

    def checked_body(self, length: int, raw: bytes) -> Json:
        """From our own page, in a form that no other page can send, and not too long."""
        if self.headers.get_all("Origin") != [f"http://{self.server.host}"]:
            raise Refused(403, "This request did not come from the page of the program.")
        if not self.same(self.headers.get("X-CSRF-Token"), self.server.app.csrf):
            raise Refused(403, "This page is from an earlier start of the program. Close this tab.")
        if length > MOST_BYTES:
            raise Refused(413, "That is too much text.")
        kind = self.headers.get("Content-Type")
        if length < 0 or "Transfer-Encoding" in self.headers or kind != "application/json":
            raise Refused(415, "This request has the wrong form.")
        try:
            body = json.loads(raw)
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            raise Refused(400, "This request has the wrong form.")
        return body

    # ---------- the answers ----------

    def send_json(self, value: Json, status: int = 200) -> None:
        self.send(status, json.dumps(value).encode("ascii"), "application/json")

    def send_problem(self, status: int, words: str, out_of_date: bool = False) -> None:
        """For our script as JSON, and for a person who typed an address as a plain sentence. out_of_date: the page loads
        again what it shows."""
        if "/api/" in self.path:
            return self.send_json({"error": words, "out_of_date": out_of_date}, status)
        return self.send(status, words.encode("utf-8"), "text/plain; charset=utf-8")

    def send(self, status: int, body: bytes, kind: str, more: dict[str, str] | None = None, nonce: str = "") -> None:
        """Every answer goes out here, with every safety header. Only our own script and style know the nonce."""
        ours = f"'nonce-{nonce}'" if nonce else "'none'"
        headers = {
            "Content-Type": kind,
            "Content-Length": str(len(body)),
            "Content-Security-Policy": f"default-src 'none'; script-src {ours}; style-src {ours}; img-src data:; "
            "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Opener-Policy": "same-origin",
            "Cross-Origin-Resource-Policy": "same-origin",
            **(more or {})}
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """http.server calls this for what it can't read, and for every method but GET and POST."""
        self.close_connection = True
        self.send(405 if code == 501 else code, b"This request is not allowed.", "text/plain; charset=utf-8")

    def version_string(self) -> str:
        """Without the version of Python."""
        return "job-search-assistant"

    def log_message(self, *_: Any) -> None:
        """Nothing is written down, because the first address holds a secret."""


# ---------- the start and the end ----------

def when_closed(app: App) -> Any:
    """Closing the window stops a search first, like Ctrl+C does. -> what has to be kept while the program runs"""
    if sys.platform != "win32":
        for name in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(name, signal.default_int_handler)
        return None
    import ctypes

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def closing(event: int) -> int:
        if event >= 2:              # the window or the session is closing. Windows waits about five seconds
            app.end(patience=3)
            app.leave()
        return 0
    ctypes.windll.kernel32.SetConsoleCtrlHandler(closing, 1)
    return closing


def run(say: Callable[..., None], app: App | None = None) -> bool:
    """Open the page and stay until the user ends the program. -> False when it can't open: the window has to do."""
    try:
        app = app or App()
    except OSError as e:
        say(f"The page for your browser can't start ({e.strerror}), so it goes on in this window.")
        return False
    address = f"http://{app.server.host}/?token={app.ticket}"
    handler, alone = when_closed(app), threading.Event()

    def open_page() -> None:
        """Beside the server, because some browsers only come back from this when they are closed."""
        with contextlib.suppress(Exception):
            if app.open_page(address):
                return
        if app.ticket:                              # nobody came
            alone.set()
            app.server.shutdown()
    say("The page opens in your browser now. Leave this window open: it is the program.")
    say("To end it, click \"Close the program\" on the page, or close this window.")
    say(f"\nNo page? Copy this address into your browser. It works once:\n{address}")
    threading.Thread(target=open_page, daemon=True).start()
    try:
        app.server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        with contextlib.suppress(KeyboardInterrupt):        # somebody presses Ctrl+C twice, because a website still hangs
            app.end()
        app.server.server_close()
        del handler
    if alone.is_set():
        say("\nYour browser can't be opened from here, so it goes on in this window.")
        return False
    say("\nThe program has ended. You can close this window.")
    app.leave()
    return True
