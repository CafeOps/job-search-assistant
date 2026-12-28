"""The page in the browser: who may talk to it, and that it does the same as the window. A real server on 127.0.0.1, and a pretend internet."""
import contextlib
import datetime as dt
import errno
import faulthandler
import http.client
import io
import json
import re
import signal
import socket
import sys
import threading
import time
import unittest
from unittest import mock

from helpers import Case, Web, card, client, job, posting

import start
import web
import web_view as view

FORM = {"titles": "registered nurse", "place": "Leeds, England, United Kingdom", "miles": "15", "remote": "no", "hours": "part-time", "temporary": "yes",
        "pay": "17.50", "employers": "", "skip_employers": "Acme Agency", "skip_titles": "manager", "skills": "phlebotomy", "warn": "nights", "title_words": ""}
SAFE = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin"}


def click(pick, said=None):
    """What a button on a card sends: the job, the list that the page shows, and the opinion that the card shows."""
    return {"run": pick["run"], "id": pick["id"], "said": {"answer": said, "reason": ""} if said else pick["said"]}


def no_ai(*args, **kwargs):
    raise start.NoAnswer("none here")


class PageCase(Case):
    """A running server, and a browser that does what our page does."""

    def setUp(self):
        super().setUp()
        faulthandler.dump_traceback_later(30, exit=True, file=sys.__stderr__)       # a test that hangs has to fail
        self.addCleanup(faulthandler.cancel_dump_traceback_later)
        for target, name, stand_in in ((start.jobscan, "daily_job", lambda: None), (start.subprocess, "run", self.never)):
            patch = mock.patch.object(target, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.file = self.folder / "scanner-config.json"

    def never(self, command, **_):
        self.fail(f"a real command: {command}")

    def web(self):
        web_ = Web().add("typeaheadType=GEO", [{"id": "1", "displayName": "Leeds, England, United Kingdom"}]).add("search_xml", "<nhsJobs></nhsJobs>")
        web_.add("typeaheadType=COMPANY", [{"id": "9", "displayName": "Leeds Trust"}]).add("companies.csv", "ats,name,slug,url,options\n")
        web_.add("/jobs/search?", card(1, "Staff Nurse", "Leeds Trust", "Leeds, England") + card(2, "Truck Driver", "Haul", "Leeds, England"))
        return web_.add("seeMoreJobPostings", "").add("jobPosting/", posting("<p>We care for patients.</p>", kind="Part-time"))

    def open(self, web_=None, begin=True, data=True):
        """Start the program, and visit its first address."""
        self.app = web.App(self.folder if data else None, client(web_ or self.web()), find_ai=no_ai)
        thread = threading.Thread(target=self.app.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(self.close)
        self.host = self.app.server.host
        self.cookie = f"job_search_{self.app.server.server_port}={self.app.session}"
        if begin:
            self.app.begin()
            if data:
                self.done()

    def close(self):
        self.app.end()
        self.app.server.shutdown()
        self.app.server.server_close()

    def ask(self, method, path, body=None, raw=None, home=None, **headers):
        """-> (status, headers, text). A header given as None is left out. path: inside the secret folder, or home="" for the address as it is."""
        path = (self.app.home[:-1] if home is None else home) + path
        usual = {"Host": self.host, "Cookie": self.cookie}
        if method == "POST":
            raw = json.dumps(body if body is not None else {}).encode() if raw is None else raw
            usual.update({"Origin": f"http://{self.host}", "X-CSRF-Token": self.app.csrf, "Content-Type": "application/json", "Content-Length": str(len(raw))})
        usual.update({name.replace("_", "-"): value for name, value in headers.items()})
        connection = http.client.HTTPConnection("127.0.0.1", self.app.server.server_port, timeout=5)
        with contextlib.closing(connection):
            connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for name, value in usual.items():
                if value is not None:
                    connection.putheader(name, value)
            connection.endheaders(raw)
            answer = connection.getresponse()
            return answer.status, answer.headers, answer.read().decode("utf-8")

    def get(self, path):
        status, _, text = self.ask("GET", path)
        self.assertEqual(status, 200, text)
        return json.loads(text)

    def post(self, path, want=200, **body):
        status, _, text = self.ask("POST", path, body)
        self.assertEqual(status, want, text)
        return json.loads(text)

    def until(self, right):
        """The state, as soon as it is right."""
        for _ in range(400):
            state = self.get("/api/state")
            if right(state):
                return state
            time.sleep(0.01)
        self.fail(f"it never came: {state}")

    def done(self):
        return self.until(lambda state: not state["running"])

    def answer(self, words):
        """Answer the question that is open now. -> the question"""
        question = self.until(lambda state: state["question"])["question"]
        self.post("/api/reply", id=question["id"], answer=words)
        self.until(lambda state: (state["question"] or {}).get("id") != question["id"])
        return question

    def search(self, **changed):
        self.post("/api/search", answers={**FORM, **changed})
        return self.done()

    def cfg(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def put(self, *jobs, when=None):
        """A list with these jobs, as if a scan had just found them."""
        cfg = start.make_settings({**FORM, "country": "United Kingdom", "hours": "both"})
        self.file.write_text(json.dumps(cfg), encoding="utf-8")
        self.store = start.Store(self.folder / "scan")
        body = self.scan(jobs, start.Settings(cfg), now=when or dt.datetime.now(dt.timezone.utc))[0]
        self.open()
        return body


class WhoMayTalkToIt(PageCase):
    def setUp(self):
        super().setUp()
        self.open()

    def refused(self, status, method, path, **options):
        got, headers, text = self.ask(method, path, **options)
        self.assertEqual(got, status, f"{method} {path} {options}: {text}")
        self.assertEqual({name: headers[name] for name in SAFE}, SAFE)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertNotIn(self.app.csrf, text)
        self.assertNotIn(str(self.folder), text)
        self.assertNotIn("Traceback", text)

    def test_only_this_computer_can_reach_it(self):
        self.assertEqual(self.app.server.server_address[0], "127.0.0.1")
        self.assertFalse(self.app.server.allow_reuse_address)

    def test_another_name_for_this_address(self):
        port = self.app.server.server_port
        for host in (f"localhost:{port}", f"evil.example:{port}", "127.0.0.1", f"127.0.0.1:{port + 1}", f"127.0.0.1.evil.example:{port}", "", None):
            self.refused(403, "GET", "/", Host=host)
            self.refused(403, "GET", "/api/state", Host=host)
            self.refused(403, "GET", f"/?token={self.app.ticket}", home="", Host=host)
            self.refused(403, "POST", "/api/stop", Host=host)
        self.assertTrue(self.app.ticket)            # and it still works for the user

    def test_a_no_arrives_also_when_the_text_comes_after_the_headers(self):
        """The program has to read the text first. When it says no and hangs up before that, the answer gets lost."""
        for host in ("evil.example", self.host):            # the second one has no cookie
            with self.subTest(host), socket.create_connection(("127.0.0.1", self.app.server.server_port), 5) as s:
                s.sendall(f"POST /api/stop HTTP/1.1\r\nHost: {host}\r\nContent-Length: 2\r\n\r\n".encode())
                time.sleep(0.05)
                s.sendall(b"{}")
                time.sleep(0.05)
                self.assertIn(b" 403 ", s.recv(4096))

    def test_without_the_right_cookie(self):
        name = self.cookie.partition("=")[0]
        for cookie in (None, "", f"{name}=", f"{name}=wrong", f"other={self.app.session}", f"{name}={self.app.session}x", f"{name}=\u00e9"):
            self.refused(403, "GET", "/", Cookie=cookie)
            self.refused(403, "GET", "/api/jobs", Cookie=cookie)
            self.refused(403, "POST", "/api/stop", Cookie=cookie)
        self.assertEqual(self.ask("GET", "/", Cookie=f"theme=dark; {self.cookie}; x=1")[0], 200)

    def test_the_cookie_alone_is_not_enough(self):
        """Browsers send the cookies of 127.0.0.1 to every port of it, so another program could learn it."""
        for path in ("/", "/api/state", "/api/jobs"):
            self.refused(403, "GET", path, home="")
            self.refused(403, "GET", path, home="/" + "x" * (len(self.app.home) - 2))
        self.refused(403, "POST", "/api/stop", home="")
        self.assertGreater(len(self.app.home), 40)
        self.assertNotIn(self.app.home.strip("/"), self.ask("GET", "/")[2])

    def test_the_first_address_works_once(self):
        first = f"/?token={self.app.ticket}"
        self.refused(403, "GET", "/?token=wrong", home="", Cookie=None)
        status, headers, text = self.ask("GET", first, home="", Cookie=None)
        self.assertEqual((status, headers["Location"], text), (302, self.app.home, ""))
        self.assertEqual(headers["Set-Cookie"], f"{self.cookie}; HttpOnly; SameSite=Strict; Path={self.app.home}")
        self.refused(403, "GET", first, home="", Cookie=None)
        self.refused(403, "GET", first, home="")
        self.refused(403, "GET", "/?token=", home="", Cookie=None)

    def test_a_request_that_did_not_come_from_our_page(self):
        good = {"answers": FORM}
        for headers in ({"X_CSRF_Token": None}, {"X_CSRF_Token": "wrong"}, {"Origin": None}, {"Origin": "null"}, {"Origin": "http://evil.example"},
                        {"Origin": f"https://{self.host}"}, {"Origin": f"http://localhost:{self.app.server.server_port}"}):
            self.refused(403, "POST", "/api/search", body=good, **headers)
        for kind in (None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data", "application/json; charset=x"):
            self.refused(415, "POST", "/api/search", body=good, Content_Type=kind)
        self.refused(413, "POST", "/api/search", body={"answers": {**FORM, "titles": "x" * 70000}})
        for raw in (b"", b"[]", b"1", b"{", b"\xff", b"[" * 60000):
            self.refused(400, "POST", "/api/search", raw=raw)
        for size in (None, "-1", "x", "1e3"):
            self.refused(415, "POST", "/api/search", body=good, Content_Length=size)
        self.assertEqual((self.get("/api/state")["ended"]["id"], self.file.exists()), (1, False))         # nothing ran but the start

    def test_only_known_addresses_and_methods(self):
        for path in ("/ui.html", "/../start.py", "/%2e%2e/start.py", "/api", "/api/state/", "/api/state?x=1", "/?x=1"):
            self.refused(404, "GET", path)
            self.refused(404, "POST", path)
        self.refused(403, "GET", "http://evil.example/", home="")
        self.refused(405, "GET", "/api/search")
        self.refused(405, "GET", "/api/end")
        self.refused(405, "POST", "/api/jobs")
        self.refused(405, "POST", "/")
        for method in ("PUT", "DELETE", "OPTIONS", "PATCH", "TRACE", "CONNECT"):
            self.refused(405, method, "/api/state")
        self.assertIsNone(self.ask("GET", "/api/state", Origin="http://evil.example")[1]["Access-Control-Allow-Origin"])

    def test_a_mistake_in_the_program_shows_no_details(self):
        with mock.patch.object(web.Handler, "GET", {"/api/state": lambda app: 1 / 0}), mock.patch.object(web.traceback, "print_exception"):
            self.refused(500, "GET", "/api/state")
        with mock.patch.object(web.Handler, "GET", {"/api/state": lambda app: "\ud800".encode()}), mock.patch.object(web.traceback, "print_exception"):
            status, _, text = self.ask("GET", "/api/state")
        self.assertEqual((status, json.loads(text)["error"]), (500, web.WENT_WRONG))

    def raw(self, words):
        """Send exactly this. -> the whole answer"""
        with contextlib.closing(socket.create_connection(("127.0.0.1", self.app.server.server_port), timeout=5)) as line:
            line.sendall(words)
            out = b""
            with contextlib.suppress(ConnectionError):
                while True:
                    more = line.recv(4096)
                    if not more:
                        return out
                    out += more
            return out

    def test_a_request_that_is_none(self):
        with mock.patch.object(web.traceback, "print_exception") as printed:
            self.assertIn(b"not allowed", self.raw(b"GET /x\r\n\r\n"))
        self.assertFalse(printed.called)

    def test_who_takes_too_long_is_hung_up_on(self):
        self.app.server.patience = 0.1
        began = time.monotonic()
        self.assertEqual(self.raw(b"GET / HTTP/1.1\r\nHost: "), b"")
        self.assertLess(time.monotonic() - began, 2)
        with mock.patch.object(web.Handler, "GET", {"/api/state": lambda app: time.sleep(0.3) or {}}):      # but our own page may take its time
            self.assertEqual(self.ask("GET", "/api/state")[0], 200)
        self.assertEqual(self.app.server.arriving, {})

    def test_a_broken_connection_is_no_news(self):
        told = []
        with mock.patch.object(web.ThreadingHTTPServer, "handle_error", lambda *_: told.append(type(sys.exc_info()[1]))):
            for error in (ConnectionResetError(), KeyError()):
                try:
                    raise error
                except (OSError, KeyError):
                    self.app.server.handle_error(None, None)
        self.assertEqual(told, [KeyError])                                      # a mistake of ours is news

    @unittest.skipUnless(hasattr(socket, "SO_EXCLUSIVEADDRUSE"), "only Windows lets two programs share a port")
    def test_no_other_program_can_share_the_port(self):
        self.assertTrue(self.app.server.socket.getsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE))

    def test_the_page_itself(self):
        one, two = (self.ask("GET", "/") for _ in range(2))
        nonce = [re.search(r"script-src 'nonce-([\w-]+)'", headers["Content-Security-Policy"])[1] for _, headers, _ in (one, two)]
        self.assertNotEqual(*nonce)
        text = one[2]
        self.assertEqual({name: one[1][name] for name in SAFE}, SAFE)
        self.assertEqual(re.findall(r"<(?:script|style)\b[^>]*>", text), [f'<style nonce="{nonce[0]}">', f'<script nonce="{nonce[0]}">'])
        self.assertIn(self.app.csrf, text)
        self.assertNotIn("{{", text)
        self.assertNotIn(self.app.session, text)

    def test_what_the_page_never_does(self):
        text = web.PAGE.read_text(encoding="utf-8")
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "createContextualFragment", "DOMParser", "srcdoc", "setTimeout(\"", "setTimeout('",
                    "setTimeout(`", "localStorage", "\u2014"):
            self.assertNotIn(bad, text)
        self.assertEqual(re.findall(r"https?://[^/\s]", text), [])                                  # no outside address
        self.assertEqual(re.findall(r"<[^>]*\s(?:on\w+|style)\s*=", text), [])                      # the nonce doesn't cover those

    def test_what_the_page_always_does(self):
        """The lines of the page that keep somebody safe, or that the server counts on."""
        text = web.PAGE.read_text(encoding="utf-8")
        for good in ('"X-CSRF-Token": CSRF', 'if (!/^https?:\\/\\//i.test(address || "")) return document.createTextNode(words);',
                     'rel: "noopener noreferrer"', 'target: "_blank"',
                     '{run: job.run, id: job.id, said: job.said, answer, reason}', '{run: job.run, id: job.id}',
                     'value.replace(TURNING, "")', r"/[\u202a-\u202e\u2066-\u2069]/g", 'send("api/reply", {id: question.id, answer})', '{role: "status"}',
                     "if (JSON.stringify(readForm()) !== JSON.stringify(answers)) return;", 'now.title_words = ""',
                     'await call("api/seen", {run}, true)', '{answers: form, loaded: answers}', 'document.visibilityState === "visible"',
                     'document.addEventListener("visibilitychange", tellShown);', "if (result.out_of_date) LOADERS[currentTab()]();",
                     '$("closing-unsaved").hidden = !notSaved();', 'onScreen = found.lost ? "" : found.run || "";',
                     "await new Promise((drawn) => requestAnimationFrame(() => requestAnimationFrame(drawn)));"):
            self.assertIn(good, text)
        self.assertEqual(text.count(".href"), 0)                            # link() is the only way to a link
        self.assertEqual(text.count("href:"), 1)
        used = set(re.findall(r'"(api/\w+)"', text))
        self.assertEqual({f"/{path}" for path in used}, {*web.Handler.GET, *web.Handler.POST, web.Handler.END})
        self.assertEqual(re.findall(r'["`]/api', text), [])                 # the page lives in a folder


class TheSameAsTheWindow(PageCase):
    def typed(self, *answers):
        """What the window makes of typed answers. -> the settings"""
        answers, folder = list(answers), self.folder / "window"
        talk = start.Talk(start.Store(folder / "scan"), client(self.web()), ask=lambda prompt: answers.pop(0), say=lambda line="": None, find_ai=no_ai)
        cfg = talk.setup(folder / "scanner-config.json")
        self.assertEqual(answers, [])
        return cfg

    def test_the_form_makes_the_settings_that_typed_answers_make(self):
        window = self.typed("registered nurse", "", "Leeds, England, United Kingdom", "15", "no", "part-time", "yes", "17.50", "", "Acme Agency", "manager", "phlebotomy", "nights")
        self.open()
        self.assertEqual(self.search()["ended"]["problem"], "")
        self.assertEqual(self.cfg(), window)

    def test_empty_fields_are_the_same_as_enter(self):
        window = self.typed("cook", "", "Leeds, England, United Kingdom", *[""] * 10)
        self.open()
        self.search(**{**dict.fromkeys(FORM, ""), "titles": "cook", "place": "Leeds, England, United Kingdom", "remote": "no", "hours": "both", "temporary": "yes"})
        self.assertEqual({k: v for k, v in self.cfg().items() if k != "_answers"}, {k: v for k, v in window.items() if k != "_answers"})

    def test_a_question_that_is_left_reaches_the_page_and_back(self):
        self.open()
        self.post("/api/search", answers={**FORM, "place": "Leeds", "pay": "480"})
        self.assertIn("A search is running", self.post("/api/search", 409, answers=FORM)["error"])
        place = self.answer("yes")
        self.assertEqual((place["question"], place["yes_no"]), ("Is this the place: Leeds, England, United Kingdom?", True))
        self.assertIn("already", self.post("/api/reply", 409, id=place["id"], answer="no")["error"])
        self.assertEqual(self.answer("")["usual"], "week")              # empty: the usual answer
        self.assertEqual(self.done()["ended"]["problem"], "")
        self.assertEqual((self.cfg()["_answers"]["place"], self.cfg()["_answers"]["pay"]), ("Leeds, England, United Kingdom", "480 a week"))

    def test_the_names_of_employers_can_be_clicked(self):
        self.open(self.web().add("companies.csv", "ats,name,slug,url,options\nlever,Leeds Zoo,lz,https://jobs.lever.co/lz,\nlever,Leeds Schools,ls,https://jobs.lever.co/ls,\n").add("postings/", []))
        self.post("/api/search", answers={**FORM, "employers": "Leeds"})
        question = self.answer("2")
        self.assertEqual((question["names"], question["several"]), (["Leeds Zoo", "Leeds Schools"], True))
        state = self.done()
        self.assertEqual(self.cfg()["_answers"]["employers"], "Leeds Schools")
        self.assertIn("Leeds Schools: 0 openings on its own job site", state["notes"])
        self.assertNotIn("Saved in", " ".join(state["notes"]))
        self.assertEqual(self.get("/api/form")["answers"], {**FORM, "employers": "Leeds Schools", "title_words": ", ".join(self.cfg()["wanted_titles"])})

    def test_the_same_answers_again_ask_nobody(self):
        web_ = self.web()
        self.open(web_)
        self.search()
        asked = len(web_.asked)
        self.post("/api/search", answers=self.get("/api/form")["answers"])
        self.done()
        self.assertFalse([url for url in web_.asked[asked:] if "typeahead" in url or "companies.csv" in url])

    def test_an_emptied_field_is_empty(self):
        self.open()
        self.search()
        self.search(skills="", skip_employers="", miles="")
        cfg = self.cfg()
        self.assertEqual((cfg["skills"], cfg["exclude_companies"], cfg["linkedin"]["searches"][0]["distance"]), ([], [], 25))

    def test_the_preview_saves_nothing(self):
        self.open()
        lines = self.post("/api/preview", answers=FORM)["lines"]
        self.assertIn("Pay: at least \u00a317.50 an hour. Jobs that don't say their pay are shown too", lines)
        self.assertIn("Where: Leeds, England, United Kingdom, up to 15 miles", lines)
        self.assertIn("up to 40 km", " ".join(self.post("/api/preview", answers={**FORM, "place": "Ottawa, Ontario, Canada", "miles": ""})["lines"]))
        unsure = self.post("/api/preview", answers={**FORM, "place": "Smallville"})["lines"]
        self.assertIn("Where: Smallville. It will ask you which place that is", unsure)
        self.assertNotIn("Pay:", " ".join(unsure))                              # in which money?
        self.assertEqual(self.post("/api/preview", answers={**FORM, "place": ""}), {"lines": []})
        self.assertFalse(self.file.exists())
        for wrong in ({}, {"answers": []}, {"answers": {"titles": "nurse"}}):
            self.post("/api/search", 400, **wrong) if "answers" in wrong else self.post("/api/search", 409)

    def test_the_ready_made_examples_fill_the_form(self):
        self.open()
        examples = {x["name"]: x["answers"] for x in self.get("/api/form")["examples"]}
        self.assertEqual(len(examples), 14)
        for name in ("Nurse, England", "IT support and systems, United States", "Software and data, remote", "Student and first job"):
            self.assertIn(name, examples)
        nurse = examples["Nurse, England"]
        self.assertEqual((nurse["titles"], set(nurse)), ("staff nurse, registered nurse, community nurse", {"titles", "title_words", "skip_titles", "skills", "warn"}))
        for name, answers in examples.items():                                  # an answer about something else stays as it is in the form
            self.assertFalse({"place", "miles", "pay", "employers", "skip_employers"} & set(answers), name)
            self.assertNotIn("", answers.values())
            self.assertTrue(self.post("/api/preview", answers={**answers, "place": "Cork, Ireland"})["lines"], name)

    def test_settings_that_an_ai_wrote(self):
        self.file.write_text(json.dumps({"keywords": ["cook"], "wanted_titles": ["cook", "chef"], "linkedin": {"searches": [{"location": "Cork, Ireland", "distance": 10}]}, "email": {"mode": "none"}}), encoding="utf-8")
        self.open()
        form = self.get("/api/form")
        self.assertEqual((form["saved"], form["answers"]["titles"], form["answers"]["miles"], form["answers"]["title_words"]), (True, "cook", "10", "cook, chef"))

    def test_broken_settings_are_not_taken_for_new_ones(self):
        self.file.write_text("{", encoding="utf-8")
        self.open()
        for said in (self.get("/api/state")["ended"]["problem"], self.post("/api/search", 200, answers=FORM) or self.done()["ended"]["problem"]):
            self.assertIn("Your settings can't be read.", said)
            self.assertNotIn("JSON", said)
        self.assertEqual(self.ask("GET", "/api/form")[0], 409)
        self.assertEqual(self.file.read_text(encoding="utf-8"), "{")

    def test_the_first_question_is_about_the_folder(self):
        chosen = []
        with mock.patch.object(start.paths, "is_chosen", lambda: False), mock.patch.object(start.paths, "data_dir", lambda: self.folder / "none"), \
                mock.patch.object(start.paths, "set_data_dir", lambda path: chosen.append(path) or path):
            self.open(data=False)
            self.post("/api/search", 409, answers=FORM)
            self.assertEqual(self.answer(str(start.HERE))["usual"], str(start.usual_folder()))
            self.assertIn("Not inside this kit", self.answer(str(self.folder / "mine"))["help"])
            self.done()
        self.assertEqual([path.name for path in chosen], ["mine"])
        self.assertFalse(self.get("/api/form")["saved"])

    def test_a_folder_that_can_not_be_made(self):
        tried = []

        def make(path):
            tried.append(path.name)
            if len(tried) == 1:
                raise FileNotFoundError(3, "no such drive")
            return path
        with mock.patch.object(start.paths, "is_chosen", lambda: False), mock.patch.object(start.paths, "data_dir", lambda: self.folder / "none"), \
                mock.patch.object(start.paths, "set_data_dir", make):
            self.open(data=False)
            self.answer(str(self.folder / "lost"))
            self.assertEqual(self.answer(str(self.folder / "mine"))["help"], "That folder can't be made. Is its drive there? Choose another one.")
            self.assertEqual(self.done()["ended"]["problem"], "")
        self.assertEqual(tried, ["lost", "mine"])

    def test_loading_the_page_starts_what_did_not_start(self):
        self.open(begin=False)
        self.assertIn("Load this page again", json.loads(self.ask("GET", "/api/form")[2])["error"])
        self.assertEqual(self.ask("GET", "/")[0], 200)
        self.done()
        self.assertFalse(self.get("/api/form")["saved"])
        self.ask("GET", "/")
        self.assertEqual(self.get("/api/state")["ended"]["id"], 1)               # once is enough

    def test_the_start_asks_what_the_window_asks(self):
        self.file.write_text(json.dumps(start.make_settings(FORM)), encoding="utf-8")
        (self.folder / "old").mkdir()
        (self.folder / "old" / "jobscan.py").write_text("", encoding="utf-8")
        with mock.patch.object(start.jobscan, "daily_job", lambda: {"at": "07:00", "folder": self.folder / "old", "mail": "", "data": ""}):
            self.open(begin=False)
            self.app.begin()
            self.assertIn("Shall it start this one?", self.answer("no")["question"])
            self.assertEqual(self.done()["notes"], ["It stays as it is. You can change it under Daily & privacy."])

    def test_stop_at_a_question_keeps_what_was_typed(self):
        self.open()
        typed = {**FORM, "place": "Leeds", "warn": "nights,   weekends"}
        self.post("/api/search", answers=typed)
        self.until(lambda state: state["question"])
        self.post("/api/stop")
        self.assertEqual(self.done()["ended"]["problem"],
                         "You stopped it. Your new answers are not saved yet. What you typed stays here until you close the program.")
        self.assertFalse(self.file.exists())
        form = self.get("/api/form")
        self.assertEqual((form["answers"], form["unfinished"], form["saved"]), ({**typed, "warn": "nights, weekends"}, True, False))
        self.post("/api/search")                                                # "Look for new jobs" goes on with them
        self.answer("yes")
        self.assertEqual(self.done()["ended"]["problem"], "")
        form = self.get("/api/form")
        self.assertEqual((form["answers"]["place"], form["unfinished"]), ("Leeds, England, United Kingdom", False))
        self.post("/api/search", answers={**form["answers"], "place": "Leeds"})     # the same place again changes nothing
        self.answer("yes")
        self.done()
        self.assertEqual(self.get("/api/form"), form)

    def test_a_setup_that_was_stopped_is_finished_first(self):
        self.open(self.web().add("companies.csv", "ats,name,slug,url,options\nlever,Leeds Zoo,lz,https://jobs.lever.co/lz,\n").add("postings/", []))
        self.search()
        self.post("/api/search", answers={**self.get("/api/form")["answers"], "employers": "Leeds"})
        self.until(lambda state: state["question"])
        self.post("/api/stop")
        self.done()
        form = self.get("/api/form")
        self.assertEqual((form["unfinished"], form["answers"]["employers"]), (True, "Leeds"))
        self.post("/api/search")
        self.assertEqual(self.answer("1")["names"], ["Leeds Zoo"])
        self.done()
        self.assertEqual(([x["slug"] for x in self.cfg()["watchlist"]], self.get("/api/form")["unfinished"]), (["lz"], False))

    def test_a_long_list_stays_whole(self):
        self.open()
        many = ", ".join(f"Staffing Partner Number {n}" for n in range(200))
        self.search(skip_employers=many)
        self.assertEqual(len(self.cfg()["exclude_companies"]), 200)
        before = self.cfg()
        self.post("/api/search", answers=self.get("/api/form")["answers"])
        self.done()
        self.assertEqual(self.cfg(), before)

    def test_emptied_title_words_are_found_anew(self):
        self.open()
        self.search(title_words="nurse, carer, porter")
        self.assertEqual(self.cfg()["wanted_titles"], ["nurse", "carer", "porter"])
        preview = self.post("/api/preview", answers=FORM)["lines"][0]
        self.search(title_words="")
        self.assertEqual(preview, f"It looks for titles with: {', '.join(self.cfg()['wanted_titles'])}")
        self.assertNotIn("porter", self.cfg()["wanted_titles"])

    def test_typed_words_can_always_be_saved(self):
        self.assertEqual(view.one_line(" registered \n nurse \ud800 "), "registered nurse ?")
        self.assertEqual(view.one_line(None), "")

    def test_the_words_of_the_window_are_still_in_use(self):
        source = "".join(file.read_text(encoding="utf-8") for file in (start.HERE / "start.py", *sorted((start.HERE / "engine").glob("*.py"))))
        for words in view.WINDOW_WORDS:
            self.assertIn(words, source)
        for line, want in (("LinkedIn: 6 full postings could not be read (LinkedIn refused it (HTTP 429)). They are listed", "LinkedIn: 6 ads could not be read (LinkedIn refused it). They are listed"),
                           ("Another scan is running (lock file C:\\Job Hunt (1)\\run.lock). Try again later.", "Another search is running. Try again later."),
                           ("5 already sent", "5 shown to you before"), ("2 location", "2 too far away"), ("TO DO (2027-02-10)", "TO DO"),
                           ("1 applications sent, 0 led to a call or interview.", "1 application sent, 0 led to a call or interview."),
                           ("From linkedin: 1 sent, 0 answered", "From LinkedIn: 1 sent, 0 answered"),
                           ("The first review comes at 15 applications.", "After 15 applications it says here if something should change."),
                           ("Acme: find out whether it really went out (docs/07).", "Acme: find out whether it really went out.")):
            self.assertEqual(view.for_page(line), want)
        self.assertEqual((view.readable("on 2027-02-01"), view.readable("2027-02-31"), view.with_signs("30.00 GBP or 5 CAD")), ("on 1 February 2027", "2027-02-31", "\u00a330.00 or 5 CAD"))
        for question in (view.AT, view.EXPERIENCE):
            self.assertIn(f'self.one("{question}"', source)


class Jobs(PageCase):
    BAD = "<img src=x onerror=alert(1)>"

    def test_a_search_from_start_to_finish(self):
        self.open()
        self.assertEqual(self.get("/api/jobs"), {"day": "", "picks": [], "saved": False})
        state = self.search()
        self.assertEqual((state["ended"]["what"], state["ended"]["problem"]), ("search", ""))
        found = self.get("/api/jobs")
        self.assertEqual((found["checked"], found["from_before"], [x["title"] for x in found["picks"]]), ("2", False, ["Staff Nurse"]))
        pick = found["picks"][0]
        self.assertEqual((pick["company"], pick["link"], dict(pick["facts"])["Where"]), ("Leeds Trust", "https://www.linkedin.com/jobs/view/1/", "Leeds, England"))
        self.assertIn("none found in the ad", dict(pick["facts"])["Pay"])
        self.assertIn("title not on your list", found["left_out"])
        self.assertEqual(found["seen"], "")
        for words in ("source:", "level:", "Associate"):
            self.assertNotIn(words, str(pick["facts"]))
        self.assertEqual(dict(pick["facts"])["Posted"].split(" (")[0], "10 February 2027")
        self.assertEqual(len(self.app.talk.store.outbox()["jobs"]), 1)          # nobody has seen it yet
        self.post("/api/seen", 400, run="x")
        for _ in range(2):
            self.post("/api/seen", run=found["run"])
        self.assertEqual(self.app.talk.store.outbox()["jobs"], [])              # it was shown, so it doesn't come back
        self.assertFalse(self.app.talk.store.lock_file.exists())
        time.sleep(1.01)                                                        # a list is named after its second
        self.post("/api/search")                                                # again, and nothing is new
        self.done()
        again = self.get("/api/jobs")
        self.assertEqual((again["from_before"], [x["title"] for x in again["picks"]]), (True, ["Staff Nurse"]))
        self.assertEqual((again["seen"], "already" in again["left_out"]), ("1", False))          # "1 left out because you saw it before"

    def test_words_of_strangers_stay_words(self):
        body = self.put(job(title="Nurse", company="Acme " + self.BAD, location="Leeds, England", desc=f"Care. {self.BAD}", jid="1"),
                        job(title="Nurse &lt;img src=x onerror=alert(1)&gt;", company="Beta", location="Leeds, England", desc="Care.", jid="2"),
                        *(dict(job(title=f"Nurse {n}", company="Gamma", location="Leeds, England", desc="Care.", jid=str(n)), link=link)
                          for n, link in enumerate(("javascript:alert(1)", "file:///c:/x", "http://127.0.0.1:8080/", "http://192.168.0.1/", "data:text/html,x", "https://ok.example.com/1"), 3)),
                        job(title="Ward Helper): http://127.0.0.1/", company="Delta", location="Leeds, England", desc="Phlebotomy on the ward.", jid="9"))
        self.assertIn("Nurse", body)
        status, headers, text = self.ask("GET", "/api/jobs")
        found = json.loads(text)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(len(found["picks"]), 8)
        self.assertIn(f"Nurse {self.BAD}", [x["title"] for x in found["picks"]])                   # as text, and the page keeps it text
        links = {x["title"]: x["link"] for x in found["picks"]}
        self.assertEqual([links[f"Nurse {n}"] for n in range(3, 9)], [""] * 5 + ["https://ok.example.com/1"])
        for part in found["more"]:
            for line in part["jobs"]:
                self.assertRegex(line["link"], r"^(https://jobs\.example\.com/.*)?$")

    def test_a_title_can_not_bring_its_own_link(self):
        """The link of a folded job is the one of the job, whatever its title says."""
        title = "Nurse (Nights): https://evil.example/apply"
        self.put(job(title=title, company="Acme", location="Leeds, England", desc="Care. \u00a316.50 per hour.", jid="1"),
                 job(title=title, company="Beta): https://evil.example/b", location="Leeds, England", desc="Care. \u00a316.40 per hour.", jid="2"),
                 dict(job(title=title, company="Gamma", location="Leeds, England", desc="Care. \u00a316.60 per hour.", jid="3"), link=""),
                 *(job(title=f"Nurse {n}: http://evil.example/{n}", company=f"Trust {n}", location="Leeds, England", desc=f"Care {n}.", jid=str(n)) for n in range(10, 45)))
        more = {part["head"]: part["jobs"] for part in self.get("/api/jobs")["more"]}
        self.assertEqual(set(more), {"Just missed", "Also a match"})
        links = {x["text"]: x["link"] for x in more["Just missed"]}
        self.assertEqual(links, {f"{title} - Acme (Leeds, England): it pays less than you asked for: \u00a334,320 a year (listed as \u00a316.50 per hour)": "https://jobs.example.com/greenhouse/1",
                                 f"{title} - Beta): https://evil.example/b (Leeds, England): it pays less than you asked for: \u00a334,112 a year (listed as \u00a316.40 per hour)": "https://jobs.example.com/greenhouse/2",
                                 f"{title} - Gamma (Leeds, England): it pays less than you asked for: \u00a334,528 a year (listed as \u00a316.60 per hour)": ""})
        waiting = [x for x in more["Also a match"] if not x["text"].startswith("...and")]
        self.assertTrue(waiting)
        for x in waiting:
            self.assertRegex(x["link"], r"^https://jobs\.example\.com/greenhouse/\d+$")
        self.assertEqual(view.read_digest("JUST MISSED (x):\n- Nurse - Acme (Leeds): https://evil.example/", {})["more"][0]["jobs"],
                         [{"text": "Nurse - Acme (Leeds): https://evil.example/", "link": ""}])             # a job that nobody knows

    def test_a_card_warns_when_the_ad_wants_money(self):
        self.put(job(title="Ward Nurse", company="Asks", location="Leeds, England", desc="Care. You pay \u00a335 for your DBS check.", jid="1"),
                 job(title="Day Nurse", company="Honest", location="Leeds, England", desc="Care. We pay for your DBS check.", jid="2"))
        honest, asks = self.get("/api/jobs")["picks"]
        self.assertEqual((honest["flags"], asks["flags"]), ([], ["This ad asks you for money. Don't pay to get a job. Ask first what it is for."]))
        self.assertNotIn("35", dict(asks["facts"])["Pay"])
        for file in self.app.talk.store.out.glob("2*.json"):                    # a month later the details are gone, and the warning stays
            file.unlink()
        self.assertEqual(self.get("/api/jobs")["picks"][1]["flags"], asks["flags"])

    def test_which_links_can_be_clicked(self):
        for link in ("https://jobs.example.com/1?x=a@b", "https://jobs.homecorp.example/1", "https://notfritz.box/1",
                     "http://xn--bcher-kva.example/1", "https://b\u00fccher.example/1", "https://jobs.example.com:8443/1"):
            self.assertEqual(view.address({"link": link}), link)
        for link in ("http://local\u00adhost:8080/x", "http://local\u200bhost/x", "http://127.0.0.1\u2060/x", "http://192.168.0\u00ad.1/x", "http://local%C2%ADhost/x", "http://router/", "http://printer.local/",
                     "http://nas.lan/", "http://localhost.localdomain/", "http://router.localdomain/", "http://server.corp/", "http://fritz.box/",
                     "http://nas.fritz.box/", "http://nas.home/", "http://nas.%4Can/", "http://nas.\uff4can/", "https://bank.example@evil.example/",
                     "http://127.1/", "ftp://a.example.com/", "http://[::1]/", "http://[", "", "https://"):
            self.assertEqual(view.address({"link": link}), "", link)
        self.assertEqual(view.address({"link": "https://a.example.com/", "no_link": True}), "")

    def test_an_address_that_the_program_refused_is_not_clicked_either(self):
        self.put(dict(job(title="Nurse", company="Acme", location="Leeds, England", desc="Care."), no_link=True))
        pick = self.get("/api/jobs")["picks"][0]
        self.assertEqual((pick["link"], pick["flags"]), ("", ["No link: the ad's address is not a public web page."]))

    def test_the_sites_refuse_to_open_the_ads(self):
        self.open(self.web().add("jobPosting/", "", 429))
        self.search()
        found = self.get("/api/jobs")
        self.assertEqual((found["picks"], [part["head"] for part in found["more"]]), ([], ["Could not check"]))
        self.assertIn("could not be read", found["problems"][0])
        self.assertNotRegex(str([found["problems"], found["more"], found["left_out"]]), "HTTP|posting|none")
        self.assertEqual(found["more"][0]["jobs"][0]["link"], "https://www.linkedin.com/jobs/view/1/")

    def test_opinions_are_written_down_like_typed_ones(self):
        self.put(*(job(title=f"Nurse {n}", company="Acme", location="Leeds, England", desc=f"Care {n}.", jid=str(n)) for n in (1, 2, 3)))
        one, two, three = self.get("/api/jobs")["picks"]
        self.assertEqual(self.post("/api/opinion", **click(one), answer="yes")["said"], {"answer": "yes", "reason": ""})
        self.assertEqual(self.post("/api/opinion", **click(two), answer="no", reason="pay too low")["said"], {"answer": "no", "reason": "pay too low"})
        self.post("/api/opinion", **click(three), answer="applied")
        log = [x for x in start.RunLog(self.app.talk.store.log).lines(1) if x["kind"] == "answer"]
        self.assertEqual([(x["id"], x["answer"], x["reason"]) for x in log], [(one["id"], "yes", ""), (two["id"], "no", "pay too low"), (three["id"], "applied", "")])
        self.assertEqual(self.cfg()["exclude_postings"], [f"Acme | {three['title']} | {three['link']}"])
        self.assertIn(f"| {dt.date.today()} | Acme | {three['title']} |  | Applied. Source: greenhouse. {three['link']} |  | APPLIED |", (self.folder / "PIPELINE.md").read_text(encoding="utf-8"))
        self.assertEqual([x["said"]["answer"] for x in self.get("/api/jobs")["picks"]], ["yes", "no", "applied"])
        rows = self.get("/api/applications")["rows"]
        self.assertEqual([(x["company"], x["status"], x["link"]) for x in rows], [("Acme", "APPLIED", three["link"])])

    def two_lists(self):
        """The page shows a list, and then the daily search makes a newer one with the same numbers. -> the card on the page"""
        now, one = dt.datetime.now(dt.timezone.utc), lambda title, jid: job(title=title, company="Acme", location="Leeds, England", desc="Care.", jid=jid)
        self.put(one("Night Nurse", "1"), when=now - dt.timedelta(minutes=5))
        shown = self.get("/api/jobs")["picks"][0]
        self.post("/api/seen", run=shown["run"])
        self.scan([one("Staff Nurse", "2")], start.Settings(self.cfg()), now=now)
        self.assertEqual([x["title"] for x in start.insights.numbered_picks(self.log("job", now)).values()], ["Staff Nurse"])
        return shown

    def test_an_opinion_is_about_the_list_on_the_page(self):
        shown = self.two_lists()
        self.assertEqual(self.post("/api/opinion", **click(shown), answer="applied")["said"], {"answer": "applied", "reason": ""})
        self.assertEqual(self.cfg()["exclude_postings"], [f"Acme | Night Nurse | {shown['link']}"])
        self.assertEqual([x["role / req"] for x in self.get("/api/applications")["rows"]], ["Night Nurse"])
        self.assertIn("Night Nurse - Acme", self.post("/api/question", **click(shown), experience="8 years")["text"])
        self.assertEqual(self.post("/api/opinion", **click(shown, "applied"), answer="undo"), {"said": None, "listed": False})
        self.assertEqual((self.cfg()["exclude_postings"], self.get("/api/applications")["rows"]), ([], []))
        newest = self.get("/api/jobs")["picks"]                                 # loaded again: now it is about the new list
        self.assertEqual([(x["title"], x["said"]) for x in newest], [("Staff Nurse", None)])
        self.post("/api/opinion", 409, run=shown["run"], id=newest[0]["id"], answer="applied")          # not a job of that list
        for run in ("", "x", "20270210", None):
            self.post("/api/opinion", 400, run=run, id=shown["id"], answer="applied")
        self.assertEqual(self.cfg()["exclude_postings"], [])

    def test_a_list_whose_record_is_gone_takes_no_opinion(self):
        self.two_lists()
        newest = self.get("/api/jobs")["picks"][0]
        run = newest["run"]
        self.post("/api/opinion", **click(newest), answer="yes")                # with its record it does
        self.post("/api/opinion", **click(newest, "yes"), answer="undo")
        for file in self.store.log.glob("*.jsonl"):
            kept = [line for line in file.read_text(encoding="utf-8").splitlines(keepends=True) if run not in line]
            file.write_bytes("".join(kept).encode("utf-8"))
        found = self.get("/api/jobs")                                           # and no older list in its place
        self.assertEqual((found["picks"], found["run"], found["from_before"]), ([], "", False))
        self.assertTrue(found["lost"].endswith(".txt"))
        self.assertIn("record of this list is gone", self.post("/api/opinion", 409, **click(newest), answer="applied")["error"])
        self.assertFalse(self.cfg().get("exclude_postings"))
        self.assertFalse((self.folder / "PIPELINE.md").exists())

    def test_a_refused_address_is_no_link_among_the_applications_either(self):
        self.put(dict(job(title="Nurse", company="Acme", location="Leeds, England", desc="Care."), no_link=True))
        self.post("/api/opinion", **click(self.get("/api/jobs")["picks"][0]), answer="applied")
        self.assertEqual([x["link"] for x in self.get("/api/applications")["rows"]], [""])

    def test_applied_by_mistake(self):
        self.put(*(job(title=f"Nurse {n}", company="Acme | Sons", location="Leeds, England", desc=f"Care {n}.", jid=str(n)) for n in (1, 2)))
        one, two = self.get("/api/jobs")["picks"]
        for pick, status in ((one, 200), (two, 200), (two, 409)):               # a double click adds nothing
            self.post("/api/opinion", status, **click(pick), answer="applied")
        file = self.folder / "PIPELINE.md"
        self.assertEqual((len(self.cfg()["exclude_postings"]), file.read_text(encoding="utf-8").count("APPLIED")), (2, 2))
        self.post("/api/opinion", **click(one, "applied"), answer="undo")
        self.assertEqual(self.cfg()["exclude_postings"], [f"Acme | Sons | {two['title']} | {two['link']}"])
        self.assertEqual([x["link"] for x in self.get("/api/applications")["rows"]], [two["link"]])
        file.write_text(file.read_text(encoding="utf-8").replace("APPLIED", "INTERVIEW"), encoding="utf-8")
        self.post("/api/opinion", **click(two, "applied"), answer="undo")
        self.assertIn("INTERVIEW", file.read_text(encoding="utf-8"))            # the user wrote in this row, so it stays

    def test_an_opinion_is_taken_back(self):
        self.put(*(job(title=f"Nurse {n}", company="Acme", location="Leeds, England", desc=f"Care {n}.", jid=str(n)) for n in (1, 2)))
        one, two = self.get("/api/jobs")["picks"]
        self.post("/api/opinion", **click(two), answer="no", reason="too far")
        log = next(self.app.talk.store.log.glob("*.jsonl"))
        before, rows = log.read_text(encoding="utf-8"), self.get("/api/applications")["rows"]
        self.assertEqual(self.post("/api/opinion", **click(one), answer="applied")["said"], {"answer": "applied", "reason": ""})
        self.assertEqual(self.post("/api/opinion", **click(one, "applied"), answer="undo"), {"said": None, "listed": False})
        self.assertEqual((log.read_text(encoding="utf-8"), self.cfg()["exclude_postings"], self.get("/api/applications")["rows"]), (before, [], rows))
        self.assertEqual([x["said"] for x in self.get("/api/jobs")["picks"]], [None, {"answer": "no", "reason": "too far"}])

    def test_applied_while_another_program_holds_the_list(self):
        self.put(job(title="Nurse", company="Acme", location="Leeds, England", desc="Care."))
        one = self.get("/api/jobs")["picks"][0]
        with mock.patch.object(start.Talk, "applications", side_effect=PermissionError(13, "held")):
            self.assertIn("open in another program", self.post("/api/opinion", 500, **click(one), answer="applied")["error"])
        self.assertIsNone(self.get("/api/jobs")["picks"][0]["said"])            # so nothing is noted, and the job is not hidden
        self.assertFalse(self.cfg().get("exclude_postings"))

    def test_an_opinion_that_is_not_clear(self):
        self.put(*(job(title=f"Nurse {n}", company="Acme", location="Leeds, England", desc=f"Care {n}.", jid=str(n)) for n in (1, 2)))
        one = self.get("/api/jobs")["picks"][0]
        self.post("/api/opinion", 409, run=one["run"], id="nobody", answer="yes")
        self.post("/api/opinion", 400, **click(one), answer="perhaps")
        self.post("/api/opinion", 409, **click(one), answer="no", reason="far " * 60)
        said = self.post("/api/opinion", **click(one), answer="no", reason="far; 40 miles,\nor more")["said"]
        self.assertEqual(said["reason"], "far; 40 miles, or more")
        self.assertEqual(len([x for x in start.RunLog(self.app.talk.store.log).lines(1) if x["kind"] == "answer"]), 1)

    def test_a_question_for_an_ai(self):
        self.put(job(title="Nurse", company="Acme", location="Leeds, England", desc="Care for people."))
        one = self.get("/api/jobs")["picks"][0]
        self.assertEqual(self.post("/api/question", **click(one)), {"ask": view.EXPERIENCE})
        text = self.post("/api/question", **click(one), experience="8 years on a ward")["text"]
        for words in ("My experience: 8 years on a ward", "> Care for people.", "Nurse - Acme"):
            self.assertIn(words, text)
        self.assertEqual(self.post("/api/question", **click(one))["text"], text)                      # asked once
        self.assertEqual((self.folder / "ask-an-ai.txt").read_text(encoding="utf-8"), text)

    def test_a_question_about_any_linkedin_job(self):
        web_ = self.web().add("jobPosting/1234567", posting("<p>Run the ward at night.</p>"))
        self.open(web_)
        self.post("/api/question", 409, link="https://www.linkedin.com/jobs/view/1234567/")                 # no answers yet
        self.search()
        asked = len(web_.asked)
        for link in ("", "nurse", "https://evil.example/jobs/view/1234567/", "https://www.linkedin.com/feed/"):
            self.post("/api/question", 400, link=link)
        link = "https://www.linkedin.com/jobs/view/night-nurse-1234567/?x=1"
        self.assertEqual(self.post("/api/question", link=link), {"ask": view.EXPERIENCE})
        self.assertEqual(len(web_.asked), asked)
        text = self.post("/api/question", link=link, experience="8 years")["text"]
        self.assertIn("> Run the ward at night.", text)
        self.assertIn("https://www.linkedin.com/jobs/view/1234567/", text)
        web_.add("jobPosting/1234567", "", 404)
        self.assertEqual(self.post("/api/question", 409, link=link)["error"], "This job is closed.")

    def test_an_idea_is_done_with_one_click(self):
        self.put(job(title="Nurse", company="Acme", location="Leeds, England", desc="Care. \u00a316 per hour."))
        self.app.talk.store.save_postings([job(title="Nurse", company="Acme", location="Leeds, England", desc="Care. \u00a316 per hour.")], dt.date.today())
        health = self.get("/api/health")
        self.assertIn("1. Is it running?", [part["head"] for part in health["report"]])
        idea = health["ideas"][0]
        self.assertEqual((idea["words"], idea["count"]), ("Go down to \u00a315.75 an hour", 1))
        self.assertEqual(self.post("/api/loosen", step=idea["step"])["jobs"][0]["text"], "Nurse - Acme (Leeds, England)")
        self.assertEqual(self.cfg()["contracts"]["hourly_floor"], 15.75)
        self.post("/api/loosen", 409, step=idea["step"])
        self.post("/api/loosen", 409, step={"email": 1})

    def test_a_title_that_came_up_a_lot_is_added_with_one_click(self):
        self.open()
        self.search()
        self.app.talk.store.update_status(near_titles=[["carer", 9]])
        self.assertEqual(self.get("/api/jobs")["titles"], [["carer", 9]])
        self.post("/api/search", title="carer")
        self.done()
        self.assertEqual(self.cfg()["wanted_titles"][-1], "carer")
        self.post("/api/search", title="pilot")                                # nobody offered that
        self.done()
        self.assertNotIn("pilot", self.cfg()["wanted_titles"])


class Records(PageCase):
    """What the user noted and saved stays true: with two tabs, a damaged log, a full disk and settings of an older version."""

    def one_job(self, **more):
        """A list with one job. -> its card"""
        self.put(dict(job(title="Nurse", company="Acme", location="Leeds, England", desc="Care."), **more))
        return self.get("/api/jobs")["picks"][0]

    def noted(self):
        """-> the rows under Applications, the hidden jobs, and what each card says"""
        picks = self.get("/api/jobs")["picks"]
        return ([x["role / req"] for x in self.get("/api/applications")["rows"]], self.cfg().get("exclude_postings") or [],
                [x["said"] and x["said"]["answer"] for x in picks])

    def forget(self, job_id):
        """The log loses its lines about this job."""
        for file in self.store.log.glob("*.jsonl"):
            lines = file.read_bytes().splitlines(keepends=True)
            file.write_bytes(b"".join(line for line in lines if json.loads(line).get("id") != job_id))

    @staticmethod
    def failing(step, error, meanwhile=lambda: None):
        """The step that writes this file goes wrong. meanwhile: what somebody else does at that moment"""
        if step == "log":
            def add(log, _lines, _when=None):
                with open(next(log.folder.glob("*.jsonl")), "ab") as file:
                    file.write(b'{"kind": "answer", "ans')            # half a line still fits on the disk
                raise error
            return mock.patch.object(start.RunLog, "add", add)
        real = start.write_text

        def write(path, body):
            if step in str(path):
                meanwhile()
                raise error
            real(path, body)
        return mock.patch.object(start, "write_text", write)

    # ---------- two tabs ----------

    def test_a_second_tab_takes_no_application_away(self):
        shown = self.one_job()                                                  # both tabs show this card
        self.assertEqual(self.post("/api/opinion", **click(shown), answer="applied")["listed"], True)
        after = self.noted()
        self.assertEqual((after[0], len(after[1]), after[2]), (["Nurse"], 1, ["applied"]))
        for answer in ("yes", "no", "applied", "undo"):
            told = self.post("/api/opinion", 409, **click(shown), answer=answer)
            self.assertIn("Nothing was changed", told["error"])
            self.assertTrue(told["out_of_date"])                                # so the page loads the list again
        again = self.get("/api/jobs")["picks"][0]
        self.assertIn("Undo", self.post("/api/opinion", 409, **click(again), answer="yes")["error"])
        self.assertEqual(self.noted(), after)
        self.assertEqual(self.post("/api/opinion", **click(again), answer="undo")["said"], None)
        self.assertEqual(self.noted(), ([], [], [None]))

    def test_a_second_tab_brings_no_old_settings_back(self):
        self.open()
        self.search()
        loaded = self.get("/api/form")["answers"]                               # both tabs show this form
        self.post("/api/search", answers={**loaded, "pay": "23", "skills": ""}, loaded=loaded)
        self.assertEqual(self.done()["ended"]["problem"], "")
        self.post("/api/search", answers={**loaded, "warn": "weekends"}, loaded=loaded)
        self.assertEqual(self.done()["ended"]["problem"], "")
        cfg = self.cfg()
        self.assertEqual((cfg["contracts"]["hourly_floor"], cfg["skills"], cfg["watch_for"]), (23, [], ["weekends"]))
        form = self.get("/api/form")["answers"]
        self.assertEqual((form["pay"], form["skills"], form["warn"], form["titles"]), ("23", "", "weekends", loaded["titles"]))

    def test_new_title_words_do_not_go_with_the_jobs_of_another_tab(self):
        self.open()
        self.search()
        loaded = self.get("/api/form")["answers"]                               # both tabs show this form
        self.post("/api/search", answers={**loaded, "titles": "cook", "title_words": ""}, loaded=loaded)
        self.assertEqual(self.done()["ended"]["problem"], "")
        saved = self.file.read_bytes()
        words = {**loaded, "title_words": loaded["title_words"] + ", carer"}
        self.post("/api/search", answers=words, loaded=loaded)
        state = self.done()
        self.assertEqual((state["ended"]["problem"], state["unsaved"]), (view.OLD_JOBS, False))
        self.assertEqual(self.file.read_bytes(), saved)
        self.app.unsaved = {**loaded, "titles": "chef"}                         # the other tab was stopped before its jobs were saved
        self.post("/api/search", answers=words, loaded=loaded)
        state = self.done()
        self.assertEqual((state["ended"]["problem"], self.get("/api/form")["answers"]["titles"]), (view.OLD_JOBS, "chef"))
        self.app.unsaved = None
        newest = self.get("/api/form")["answers"]                               # what the page shows now
        self.assertEqual(newest["titles"], "cook")
        self.post("/api/search", answers={**newest, "title_words": "cook, carer"}, loaded=newest)
        self.assertEqual(self.done()["ended"]["problem"], "")
        self.assertEqual((self.cfg()["keywords"], self.cfg()["wanted_titles"]), (["cook"], ["cook", "carer"]))

    def test_new_settings_are_made_from_the_newest_ones(self):
        """Something else is finished while the daily search waits for its turn."""
        self.file.write_text(json.dumps(start.make_settings(FORM)), encoding="utf-8")
        self.open()
        claim, hidden = self.app.claim, ["Acme | Nurse | https://jobs.example.com/1"]

        def wait_for_it():
            self.file.write_text(json.dumps({**self.cfg(), "exclude_postings": hidden}), encoding="utf-8")
            claim()
        with mock.patch.object(self.app, "claim", wait_for_it), mock.patch.object(start.sys, "platform", "win32"), \
                mock.patch.object(start.subprocess, "run", lambda command, check: mock.Mock(returncode=0)):
            self.post("/api/daily", at="19:30")
            self.done()
        self.assertEqual((self.cfg()["exclude_postings"], self.cfg()["email"]["open_list"]), (hidden, True))

    def test_a_question_takes_one_answer(self):
        self.open()
        self.post("/api/search", answers={**FORM, "place": "Leeds"})
        question = self.until(lambda state: state["question"])["question"]
        with self.app.change:                                                   # the search has no time to look yet
            self.app.reply({"id": question["id"], "answer": "yes"})
            self.assertRaises(web.Refused, self.app.reply, {"id": question["id"], "answer": "no"})
        self.done()
        self.assertEqual(self.cfg()["_answers"]["place"], "Leeds, England, United Kingdom")

    # ---------- a damaged log ----------

    def test_a_list_that_can_not_be_shown_whole_is_not_ticked_off(self):
        self.put(*(job(title=f"Nurse {n}", company="Acme", location="Leeds, England", desc=f"Care {n}.", jid=str(n)) for n in (1, 2)))
        gone, left = self.get("/api/jobs")["picks"]
        self.forget(gone["id"])
        found = self.get("/api/jobs")
        self.assertEqual(([x["id"] for x in found["picks"]], found["missing"]), ([left["id"]], 1))
        self.assertTrue(found["lost"].endswith(".txt"))
        self.assertIn(gone["title"], start.Path(found["lost"]).read_text(encoding="utf-8"))
        self.post("/api/seen", 409, run=found["run"])
        self.assertEqual(len(self.app.talk.store.outbox()["jobs"]), 2)          # so both come again

    def test_an_older_list_says_so_too(self):
        now = dt.datetime.now(dt.timezone.utc)
        jobs = [job(title=f"Nurse {n}", company="Acme", location="Leeds, England", desc=f"Care {n}.", jid=str(n)) for n in (1, 2)]
        self.put(*jobs, when=now - dt.timedelta(minutes=5))
        found = self.get("/api/jobs")
        self.assertEqual((found["lost"], found["missing"]), ("", 0))
        self.post("/api/seen", run=found["run"])
        self.scan(jobs, start.Settings(self.cfg()), now=now)
        self.forget(found["picks"][0]["id"])
        again = self.get("/api/jobs")
        self.assertEqual((again["from_before"], len(again["picks"]), again["missing"]), (True, 1, 1))
        self.assertIn(f"Batch: {found['run']}", start.Path(again["lost"]).read_text(encoding="utf-8"))

    # ---------- a step that fails ----------

    def test_an_application_is_written_down_whole_or_not_at_all(self):
        full, held = OSError(errno.ENOSPC, "No space left on device"), PermissionError(errno.EACCES, "held by another program")
        everything = lambda: {file: file.read_bytes() for file in self.folder.rglob("*") if file.is_file() and file.suffix != ".jsonl"}
        card_ = self.one_job()
        for before in (None, "yes"):
            if before:
                self.post("/api/opinion", **click(card_), answer=before)
                card_ = self.get("/api/jobs")["picks"][0]
            files, noted = everything(), self.noted()
            for step in ("PIPELINE.md", "scanner-config.json", "log"):
                for error, words in ((full, "The disk is full"), (held, "open in another program")):
                    with self.subTest(before=before, step=step, error=words), self.failing(step, error):
                        told = self.post("/api/opinion", 500, **click(card_), answer="applied")["error"]
                        self.assertIn(words, told)
                        self.assertIn("Nothing was noted", told)
                        self.assertEqual((everything(), self.noted()), (files, noted))
        self.assertEqual(self.post("/api/opinion", **click(card_), answer="applied")["said"]["answer"], "applied")
        after = self.noted()
        self.assertEqual((after[0], len(after[1]), after[2]), (["Nurse"], 1, ["applied"]))

    def test_an_application_that_is_only_half_there_is_made_whole(self):
        """The power went, or what was there could not be put back."""
        card_ = self.one_job()
        self.app.talk.applications([start.insights.numbered_picks(self.log("job", dt.datetime.now(dt.timezone.utc)))[1]])
        self.assertEqual(self.noted(), (["Nurse"], [], [None]))
        self.post("/api/opinion", **click(card_), answer="applied")
        after = self.noted()
        self.assertEqual((after[0], len(after[1]), after[2]), (["Nurse"], 1, ["applied"]))

    def test_a_click_that_fails_leaves_the_log_of_the_daily_search_alone(self):
        """The daily search is done, and writes down what it found, while the click waits for a file that Excel holds."""
        card_, held = self.one_job(), PermissionError(errno.EACCES, "held by another program")
        log = start.RunLog(self.store.log)
        search = lambda: log.add([{"kind": "job", "id": "found", "run": "20270210-150000"}])
        found = lambda: [x["run"] for x in log.lines(1) if x["kind"] == "job" and x["id"] == "found"]
        with self.failing("PIPELINE.md", held, search):
            self.assertIn("Nothing was noted", self.post("/api/opinion", 500, **click(card_), answer="applied")["error"])
        self.assertEqual(len(found()), 1)
        file, = self.store.log.iterdir()
        file.rename(file.with_name("2099-01.jsonl"))                            # now the search writes the first line of a month
        with self.failing("PIPELINE.md", held, search):
            self.post("/api/opinion", 500, **click(card_), answer="applied")
        self.assertEqual((len(found()), file.exists()), (2, True))
        self.post("/api/opinion", **click(card_), answer="applied")
        with self.failing("PIPELINE.md", held, search):                         # and an Undo that fails is no different
            self.post("/api/opinion", 500, **click(card_, "applied"), answer="undo")
        self.assertEqual((len(found()), self.noted()[2]), (3, ["applied"]))

    def test_undo_is_whole_or_not_at_all(self):
        card_ = self.one_job()
        self.post("/api/opinion", **click(card_), answer="applied")
        card_, before = self.get("/api/jobs")["picks"][0], self.noted()
        for step in ("PIPELINE.md", "scanner-config.json", ".jsonl"):
            with self.failing(step, OSError(errno.ENOSPC, "No space left on device")):
                self.assertIn("The disk is full", self.post("/api/opinion", 500, **click(card_), answer="undo")["error"])
            self.assertEqual(self.noted(), before)
        self.assertFalse(self.app.talk.store.lock_file.exists())
        file, = self.store.log.iterdir()
        line = json.dumps({**self.log("answer", dt.datetime.now(dt.timezone.utc))[0], "answer": "yes"})
        older = file.with_name("2026-01.jsonl")                                 # what was said about this job another month
        older.write_text(line + "\n", encoding="utf-8")
        logs = file.read_bytes(), older.read_bytes()
        for held in (file, older):                                              # in one of the two orders the other one is changed already
            with self.failing(held.name, PermissionError(errno.EACCES, "held")):
                self.post("/api/opinion", 500, **click(card_), answer="undo")
            self.assertEqual((file.read_bytes(), older.read_bytes()), logs)
        self.post("/api/opinion", **click(card_), answer="undo")
        self.assertEqual(self.noted(), ([], [], [None]))

    def test_a_list_of_applications_without_a_table(self):
        card_ = self.one_job()
        (self.folder / "PIPELINE.md").write_text("My own notes\n", encoding="utf-8")
        self.assertIn("PIPELINE.md", self.post("/api/opinion", 409, **click(card_), answer="applied")["error"])
        self.assertEqual(self.noted(), ([], [], [None]))
        self.assertEqual((self.folder / "PIPELINE.md").read_text(encoding="utf-8"), "My own notes\n")

    def test_a_table_that_was_changed_by_hand(self):
        usual = "| Date | Company | Role / req | Contact | Sent | Next step | Status |\n|---|---|---|---|---|---|---|\n"
        tables = {"fewer columns": "| Date | Company | Role / req | Status |\n|---|---|---|---|\n| 2027-02-10 | Bolt | Clerk | APPLIED |\n",
                  "another table above": f"| Site | Login |\n|---|---|\n| Bolt | sam |\n\n{usual}",
                  "other names": usual.replace("Company", "Employer").replace("Role / req", "Job")}
        one, two = (job(title=title, company="Acme", location="Leeds, England", desc=f"{title}.", jid=title[0]) for title in ("Nurse", "Ward Nurse"))
        self.put(one, {**two, "link": ""})
        file = self.folder / "PIPELINE.md"
        for name, before in tables.items():
            for card_ in self.get("/api/jobs")["picks"]:
                with self.subTest(table=name, job=card_["title"]):
                    file.write_text(before, encoding="utf-8")
                    self.assertTrue(self.post("/api/opinion", **click(card_), answer="applied")["listed"])
                    after = file.read_text(encoding="utf-8")
                    self.assertTrue(after.startswith(before))
                    self.assertEqual(after.count(f"| Acme | {card_['title']} |"), 1)
                    self.post("/api/opinion", **click(card_, "applied"), answer="undo")
                    self.assertEqual(file.read_text(encoding="utf-8"), before)

    # ---------- what counts as noted ----------

    def test_an_application_for_a_job_without_a_link(self):
        card_ = self.one_job(link="")
        for _ in range(2):
            told = self.post("/api/opinion", **click(card_), answer="applied")
            self.assertEqual(told, {"said": {"answer": "applied", "reason": ""}, "listed": True})
            self.assertEqual(self.noted()[0], ["Nurse"])
            self.post("/api/opinion", **click(card_, "applied"), answer="undo")
            self.assertEqual(self.noted()[0], [])

    def test_two_jobs_that_only_differ_in_their_number(self):
        """The same title at the same employer, and no link."""
        self.put(*({**job(title="Nurse", company="Acme", location="Leeds, England", desc=f"Care {n}.", jid=n), "link": ""} for n in ("1", "2")))
        cards = self.get("/api/jobs")["picks"]
        self.assertEqual(len(cards), 2)
        for card_ in cards:
            self.assertTrue(self.post("/api/opinion", **click(card_), answer="applied")["listed"])
        self.assertEqual((self.noted()[0], len(self.noted()[1])), (["Nurse"] * 2, 2))
        self.post("/api/opinion", **click(cards[1], "applied"), answer="undo")
        self.assertEqual((self.noted()[0], len(self.noted()[1]), self.noted()[2]), (["Nurse"], 1, ["applied", None]))
        self.assertEqual([x["listed"] for x in self.get("/api/jobs")["picks"]], [True, False])

    def test_a_link_that_begins_like_another_one(self):
        self.put(*(job(title=f"Nurse {n}", company="Acme", location="Leeds, England", desc=f"Care {n}.", jid=n) for n in ("10", "1")))
        cards = {x["title"]: x for x in self.get("/api/jobs")["picks"]}
        for title in ("Nurse 10", "Nurse 1"):
            self.assertTrue(self.post("/api/opinion", **click(cards[title]), answer="applied")["listed"])
        self.assertEqual(sorted(self.noted()[0]), ["Nurse 1", "Nurse 10"])

    def test_a_card_says_when_its_application_is_not_in_the_list(self):
        card_ = self.one_job()
        self.post("/api/opinion", **click(card_), answer="applied")
        self.assertTrue(self.get("/api/jobs")["picks"][0]["listed"])
        (self.folder / "PIPELINE.md").unlink()
        self.assertFalse(self.get("/api/jobs")["picks"][0]["listed"])

    def test_the_words_of_a_reason_decide_nothing(self):
        card_ = self.one_job()
        for reason in ("Applied last year. They never replied.", "yes, but too far; 2 applied", "undo"):
            said = self.post("/api/opinion", **click(card_), answer="no", reason=reason)["said"]
            self.assertEqual(said, {"answer": "no", "reason": reason})
            self.assertEqual(self.noted(), ([], [], ["no"]))
            card_ = self.get("/api/jobs")["picks"][0]

    # ---------- what is saved, and what is not ----------

    def test_what_is_not_saved_yet_is_not_called_saved(self):
        self.open()
        self.post("/api/search", answers={**FORM, "place": "Leeds", "pay": "480"})
        self.answer("yes")
        self.until(lambda state: state["question"])
        self.post("/api/stop")
        state = self.done()
        self.assertFalse(self.file.exists())
        self.assertIn("What you typed stays here until you close the program.", state["ended"]["problem"])
        self.assertNotIn("kept", state["ended"]["problem"])
        self.assertEqual((state["unsaved"], self.get("/api/form")["unsaved"]), (True, True))
        self.search()
        self.assertEqual((self.get("/api/state")["unsaved"], self.get("/api/form")["unsaved"]), (False, False))

    def test_a_full_disk_while_the_answers_are_saved(self):
        self.open()
        self.search()
        full, held = OSError(errno.ENOSPC, "No space left on device"), PermissionError(errno.EACCES, "held")
        for error, words in ((full, "The disk is full."), (held, "another program")):
            with self.failing("scanner-config.json", error):
                told = self.search(pay="24")["ended"]["problem"]
            self.assertIn(words, told)
            self.assertIn("Your new answers are not saved", told)
            self.assertNotIn("kept", told)
            self.assertEqual((self.cfg()["contracts"]["hourly_floor"], self.get("/api/form")["answers"]["pay"]), (17.5, "24"))

    # ---------- the daily search ----------

    def test_the_daily_search_can_always_be_switched_off(self):
        job_, ran = {"at": "07:00", "folder": start.HERE, "mail": "", "data": ""}, []
        for text in (None, "{", '{"contracts": "yes"}'):
            if text:
                self.file.write_text(text, encoding="utf-8")
            self.open()
            with mock.patch.object(start.jobscan, "daily_job", lambda: job_), mock.patch.object(start.sys, "platform", "win32"), \
                    mock.patch.object(start.subprocess, "run", lambda command, check: ran.append(command[-1]) or mock.Mock(returncode=0)):
                found = self.get("/api/privacy")
                self.assertEqual((found["daily"], found["saved"], found["unseen"]), ("07:00", False, ""))
                self.assertEqual("can't be read" in " ".join(found["keeps"]), bool(text))
                self.post("/api/daily", 409, at="07:30")                        # but switching it on needs answers
                self.post("/api/daily", at="stop")
                self.assertEqual(self.done()["notes"], ["It is off."])
        self.assertEqual(ran, ["-Uninstall"] * 3)

    def test_linux_keeps_the_daily_search_where_nobody_sees_it(self):
        self.open()
        with mock.patch.object(start.sys, "platform", "linux"):
            found = self.get("/api/privacy")
            self.post("/api/daily", at="stop")
            self.assertEqual(self.done()["notes"], ["Type crontab -e and take out the line with run.sh."])
        self.assertIn("can't see", found["unseen"])
        for words in (found["unseen"], found["remove"][0]):
            self.assertIn("crontab -e", words)
            self.assertIn("run.sh", words)

    # ---------- settings of an older version, or written by hand ----------

    def test_older_settings_are_read_like_the_search_reads_them(self):
        old = {"keywords": "cook", "lane_title_words": "chef", "wanted_titles": "cook",
               "linkedin": {"searches": {"location": "Cork, Ireland"}, "employers": "Acme"},
               "contracts": {"allowed": "no"}, "stack_terms": None, "exclude_types": "part-time", "_answers": {"titles": "cook"}}
        self.file.write_text(json.dumps(old), encoding="utf-8")
        self.open()
        form = self.get("/api/form")["answers"]
        self.assertEqual([form[key] for key in ("titles", "title_words", "place", "employers", "temporary", "hours", "skills")],
                         ["cook", "cook", "Cork, Ireland", "Acme", "no", "full-time", ""])
        self.assertIn("Where: Cork, Ireland", self.post("/api/preview", answers=form)["lines"])

    def test_a_click_cuts_no_words_into_letters(self):
        card_, line = self.one_job(), "Acme | Cook | https://jobs.example.com/9"
        self.file.write_text(json.dumps({**self.cfg(), "exclude_postings": line, "wanted_titles": "nurse"}), encoding="utf-8")
        self.post("/api/opinion", **click(card_), answer="applied")
        self.assertEqual(self.cfg()["exclude_postings"], [line, f"Acme | Nurse | {card_['link']}"])
        self.app.talk.add_titles(self.app.settings(), ["carer"])
        self.assertEqual(self.cfg()["wanted_titles"], ["nurse", "carer"])

    def test_no_shape_of_a_setting_breaks_the_page(self):
        """What the program can't read gives the sentence about broken settings, and never a mistake of the program."""
        self.open()
        good = start.make_settings(FORM)
        for name in ("keywords", "skills", "watchlist", "linkedin", "contracts", "email", "_answers", "_added", "currency", "pay_floor",
                     "allow_remote"):
            for value in (None, "x", 5, [[]], [None], {"titles": ["a", "b"]}):
                cfg = start.in_one_shape(json.loads(json.dumps({**good, name: value})))
                if start.unreadable(cfg):
                    self.assertEqual(start.unreadable(cfg), [name])
                    self.assertIn(name, [*start.LISTS, *start.BLOCKS])
                else:
                    view.preview(view.form_of(cfg), cfg)
        for wrong in ({"contracts": "yes"}, {"keywords": 5}, {"linkedin": {"searches": 5}}):
            self.file.write_text(json.dumps({**good, **wrong}), encoding="utf-8")
            for path in ("form", "jobs", "applications", "health"):
                status, _, text = self.ask("GET", f"/api/{path}")
                self.assertEqual(status, 409)
                self.assertIn("Your settings can't be read.", text)
            self.assertIn("What is not right in it: " + next(iter(wrong)), self.get("/api/privacy")["keeps"][0])

    def test_the_preview_does_not_guess_the_pay(self):
        self.open()
        asks = "The program will ask whether that is for an hour, a day, a week, a month or a year"
        self.assertIn(f"Pay: 480. {asks}", self.post("/api/preview", answers={**FORM, "pay": "480"})["lines"])
        self.assertIn("Pay: at least \u00a324,960 a year or \u00a312.00 an hour. Jobs that don't say their pay are shown too",
                      self.post("/api/preview", answers={**FORM, "pay": "480 a week"})["lines"])
        abroad = {**FORM, "place": "Lima, Peru"}
        with mock.patch.object(start, "country_of", lambda place: ("Peru", True)):
            self.assertIn(f"Pay: 480. {asks}", self.post("/api/preview", answers={**abroad, "pay": "480"})["lines"])
            self.assertIn("Pay: 480 a week. The program will ask which money that is",
                          self.post("/api/preview", answers={**abroad, "pay": "480 a week"})["lines"])


class StartAndEnd(PageCase):
    def slow(self):
        """A pretend internet that stands still at the first ad. -> (it, reached, go on)"""
        web_, reached, go_on = self.web(), threading.Event(), threading.Event()
        self.addCleanup(go_on.set)

        def answer(request, timeout=None):
            if "jobPosting/" in request.full_url:
                reached.set()
                go_on.wait(5)
            return web_(request, timeout)
        web_.add("/jobs/search?", card(1, "Staff Nurse", "Leeds Trust", "Leeds, England") + card(2, "Night Nurse", "Acme", "Leeds, England"))
        return answer, reached, go_on

    def test_stop_ends_a_search(self):
        opener, reached, go_on = self.slow()
        self.open(opener)
        self.post("/api/search", answers=FORM)
        self.assertTrue(reached.wait(5))
        state = self.get("/api/state")
        self.assertRegex(state["doing"], r"^Opening ad 1 of up to \d+: Staff Nurse$|^Opening ad 1 of up to \d+: Night Nurse$")
        self.assertEqual((state["running"], state["step"][0]), ("search", 1))
        self.assertTrue(self.app.talk.store.lock_file.exists())
        self.assertIn("A search is running", self.post("/api/opinion", 409, id="x", answer="yes")["error"])
        self.post("/api/stop")
        self.assertTrue(self.get("/api/state")["stopping"])
        go_on.set()
        self.assertEqual(self.done()["ended"]["problem"], "You stopped it. Your answers are kept.")
        self.assertFalse(self.app.talk.store.lock_file.exists())
        self.assertEqual(self.cfg()["keywords"], ["registered nurse"])
        self.assertEqual(self.search()["ended"]["problem"], "")                 # and the next one runs

    def test_stop_at_a_question(self):
        self.open()
        self.post("/api/search", answers={**FORM, "place": "Leeds"})
        self.until(lambda state: state["question"])
        self.post("/api/stop")
        self.assertIsNone(self.done()["question"])

    def test_the_waits_between_two_requests_end_too(self):
        self.app = web.App(self.folder)
        self.addCleanup(self.app.server.server_close)
        self.assertEqual(self.app.client.sleep, self.app.nap)
        self.app.nap(0)
        self.app.stopping.set()
        self.assertRaises(web.Stopped, self.app.nap, 60)

    def test_a_crash_frees_the_page(self):
        self.open()
        for error in (RuntimeError("secret"), UnicodeEncodeError("utf-8", "\ud800", 0, 1, "secret")):
            with mock.patch.object(start.Scan, "run", side_effect=error), mock.patch.object(web.traceback, "print_exception") as printed:
                self.assertEqual(self.search()["ended"]["problem"], f"{web.WENT_WRONG} Your answers are kept.")
            self.assertTrue(printed.called)
        self.assertEqual(self.get("/api/jobs"), {"day": "", "picks": [], "saved": True})
        self.assertEqual(self.search()["ended"]["problem"], "")

    def test_a_search_that_another_window_started(self):
        self.open()
        with start.Store(self.folder / "scan").lock():
            self.assertEqual(self.search()["ended"]["problem"], "Another search is running. Try again later.")

    def test_a_site_that_turned_us_away_is_asked_again(self):
        self.open()
        self.app.client.given_up.add("www.linkedin.com") if isinstance(self.app.client.given_up, set) else self.app.client.given_up.update({"www.linkedin.com": 1})
        self.post("/api/search", answers={**FORM, "place": "Leeds"})
        self.assertIn("Is this the place", self.answer("yes")["question"])
        self.done()

    def test_the_daily_search(self):
        self.file.write_text(json.dumps(start.make_settings(FORM)), encoding="utf-8")
        self.open()
        ran = []
        with mock.patch.object(start.subprocess, "run", lambda command, check: ran.append(command) or mock.Mock(returncode=0)), mock.patch.object(start.sys, "platform", "win32"):
            for wrong in ("25:00", "7", "", None, "07:00; x"):
                self.post("/api/daily", 400, at=wrong)
            self.post("/api/daily", at="19:30")
            self.assertEqual(self.done()["notes"], ["Done. Every day at 19:30, while this computer is on, new jobs open on your screen."])
            self.post("/api/daily", at="stop")
            self.done()
        self.assertEqual((ran[0][-1], ran[1][-1], self.cfg()["email"]["open_list"]), ("19:30", "-Uninstall", True))

    def test_what_it_keeps(self):
        self.open()
        with mock.patch.object(start.jobscan, "daily_job", lambda: {"at": "07:00", "folder": start.HERE, "mail": "", "data": ""}):
            found = self.get("/api/privacy")
        self.assertIn(f"Your answers and lists: {self.folder}", found["keeps"])
        self.assertEqual((found["daily"], found["remove"][0]), ("07:00", "Switch the daily search off, above."))
        self.assertIn(f"Delete this program: {start.paths.kit_root()}", found["remove"])

    def begin(self, **more):
        """web.run() with a browser of ours. visit: what this browser does. -> (did it do, what the window said)"""
        said, ran, visit = [], [], more.get("visit")

        def browser(address):
            if visit:
                self.host, self.cookie = self.app.server.host, f"job_search_{self.app.server.server_port}={self.app.session}"
                visit()
            return more.get("opens", True)
        self.app = web.App(self.folder, client(self.web()), open_page=browser, find_ai=no_ai)
        with mock.patch.object(web, "when_closed"):
            window = threading.Thread(target=lambda: ran.append(web.run(lambda line="": said.append(line), self.app)), daemon=True)
            window.start()
            window.join(8)
        if not ran:
            self.app.server.shutdown()
            self.fail("the program never ended")
        return ran[0], "\n".join(said)

    def test_the_page_ends_the_program(self):
        def visit():                    # this browser only comes back when it is closed, and the page works all the same
            self.assertEqual(self.ask("GET", f"/?token={self.app.ticket}", home="", Cookie=None)[0], 302)
            self.assertEqual(self.ask("GET", "/")[0], 200)
            self.done()
            self.post("/api/end")
        ran, said = self.begin(visit=visit, opens=False)
        self.assertTrue(ran)
        self.assertIn("The program has ended.", said)
        self.assertIn(self.app.server.host, said)
        self.assertRaises(OSError, http.client.HTTPConnection("127.0.0.1", self.app.server.server_port, timeout=0.2).connect)

    def test_ctrl_c_ends_it_and_leaves_no_lock_file(self):
        with mock.patch.object(web.Server, "serve_forever", side_effect=KeyboardInterrupt):
            self.assertTrue(self.begin()[0])
        opener, reached, go_on = self.slow()
        self.open(opener)
        self.post("/api/search", answers=FORM)
        self.assertTrue(reached.wait(5))
        lock, last = self.app.talk.store.lock_file, []
        self.app.end(patience=0.05)                                             # the website never answers
        self.assertTrue(lock.exists())                                          # it still runs, so nobody else may begin
        self.assertRaises(web.Refused, self.app.claim)
        with mock.patch.object(web.os, "_exit", lambda code: last.append((code, lock.exists()))):
            self.app.leave()
        self.assertEqual(last, [(0, False)])                                    # without the lock, nothing goes on
        go_on.set()

    def test_ctrl_c_twice_still_takes_the_last_step(self):
        """The second one comes while the program waits for a website that hangs."""
        left = []
        with mock.patch.object(web.Server, "serve_forever", side_effect=KeyboardInterrupt), \
                mock.patch.object(web.App, "end", side_effect=KeyboardInterrupt), mock.patch.object(web.App, "leave", lambda app: left.append(app)):
            self.assertTrue(self.begin()[0])
        self.assertEqual(left, [self.app])

    def test_the_program_leaves_in_the_ordinary_way_when_nothing_hangs(self):
        self.open()
        self.app.end()
        with mock.patch.object(web.os, "_exit", self.never):
            self.app.leave()

    def test_two_short_things_at_once_both_get_done(self):
        """A click and a view that loads can come at the same moment. Neither may be refused for that."""
        self.open()
        done, asked = [], threading.Event()

        def second():
            asked.set()
            with self.app.alone():
                done.append("second")
        self.app.claim()
        thread = threading.Thread(target=second)
        thread.start()
        self.assertTrue(asked.wait(5))
        done.append("first")
        self.app.release()
        thread.join(5)
        self.assertEqual((done, self.app.busy), (["first", "second"], False))

    def test_the_end_waits_for_the_search(self):
        opener, reached, go_on = self.slow()
        self.open(opener)
        self.post("/api/search", answers=FORM)
        self.assertTrue(reached.wait(5))
        threading.Timer(0.1, go_on.set).start()
        self.app.end()
        self.assertFalse(self.app.worker.is_alive())

    def test_closing_the_window_ends_it(self):
        self.open()
        if sys.platform == "win32":
            import ctypes
            handler = web.when_closed(self.app)
            self.addCleanup(ctypes.windll.kernel32.SetConsoleCtrlHandler, handler, 0)
            handler(0)                                                          # Ctrl+C has its own way
            self.assertFalse(self.app.over)
            handler(2)
            self.assertTrue(self.app.over)
            last, self.app.busy = [], True                                      # a search that hangs in a website
            with mock.patch.object(self.app, "end"), mock.patch.object(web.os, "_exit", last.append):
                handler(2)
            self.app.busy = False
            self.assertEqual(last, [0])
        with mock.patch.object(web.sys, "platform", "linux"), mock.patch.object(signal, "SIGHUP", 1, create=True), mock.patch.object(signal, "signal") as asked:
            web.when_closed(self.app)
        self.assertEqual([call.args for call in asked.call_args_list], [(name, signal.default_int_handler) for name in (1, signal.SIGTERM)])

    def test_without_a_browser_the_window_goes_on(self):
        ran, said = self.begin(opens=False)
        self.assertFalse(ran)
        self.assertIn("goes on in this window", said)
        with mock.patch.object(web, "App", side_effect=OSError(98, "no port")):
            self.assertFalse(web.run(lambda line="": None))

    def main(self, *options, terminal=True, shown=True, page=True, screen=":0"):
        """start.main() -> what ran: the page, the window or both"""
        ran, out = [], io.StringIO()
        out.isatty = lambda: shown
        with mock.patch.object(start.sys, "argv", ["start.py", *options]), mock.patch.object(start.sys, "stdin", mock.Mock(isatty=lambda: terminal)), \
                mock.patch.object(start, "data_folder", lambda say: self.folder), mock.patch.object(start.Talk, "menu", lambda talk, file: ran.append("window") or 0), \
                mock.patch.object(start.sys, "platform", "linux"), mock.patch.dict(start.os.environ, {"DISPLAY": screen, "WAYLAND_DISPLAY": ""}), mock.patch.object(web, "run", lambda say: ran.append("page") or page), \
                contextlib.redirect_stdout(out):
            self.assertEqual(start.main(), 0)
        return ran

    def test_who_gets_the_page_and_who_the_window(self):
        self.assertEqual(self.main(), ["page"])
        self.assertEqual(self.main(page=False), ["page", "window"])
        self.assertEqual(self.main("--cli"), ["window"])
        self.assertEqual(self.main(terminal=False), ["window"])
        self.assertEqual(self.main(shown=False), ["window"])            # the tool of an AI reads what it says: a page would never end
        self.assertEqual(self.main(screen=""), ["window"])


if __name__ == "__main__":
    unittest.main()
