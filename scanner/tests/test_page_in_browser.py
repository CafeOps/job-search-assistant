"""The page in a real browser: somebody types, clicks and reads, with a pretend internet behind it.

Only when BROWSER_TEST is set, because it needs Edge or Chrome (it opens no window). GitHub sets it (page.yml).
Nothing is installed for it. The browser is driven over its own debugging port, with the standard library."""
import base64
import contextlib
import faulthandler
import html
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from helpers import card
from test_web import PageCase

import web

NAMES = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome")
PLACES = ("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe",
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")
FOUND = [x for x in (*map(shutil.which, NAMES), *PLACES) if x and Path(x).exists()]
SHOWN = "x => x.offsetParent && !x.disabled"      # JavaScript: can somebody see and press it?


def until(check, what, seconds=20):
    """Wait for something that takes a moment. -> what check() gave in the end"""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        with contextlib.suppress(OSError, ValueError, IndexError):
            found = check()
            if found:
                return found
        time.sleep(0.05)
    raise AssertionError(f"it never came: {what}")


class Browser:
    """One tab of a browser without a window."""

    def __init__(self, folder):
        self.count, self.errors, self.unread = 0, [], b""
        options = ["--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0",
                   "--remote-allow-origins=*", f"--user-data-dir={folder}", "--disable-background-networking", "--disable-component-update",
                   "--disable-sync"]                # it asks nobody but our page
        if sys.platform == "linux":
            options.append("--no-sandbox")          # it only opens our own page, and some machines don't let it make its sandbox
        self.program = subprocess.Popen([FOUND[0], *options, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port = until(lambda: (Path(folder) / "DevToolsActivePort").read_text().split()[0], "the browser")
        tabs = until(lambda: [x for x in self.tabs(port) if x["type"] == "page"], "its first tab")
        self.line = socket.create_connection(("127.0.0.1", int(port)), timeout=20)
        path = tabs[0]["webSocketDebuggerUrl"].split(port, 1)[1]
        key = base64.b64encode(os.urandom(16)).decode()
        self.line.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        while b"\r\n\r\n" not in self.unread:
            self.unread += self.line.recv(4096)
        self.unread = self.unread.split(b"\r\n\r\n", 1)[1]
        self.call("Runtime.enable")
        self.call("Page.enable")

    @staticmethod
    def tabs(port):
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as answer:
            return json.load(answer)

    def close(self):
        self.line.close()
        self.program.kill()
        self.program.wait(10)

    # ---------- its language: one JSON message in each WebSocket message ----------

    def take(self, size):
        while len(self.unread) < size:
            more = self.line.recv(1 << 16)
            if not more:
                raise AssertionError("the browser hung up")
            self.unread += more
        out, self.unread = self.unread[:size], self.unread[size:]
        return out

    def message(self):
        data, last = b"", False
        while not last:
            first, size = self.take(2)
            last, size = bool(first & 128), size & 127
            if size >= 126:
                size, = struct.unpack(">H", self.take(2)) if size == 126 else struct.unpack(">Q", self.take(8))
            data += self.take(size)
        return json.loads(data)

    def call(self, method, **values):
        self.count += 1
        words = json.dumps({"id": self.count, "method": method, "params": values}).encode()
        size = struct.pack(">BH", 254, len(words)) if len(words) >= 126 else bytes([128 | len(words)])
        self.line.sendall(b"\x81" + size + bytes(4) + words)         # masked with zeros: the rules want a mask, whatever it is
        while True:
            answer = self.message()
            if answer.get("method") == "Runtime.exceptionThrown":
                self.errors.append(answer["params"]["exceptionDetails"])
            if answer.get("id") == self.count:
                return answer.get("result", answer)

    # ---------- what a person does ----------

    def js(self, code):
        answer = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        return answer.get("result", {}).get("value")

    def reads(self, words):
        """Wait until these words can be seen."""
        until(lambda: words in (self.js("document.body.innerText") or ""), f"{words!r} in {self.js('document.body.innerText')!r}")

    def press(self, find, what):
        """A real click with the mouse, in the middle of what find gives."""
        spot = until(lambda: self.js(f"""(() => {{ const x = {find}; if (!x) return null; x.scrollIntoView({{block: "center"}});
            const r = x.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()"""), what)
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=spot[0], y=spot[1], button="left", clickCount=1)

    def click(self, words, number=0):
        """The button, tab or folded line with exactly these words."""
        self.press(f"[...document.querySelectorAll('button, summary, a')].filter({SHOWN}).filter(x => x.textContent.trim() === "
                   f"{json.dumps(words)})[{number}]", f"a button {words!r}")

    def write(self, label, words):
        """Into the field with this label."""
        self.press(f"[...document.querySelectorAll('label')].filter(x => x.textContent.trim() === {json.dumps(label)}).map(x => x.control)"
                   f".filter({SHOWN})[0]", f"the field {label!r}")
        self.call("Input.insertText", text=words)


@unittest.skipUnless(os.environ.get("BROWSER_TEST"), "BROWSER_TEST is not set")
class InTheBrowser(PageCase):
    def setUp(self):
        super().setUp()
        self.assertTrue(FOUND, "no Edge or Chrome on this computer")
        faulthandler.dump_traceback_later(120, exit=True, file=sys.__stderr__)         # a browser needs longer than the other tests
        profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory()
        self.addCleanup(profile.cleanup)
        self.page = Browser(profile.name)
        self.addCleanup(self.page.close)

    def visit(self, jobs):
        self.open(self.web().add("/jobs/search?", jobs))
        self.page.call("Page.navigate", url=f"http://{self.host}/?token={self.app.ticket}")
        self.page.reads("What are you looking for?")

    def search(self):
        """Fill in the two fields, and say yes to what the program asks."""
        self.page.write("Which jobs are you looking for?", "registered nurse")
        self.page.write("Where?", "Leeds, England, United Kingdom")
        self.page.click("Find jobs")
        until(lambda: self.app.running == "search" or self.app.ended["what"] == "search", "the search")
        while self.app.running:
            if self.app.question:
                question = self.app.question["id"]
                self.page.click("Yes")
                until(lambda: (self.app.question or {}).get("id") != question, "the next step")
            time.sleep(0.02)
        self.page.reads("Your list of ")

    def ours(self):
        """Mistakes in our own script. A browser add-on can make some too."""
        return [x for x in self.page.errors if self.host in str(x.get("url") or x.get("stackTrace"))]

    def test_from_the_first_word_to_an_application_and_back(self):
        self.visit(card(1, "Staff Nurse", "Leeds Trust", "Leeds, England") + card(2, "Truck Driver", "Haul", "Leeds, England"))
        self.search()
        self.assertEqual(self.page.js("[...document.querySelectorAll('article h3')].map(x => x.innerText)"), ["Staff Nurse"])
        self.page.click("I applied")
        self.page.reads("Noted: you applied.")
        self.page.click("Applications")
        self.page.reads("Leeds Trust")
        self.page.click("Jobs")
        self.page.click("Undo")
        self.page.click("Not for me")
        self.page.click("Back")
        self.page.click("Good fit")
        self.page.reads("Noted: a good fit.")
        self.page.click("Daily & privacy")
        self.page.reads("What this program keeps")
        self.page.click("Close the program")
        self.page.click("Yes, close it")
        self.page.reads("The program has ended")
        self.assertEqual(self.ours(), [])

    def test_a_late_answer_does_not_overwrite_a_click(self):
        """Each look at the tab asks for the list again. What was on its way when somebody clicked knows nothing of the click."""
        self.visit(card(1, "Staff Nurse", "Leeds Trust", "Leeds, England"))
        self.search()
        self.page.click("I applied")
        self.page.reads("Noted: you applied.")
        self.page.click("Applications")
        self.page.reads("Your applications")
        arrived, newest_list = threading.Event(), web.Handler.GET["/api/jobs"]

        def late(app):
            found = newest_list(app)
            time.sleep(0.6)
            arrived.set()
            return found
        with mock.patch.dict(web.Handler.GET, {"/api/jobs": late}):
            self.page.click("Jobs")
            self.page.click("Undo")
            self.assertTrue(arrived.wait(5))
            time.sleep(0.2)
        self.page.reads("Good fit")
        self.assertNotIn("you applied", self.page.js("document.body.innerText"))

    def test_the_words_of_an_ad_stay_words(self):
        title = 'Staff Nurse <img src=x onerror="document.title=1"> <script>document.title=2</script>'
        disguised = html.escape(title, quote=False)         # the search takes plain tags out of a title, but not these
        self.visit(card(1, disguised, "Leeds &lt;b&gt;Trust&lt;/b&gt;", "Leeds, England"))
        self.search()
        self.page.reads(title)
        self.page.reads("Leeds <b>Trust</b>")
        self.assertEqual(self.page.js("document.querySelectorAll('#jobs img, #jobs script, #jobs b').length"), 0)
        self.page.js("document.body.insertAdjacentHTML('beforeend', '<img src=x onerror=\"document.title=3\">')")       # and if it got in all the same
        time.sleep(0.3)
        self.assertEqual(self.page.js("document.title"), "Job Search Assistant")

    def test_nothing_is_wider_than_a_phone(self):
        self.visit(card(1, "Staff Nurse", "Llanfair" * 12, "Leeds, England"))
        self.search()
        self.page.click("I applied")
        self.page.reads("Noted: you applied.")
        self.page.call("Emulation.setDeviceMetricsOverride", width=360, height=740, deviceScaleFactor=1, mobile=True)
        for tab, words in (("Search", "What are you looking for?"), ("Jobs", "Your list of "), ("Applications", "Your applications"),
                           ("Daily & privacy", "What this program keeps")):
            with self.subTest(tab):
                self.page.click(tab)
                self.page.reads(words)
                self.assertLessEqual(self.page.js("document.documentElement.scrollWidth"), 360)
        self.assertEqual(self.ours(), [])


if __name__ == "__main__":
    unittest.main()
