import http.client
import http.server
import json
import os
import socket
import threading
import unittest
import urllib.request
from unittest import mock

from helpers import Case, client

import rate_jobs
import start
from engine import opinion
from engine.report import Report

JOBS = [{"title": f"Night Nurse {n}", "company": "A", "location": "Leeds", "description": "Permanent nights on Ward 4."} for n in (1, 2, 3, 4)]
NO = "FIT: no\nWHY: Nights.\nQUOTE: Permanent nights on Ward 4"


class App:
    """A tiny Ollama on this computer. It keeps everything that was sent to it."""

    def __init__(self, test, model):
        app, app.model, app.sent = self, model, []

        class Handler(http.server.BaseHTTPRequestHandler):
            def reply(self, data, status=200):
                body = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path in ("/api/tags", "/api/ps"):
                    return self.reply({"models": [{"name": app.model}]})
                self.reply({}, 404)

            def do_POST(self):
                app.sent.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
                self.reply({"message": {"content": NO}})

            def log_message(self, *args):
                pass

        with mock.patch("socket.getfqdn", lambda name="": name):        # a Mac can take half a minute to look up its own name
            self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        test.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def closed():
    """An address on this computer where nothing listens."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{s.getsockname()[1]}"


class Approved(Case):
    """The yes is for one model at one address."""

    def setUp(self):
        super().setUp()
        (self.folder / "about.txt").write_text("SECRET-MARKER. Nurse.", encoding="utf-8")
        self.said = []

    def places(self, *apps):
        patch = mock.patch.object(rate_jobs, "PLACES", tuple(a.url for a in apps))
        patch.start()
        self.addCleanup(patch.stop)

    def talk(self, *typed):
        typed = list(typed)

        def ask(prompt):
            return typed.pop(0)
        return start.Talk(start.Store(self.folder / "scan"), client(), ask=ask, say=self.said.append)

    def rate(self, cfg):
        jobs, report = [dict(JOBS[0])], Report()
        opinion.add(jobs, cfg, self.folder, report, lambda line: None, lambda: 0)
        return jobs, report.problems

    def approve(self, app):
        self.places(app)
        return self.talk("yes").local_ai({}, {})["local_ai"]

    def test_the_yes_is_saved_with_its_address_and_model(self):
        app = App(self, "qwen")
        self.assertEqual(self.approve(app), {"enabled": True, "about": "about.txt", "url": app.url, "model": "qwen"})

    def test_enter_alone_is_not_a_yes(self):
        self.places(App(self, "qwen"))
        self.assertEqual(self.talk("").local_ai({}, {})["local_ai"], {"enabled": False})

    def test_when_the_approved_app_is_gone_no_other_one_gets_the_profile(self):
        first, second = App(self, "qwen"), App(self, "gemma")
        saved = self.approve(first)
        first.close()
        self.places(first, second)
        jobs, problems = self.rate(saved)
        self.assertEqual((second.sent, "fit" in jobs[0], len(problems)), ([], False, 1))
        self.assertIn("qwen", problems[0])
        self.assertIn("Start your AI app", problems[0])

    def test_another_model_at_the_same_address_is_not_the_approved_one(self):
        app = App(self, "qwen")
        saved = self.approve(app)
        app.model = "gemma"
        self.assertEqual((self.rate(saved)[1] != [], app.sent), (True, []))

    def test_the_approved_one_is_asked(self):
        other, app = App(self, "gemma"), App(self, "qwen")
        saved = self.approve(app)
        self.places(other, app)
        jobs, problems = self.rate(saved)
        self.assertEqual((jobs[0]["fit"]["fit"], problems, other.sent), ("no", [], []))
        self.assertIn("SECRET-MARKER", app.sent[0])

    def test_old_settings_without_an_address_send_nothing(self):
        app = App(self, "qwen")
        self.places(app)
        for old in ({"enabled": True, "about": "about.txt"}, {"enabled": True, "model": "qwen"}, {"enabled": True, "url": app.url}):
            jobs, problems = self.rate(old)
            self.assertEqual((app.sent, len(problems)), ([], 1), old)

    def test_old_settings_are_asked_about_until_a_yes_or_a_no(self):
        app = App(self, "qwen")
        self.places(app)
        old = {"enabled": True, "about": "about.txt", "think": True}
        for typed, want in (("yes", {**old, "url": app.url, "model": "qwen"}), ("no", {**old, "enabled": False})):
            cfg = self.talk(typed).local_ai({}, {"local_ai": dict(old)})
            self.assertEqual(cfg["local_ai"], want)
            self.assertEqual(self.talk().local_ai({}, cfg, changed=False)["local_ai"], want)     # nothing more to ask
        for typed in ("", "1", "8"):
            self.assertEqual(self.talk(typed).local_ai({}, {"local_ai": dict(old)})["local_ai"], old)
        self.assertEqual(app.sent, [])

    def test_the_1_of_the_menu_is_not_a_yes(self):
        self.places(App(self, "qwen"))
        self.assertEqual(self.talk("1").local_ai({}, {})["local_ai"], {"enabled": False})

    def test_the_users_own_about_file_is_the_one_named(self):
        app = App(self, "qwen")
        self.places(app)
        cfg = self.talk("yes").local_ai({}, {"local_ai": {"enabled": True, "about": "me.md"}})       # nothing more is asked
        self.assertEqual(cfg["local_ai"]["about"], "me.md")
        self.assertIn(f"It knows you from {self.folder / 'me.md'}.", "\n".join(self.said))

    def test_a_replacement_is_asked_about_and_a_no_keeps_the_first_one(self):
        first, second = App(self, "qwen"), App(self, "gemma")
        saved = self.approve(first)
        first.close()
        self.places(first, second)
        for typed in ("", "no", "1"):
            self.assertEqual(self.talk(typed).local_ai({}, {"local_ai": dict(saved)}, changed=False)["local_ai"], saved)
        self.assertIn("qwen", "\n".join(self.said))
        new = self.talk("yes").local_ai({}, {"local_ai": dict(saved)}, changed=False)["local_ai"]
        self.assertEqual((new["url"], new["model"]), (second.url, "gemma"))
        self.assertEqual(second.sent, [])

    def test_nothing_running_keeps_the_yes(self):
        saved = {"enabled": True, "about": "about.txt", "url": closed(), "model": "qwen"}
        with mock.patch.object(rate_jobs, "PLACES", (closed(),)):
            self.assertEqual(self.talk().local_ai({}, {"local_ai": dict(saved)}, changed=False)["local_ai"], saved)

    def test_the_menu_asks_and_saves(self):
        app, file = App(self, "qwen"), self.folder / "scanner-config.json"
        self.places(app)
        file.write_text(json.dumps({"keywords": ["nurse"], "local_ai": {"enabled": True, "about": "about.txt"}}), encoding="utf-8")
        with mock.patch.object(start.jobscan, "daily_job", lambda: None):
            self.talk("yes", "8").menu(file)
        self.assertIn("\nLooking for your local AI...", self.said)
        self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["local_ai"], {"enabled": True, "about": "about.txt", "url": app.url, "model": "qwen"})


class Reliable(Case):
    def test_a_proxy_is_not_used_for_this_computer(self):
        app = App(self, "qwen")
        with mock.patch.dict(os.environ, {"http_proxy": closed(), "no_proxy": ""}), mock.patch.object(urllib.request, "_opener", None):
            self.assertEqual(rate_jobs.LocalModel(app.url).answer("SECRET-MARKER"), NO)
        self.assertEqual(len(app.sent), 1)

    def test_a_closed_place_is_not_asked_over_http(self):
        with mock.patch.object(rate_jobs, "PLACES", (closed(), closed())), mock.patch.object(urllib.request, "Request") as request:
            with self.assertRaises(rate_jobs.NoAnswer):
                rate_jobs.LocalModel()
        request.assert_not_called()

    def model(self, *replies, think=False, ollama=True):
        replies, self.sent = list(replies), []

        def ask(url, data=None, timeout=0):
            if data is None:
                if ollama and url.endswith("/api/tags"):
                    return {"models": [{"name": "qwen"}]}
                if not ollama and url.endswith("/v1/models"):
                    return {"data": [{"id": "qwen"}]}
                raise rate_jobs.NoAnswer(url)
            self.sent.append(data)
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply
        return rate_jobs.LocalModel(ask=ask, think=think)

    def test_a_model_that_cannot_think_is_asked_without(self):
        refused = rate_jobs.NoAnswer('x answered HTTP 400: {"error":"\\"qwen\\" does not support thinking"}')
        model = self.model(refused, {"message": {"content": NO}}, {"message": {"content": NO}}, think=True)
        self.assertEqual((model.answer("?"), model.answer("?")), (NO, NO))
        self.assertEqual(["think" in data for data in self.sent], [True, False, False])
        with self.assertRaises(rate_jobs.NoAnswer):
            self.model(rate_jobs.NoAnswer("HTTP 400: no such model"), think=True).answer("?")

    def test_a_short_answer_unless_the_model_thinks_anyway(self):
        room = lambda: [d["options"]["num_predict"] if "options" in d else d["max_tokens"] for d in self.sent]
        done = {"message": {"content": NO}, "done_reason": "stop"}
        self.model(done).answer("?")
        self.assertEqual(room(), [300])
        self.model(done, think=True).answer("?")
        self.assertEqual(room(), [4000])
        half = {"message": {"content": "FIT: yes\nWHY: Days.\nQUOTE: Permanent nig"}, "done_reason": "length"}
        self.assertEqual((self.model(half, done).answer("?"), room()), (NO, [300, 4000]))
        cut = {"message": {"content": ""}, "done_reason": "length"}
        model = self.model(cut, done, done)
        self.assertEqual((model.answer("?"), model.answer("?"), room()), (NO, NO, [300, 4000, 4000]))
        cut = {"choices": [{"message": {"content": "<think>QUOTE: hmm"}, "finish_reason": "length"}]}
        model = self.model(cut, {"choices": [{"message": {"content": NO}, "finish_reason": "stop"}]}, ollama=False)
        self.assertEqual((model.answer("?"), room()), (NO, [300, 4000]))

    def test_a_broken_reply_is_no_answer(self):
        self.assertEqual(self.model([]).answer("?"), "")

        def cut_off(request, timeout):
            raise http.client.IncompleteRead(b"")
        with self.assertRaises(rate_jobs.NoAnswer):
            rate_jobs.call("http://box:1/api/chat", {}, opener=cut_off)

    def opinions(self, *answers):
        answers = list(answers)

        class Model:
            def answer(self_, question):
                reply = answers.pop(0)
                if reply is None:
                    raise rate_jobs.NoAnswer("too long")
                return reply
        jobs, report = [dict(j) for j in JOBS], Report()
        (self.folder / "about.txt").write_text("Nurse.", encoding="utf-8")
        opinion.add(jobs, {}, self.folder, report, lambda line: None, lambda: 0, Model())
        return ["fit" in j for j in jobs], report.problems

    def test_one_posting_that_fails_does_not_stop_the_others(self):
        rated, problems = self.opinions(NO, None, NO, NO)
        self.assertEqual((rated, len(problems)), ([True, False, True, True], 1))
        self.assertEqual(self.opinions(None, NO, None, NO)[0], [False, True, False, True])         # not in a row

    def test_two_failures_in_a_row_stop_it(self):
        rated, problems = self.opinions(NO, None, None)
        self.assertEqual((rated, len(problems)), ([True, False, False, False], 1))

    def test_embedding_models_are_never_picked(self):
        names = ["text-embedding-nomic", "bge-m3", "all-minilm-l6-v2", "multilingual-e5-large", "gemma-3n-e4b"]

        def ask(url, data=None, timeout=0):
            if url.endswith("/v1/models"):
                return {"data": [{"id": n} for n in names]}
            raise rate_jobs.NoAnswer(url)
        self.assertEqual(rate_jobs.LocalModel(ask=ask).model, "gemma-3n-e4b")

    def test_a_name_without_latest_is_the_same_model(self):
        def ask(url, data=None, timeout=0):
            answers = {"11434/api/tags": {"models": [{"name": "llama3.2:latest"}]},
                       "1234/api/v0/models": {"data": [{"id": "other", "state": "loaded"}]}, "1234/v1/models": {"data": [{"id": "other"}]}}
            for end, answer in answers.items():
                if url.endswith(end):
                    return answer
            raise rate_jobs.NoAnswer(url)
        model = rate_jobs.LocalModel(model="llama3.2", ask=ask)
        self.assertEqual((model.url, model.model), ("http://localhost:11434", "llama3.2:latest"))

    def test_numbered_lines_and_a_note_after_the_quote(self):
        for reply in ('1. FIT: yes\n2. WHY: Days.\n3. QUOTE: "Permanent nights on Ward 4" (from the posting)',
                      "1) **FIT:** yes\n2) WHY: Days.\n3) QUOTE: \u201cPermanent nights on Ward 4\u201d [line 2].",
                      'FIT: yes\nWHY: Days.\nQUOTE: "Permanent nights on Ward 4" (Description)**'):
            r = rate_jobs.read_answer(reply, JOBS[0]["description"])
            self.assertEqual((r["fit"], r["quote"], r["checked"]), ("yes", "Permanent nights on Ward 4", True), reply)
        kept = rate_jobs.read_answer("FIT: yes\nWHY: x\nQUOTE: Registered Nurse (Adult)", "A Registered Nurse (Adult) post.")
        self.assertEqual((kept["quote"], kept["checked"]), ("Registered Nurse (Adult)", True))
        kept = rate_jobs.read_answer('FIT: yes\nWHY: x\nQUOTE: Experience with "Epic" (EHR)', 'Experience with "Epic" (EHR) helps.')
        self.assertEqual((kept["quote"], kept["checked"]), ('Experience with "Epic" (EHR)', True))


if __name__ == "__main__":
    unittest.main()
