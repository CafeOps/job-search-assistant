"""What the scan remembers must survive locked files, broken files, two programs at once and odd folder names."""
import argparse
import datetime as dt
import io
import json
import os
import shlex
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from helpers import NOW, Case, client

import email_setup
import jobscan
import start
from engine import store as store_module
from engine.store import Busy, NotNoted, Store, load, together, write_json, write_text

WAITING = {"jobs": [{"id": "new", "title": "Line Cook", "company": "Acme", "location": "Chicago, IL", "source": "lever"}],
           "batches": {"20270210-150000": ["new"]}}


def locked(name, times=10 ** 6):
    """Windows: the next reads of this file are refused, as while OneDrive or a virus scanner holds it."""
    real, left = Path.read_text, [times]

    def read_text(path, *args, **kw):
        if path.name == name and left[0]:
            left[0] -= 1
            raise PermissionError(13, "held by another program", str(path))
        return real(path, *args, **kw)
    return mock.patch.object(Path, "read_text", read_text)


class Kept(Case):
    def setUp(self):
        super().setUp()
        quiet = mock.patch.object(store_module.time, "sleep", lambda seconds: None)
        quiet.start()
        self.addCleanup(quiet.stop)

    def remember(self):
        write_json(self.store.seen_file, {"ids": {"old": "2027-02-01"}, "keys": {}})
        write_json(self.store.outbox_file, WAITING)

    def test_a_locked_file_is_never_taken_for_an_empty_one(self):
        self.remember()
        with locked("seen.json"), self.assertRaises(Busy) as stopped:
            self.store.mark_sent("20270210-150000", NOW)
        self.assertIn("seen.json", str(stopped.exception))
        self.assertEqual(list(self.store.seen()["ids"]), ["old"])
        self.assertEqual(len(self.store.outbox()["jobs"]), 1)

    def test_a_held_status_file_stops_the_tick_before_anything_is_written(self):
        self.remember()
        with locked("status.json"), self.assertRaises(Busy):
            self.store.mark_sent("20270210-150000", NOW)
        self.assertEqual(list(self.store.seen()["ids"]), ["old"])
        self.assertEqual(len(self.store.outbox()["jobs"]), 1)

    def test_a_file_held_for_a_moment_is_waited_for(self):
        self.remember()
        with locked("seen.json", times=2):
            self.assertEqual(list(self.store.seen()["ids"]), ["old"])
        real, refused = os.replace, [PermissionError(13, "held"), PermissionError(13, "held")]

        def replace(a, b):
            if refused:
                raise refused.pop()
            real(a, b)
        with mock.patch.object(store_module.os, "replace", replace):
            write_json(self.store.status_file, {"picks": 1})
        self.assertEqual(self.store.status(), {"picks": 1})

    def test_it_is_on_the_disk_before_it_takes_the_old_files_place(self):
        steps, sync, replace = [], os.fsync, os.replace
        with mock.patch.object(store_module.os, "fsync", lambda fd: steps.append("fsync") or sync(fd)), \
                mock.patch.object(store_module.os, "replace", lambda a, b: steps.append("replace") or replace(a, b)):
            write_text(self.folder / "a.json", "{}")
        self.assertEqual(steps, ["fsync", "replace"])

    def test_a_broken_file_is_kept_aside_and_said(self):
        for name, broken, default in (("seen.json", '{"ids": {"old', {}), ("status.json", "null", {}), ("unread.json", "{}", []), ("read.json", "", {})):
            file = self.folder / name
            file.write_text(broken, encoding="utf-8")
            said = io.StringIO()
            with redirect_stderr(said):
                self.assertEqual(load(file, default), default, name)
                self.assertEqual(load(file, default), default, name)        # once is enough
            kept, = self.folder.glob(f"{name}.broken-*")
            self.assertEqual(kept.read_text(encoding="utf-8"), broken)
            self.assertEqual(said.getvalue().count(str(kept)), 1, name)
        self.assertEqual(self.store.seen(), {"ids": {}, "keys": {}})        # and the program goes on

    def test_a_broken_file_that_cant_be_moved_is_left_and_said(self):
        self.store.seen_file.write_text("{oops", encoding="utf-8")

        def held(a, b):
            raise PermissionError(13, "held by another program")
        with mock.patch.object(store_module.os, "replace", held), self.assertRaises(Busy) as stopped:
            self.store.seen()
        self.assertIn("seen.json", str(stopped.exception))
        self.assertEqual(self.store.seen_file.read_text(encoding="utf-8"), "{oops")

    def test_the_files_of_older_versions_still_load(self):
        self.store.seen_file.write_text('{"ids": ["a"], "keys": ["b"]}', encoding="utf-8")
        self.store.status_file.write_text('{"picks": 2}', encoding="utf-8-sig")       # saved again by hand in Notepad
        said = io.StringIO()
        with redirect_stderr(said):
            seen = self.store.seen()
            self.assertEqual((list(seen["ids"]), list(seen["keys"]), self.store.status()), (["a"], ["b"], {"picks": 2}))
            self.assertEqual(load(self.folder / "not there.json", []), [])
        self.assertEqual(said.getvalue(), "")


class TwoAtOnce(Case):
    def talk(self):
        said = []
        return start.Talk(self.store, client(), ask=lambda prompt: "", say=said.append), said

    def test_the_menu_ticks_a_list_off_only_under_the_lock(self):
        write_json(self.store.outbox_file, WAITING)
        t, said = self.talk()
        held, mark = [], self.store.mark_sent
        with mock.patch.object(self.store, "mark_sent", lambda batch: held.append(self.store.lock_file.exists()) or mark(batch)):
            t.show("Batch: 20270210-150000", self.folder / "2027-02-10.txt")
        self.assertEqual((held, self.store.outbox()["jobs"]), ([True], []))
        write_json(self.store.outbox_file, WAITING)
        with self.store.lock():             # another search is running
            t.show("Batch: 20270210-150000", self.folder / "2027-02-10.txt")
        self.assertEqual(len(self.store.outbox()["jobs"]), 1)
        self.assertIn("not ticked off", said[-1])

    def test_a_failed_email_is_noted_under_the_lock_and_also_while_a_search_runs(self):
        held, mark = [], store_module.Store.mark_failed
        argv = ["--state-dir", str(self.folder), "--mark-failed", "b1", "--reason", "password rejected"]
        with mock.patch.object(store_module.Store, "mark_failed", lambda s, *a: held.append(s.lock_file.exists()) or mark(s, *a)):
            self.assertEqual(jobscan.main(argv), 0)
        self.assertEqual(held, [True])
        self.store.update_status(last_failure=None)
        with self.store.lock():
            self.assertEqual(jobscan.main(argv), 0)
        self.assertEqual(self.store.status()["last_failure"]["reason"], "password rejected")


class Locks(Case):
    def grow_old(self):
        hours_ago = self.store.lock_file.stat().st_mtime - 4 * 3600
        os.utime(self.store.lock_file, (hours_ago, hours_ago))

    def test_a_lock_names_its_owner(self):
        marks = []
        for _ in range(2):
            with self.store.lock():
                marks.append(self.store.lock_file.read_text().split())
            self.assertFalse(self.store.lock_file.exists())
        self.assertEqual([int(mark[0]) for mark in marks], [os.getpid()] * 2)
        self.assertNotEqual(marks[0][2], marks[1][2])

    def test_only_the_owner_takes_a_lock_away(self):
        with self.store.lock():
            self.store.lock_file.write_text("1 now another-mark")         # another program took over
        self.assertEqual(self.store.lock_file.read_text(), "1 now another-mark")
        with self.assertRaises(Busy), self.store.lock():
            pass
        self.assertEqual(self.store.lock_file.read_text(), "1 now another-mark")

    def test_an_old_lock_whose_owner_still_runs(self):
        """The computer slept for hours in the middle of a search."""
        with self.store.lock():
            self.grow_old()
            with self.assertRaises(Busy), Store(self.folder).lock():
                pass
            self.assertTrue(self.store.lock_file.exists())
        self.assertFalse(self.store.lock_file.exists())

    def test_an_old_lock_that_a_crash_left_behind(self):
        self.store.lock_file.write_text(f"{os.getpid()} now")
        self.grow_old()
        with self.store.lock():
            self.assertNotEqual(self.store.lock_file.read_text(), f"{os.getpid()} now")
        self.assertFalse(self.store.lock_file.exists())

    def test_an_old_lock_that_a_program_still_holds_on_a_mac_or_linux(self):
        """There the file could be deleted, so flock() has to say that somebody has it. A pretend one, so that this also runs on Windows."""
        asked = []

        def held(_file, how):
            asked.append(how)
            raise BlockingIOError(11, "Resource temporarily unavailable")
        self.store.lock_file.write_text(f"{os.getpid()} now")
        self.grow_old()
        next_step = mock.patch.object(store_module.os.path, "samestat", lambda one, two: self.fail("it would delete the file now"))
        with mock.patch.object(store_module, "fcntl", mock.Mock(LOCK_EX=2, LOCK_NB=4, flock=held)), next_step:
            with self.assertRaises(Busy), self.store.lock():
                self.fail("two programs at once")
        self.assertEqual((asked, self.store.lock_file.read_text()), ([6], f"{os.getpid()} now"))

    def test_a_disk_without_room_for_the_mark(self):
        with mock.patch.object(store_module.os, "write", side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError):
            with self.store.lock():
                self.fail("not without its mark")
        self.assertFalse(self.store.lock_file.exists())


class Together(Case):
    def test_all_of_it_or_nothing(self):
        one, two, new = (self.folder / name for name in ("one.txt", "two.txt", "new.txt"))
        one.write_bytes(b"a\n")
        two.write_bytes(b"b\r\n")
        with self.assertRaises(NotNoted) as said, together(one, two, new):
            write_text(one, "c\n")
            with open(two, "ab") as file:
                file.write(b"half a li")
            write_text(new, "d\n")
            raise OSError(28, "No space left on device")
        self.assertEqual((one.read_bytes(), two.read_bytes(), new.exists()), (b"a\n", b"b\r\n", False))
        self.assertEqual(str(said.exception), "Nothing was noted, and nothing has changed. The disk is full. Make some room, and try again.")
        with self.assertRaises(KeyError), together(one):
            write_text(one, "c\n")
            raise KeyError("another mistake")
        self.assertEqual(one.read_bytes(), b"a\n")

    def test_what_can_not_be_put_back_is_said(self):
        one, two = self.folder / "one.txt", self.folder / "two.txt"
        write_text(one, "a")
        held = mock.patch.object(store_module, "write_bytes", side_effect=PermissionError(13, "held"))
        with held, self.assertRaises(NotNoted) as said, together(one, two):
            one.write_bytes(b"c")
            raise PermissionError(13, "held")
        self.assertIn("only in part. Changed already: one.txt. Is one of your files open", str(said.exception))

    def test_a_write_that_fails_leaves_no_half_file(self):
        with mock.patch.object(store_module.os, "fsync", side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError):
            write_text(self.folder / "a.json", "{}")
        self.assertEqual(list(self.folder.iterdir()), [])


class Log(Case):
    def test_half_a_line_damages_no_other_one(self):
        """A full disk or a power cut left it there."""
        log = start.RunLog(self.store.log)
        log.add([{"kind": "answer", "id": "a"}], NOW)
        file, = self.store.log.iterdir()
        whole = file.read_bytes()
        file.write_bytes(whole + b'{"kind": "ans')
        log.add([{"kind": "answer", "id": "b"}, {"kind": "answer", "id": "c"}], NOW)
        self.assertEqual([x["id"] for x in log.lines(1, NOW)], ["a", "b", "c"])
        file.write_bytes(whole)
        log.add([{"kind": "answer", "id": "b"}], NOW)
        self.assertEqual(len(file.read_text(encoding="utf-8").splitlines()), 2)             # and no empty line in between


class Settings(Case):
    def test_the_email_wizard_never_leaves_half_a_settings_file(self):
        file = self.folder / "scanner-config.json"
        file.write_text('{"keywords": ["line cook"]}', encoding="utf-8")
        new = argparse.Namespace(provider="gmail", sender="sam@example.com", to=None, smtp_host=None, smtp_port=None)

        def full_disk(a, b):
            raise OSError(28, "No space left on device")
        with mock.patch.object(email_setup, "CFG", file), mock.patch.object(email_setup, "ensure_keyring", lambda: None), redirect_stdout(io.StringIO()):
            with mock.patch.object(os, "replace", full_disk), self.assertRaises(OSError):
                email_setup.configure(new)
            self.assertEqual(json.loads(file.read_text(encoding="utf-8")), {"keywords": ["line cook"]})
            email_setup.configure(new)
        self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["email"]["new"]["from"], "sam@example.com")


class Cron(Case):
    def test_the_line_for_linux_works_in_any_folder(self):
        for folder in ("kit", "Sam's kit", "100% kit", "Sam's 50% & $HOME kit"):
            said, here = [], self.folder / folder / "scanner"
            t = start.Talk(self.store, client(), ask=lambda prompt: "07:05", say=said.append)
            t.file = self.folder / "c.json"
            with mock.patch.object(start.sys, "platform", "linux"), mock.patch.object(start, "HERE", here):
                t.daily({"email": {"mode": "smtp"}})
            line = said[-1].split("\n")[1].strip()
            minute, hour, *_, command = line.split(" ", 5)
            self.assertEqual((minute, hour), ("5", "7"))
            self.assertNotRegex(command, r"(?<!\\)%")          # cron would end the command there
            self.assertEqual(shlex.split(command.replace("\\%", "%")), ["bash", str(here / "run.sh")], folder)


if __name__ == "__main__":
    unittest.main()
