import argparse
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import email_setup  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scanner"))
import send_email  # noqa: E402
from engine import mailbox  # noqa: E402

WORKS = {"mode": "smtp", "from": "old@example.com", "to": "old@example.com", "smtp_host": "smtp.mail.yahoo.com", "smtp_port": 465,
         "subject_prefix": "Mine"}


def args(**kw):
    base = dict(provider="gmail", sender="me@gmail.com", to=None, smtp_host=None, smtp_port=None)
    base.update(kw)
    return argparse.Namespace(**base)


def failed(cmd, check):
    """What subprocess.run does when pip says no."""
    if check:
        raise subprocess.CalledProcessError(1, cmd)
    return mock.Mock(returncode=1)


class EmailSetupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = Path(self._tmp.name) / "scanner-config.json"
        self._p = mock.patch.object(email_setup, "CFG", self.cfg)
        self._k = mock.patch.object(email_setup, "ensure_keyring", lambda: None)
        self._p.start()
        self._k.start()

    def tearDown(self):
        self._p.stop()
        self._k.stop()
        self._tmp.cleanup()

    def test_configure_without_config_writes_only_email_block(self):
        out = io.StringIO()
        with redirect_stdout(out):
            email_setup.configure(args())
        data = json.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(list(data), ["email"])
        self.assertNotIn("Toronto", json.dumps(data))
        self.assertIn("intake", out.getvalue())

    def test_configure_updates_only_email_in_existing_config(self):
        self.cfg.write_text(json.dumps({"keywords": ["x"], "email": {"subject_prefix": "Mine"}}), encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            email_setup.configure(args())
        data = json.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(data["keywords"], ["x"])
        self.assertEqual(data["email"]["subject_prefix"], "Mine")
        self.assertEqual(data["email"]["new"]["from"], "me@gmail.com")

    def on_file(self):
        return json.loads(self.cfg.read_text(encoding="utf-8"))["email"]

    def run_main(self, flag, code=0):
        """-> (what it printed, how it ended). The test email and the password store are pretended."""
        out, ended = io.StringIO(), None
        with mock.patch.object(sys, "argv", ["x", flag]), redirect_stdout(out), \
                mock.patch.object(email_setup.subprocess, "run", return_value=mock.Mock(returncode=code)), \
                mock.patch.object(email_setup, "ensure_keyring", mock.Mock), \
                mock.patch.object(email_setup, "gui_available", lambda: True), \
                mock.patch.object(email_setup, "password_box", lambda sender: "abcd"), \
                mock.patch.dict(sys.modules, keyring=mock.Mock(get_password=lambda service, name: None)):
            try:
                email_setup.main()
            except SystemExit as e:
                ended = e.code
        return out.getvalue(), ended

    def test_the_daily_email_stays_off_until_it_is_turned_on(self):
        for before in ({}, {"email": {"mode": "none", "open_list": True}}):
            self.cfg.write_text(json.dumps(before), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                email_setup.configure(args())
            self.assertEqual(self.on_file()["mode"], "none", before)
            self.run_main("--password")
            self.run_main("--test")
            self.assertEqual(self.on_file()["mode"], "none", before)
            waiting = self.on_file()
            new = waiting.pop("new")
            self.run_main("--turn-on")
            self.assertEqual(self.on_file(), {**waiting, **new, "mode": "smtp"})

    def test_an_email_through_a_mail_connector_goes_on(self):
        for mode in ("claude", "codex"):
            self.cfg.write_text(json.dumps({"email": {"mode": mode}}), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                email_setup.configure(args())           # for example to read the job alert emails
            self.assertEqual(self.on_file()["mode"], mode)
            said = out.getvalue() + self.run_main("--test")[0] + self.run_main("--test", code=1)[0]
            self.assertEqual(said.count("still goes through the mail connector"), 3, said)
            self.assertNotIn("stays off", said)
            self.assertIn("--turn-on", said)
            self.assertEqual(self.on_file()["mode"], mode)
            self.run_main("--turn-on")
            self.assertEqual(self.on_file()["mode"], "smtp")

    def configure(self, **kw):
        out = io.StringIO()
        with redirect_stdout(out):
            email_setup.configure(args(**kw))
        return out.getvalue()

    def test_a_new_setup_stays_apart_until_it_is_turned_on(self):
        private = {"mode": "claude", "to": "private@example.org"}
        first_version = {k: v for k, v in WORKS.items() if k != "mode"}
        for before, goes in ((WORKS, "still goes to old@example.com"), (first_version, "still goes to old@example.com"),
                             (private, "still goes through the mail connector")):
            self.cfg.write_text(json.dumps({"email": before}), encoding="utf-8")
            said = self.configure(to="alerts@example.org")
            self.assertIn(goes, said)
            used = self.on_file()
            earlier = {} if before is private else {"earlier": ["old@example.com"]}           # --remove finds its password there
            self.assertEqual(used.pop("new"), {"from": "me@gmail.com", "to": "alerts@example.org", "smtp_host": "smtp.gmail.com", "smtp_port": 465, **earlier})
            seen = {"from": "me@gmail.com", "smtp_host": "smtp.gmail.com"} if before is private else {}
            self.assertEqual(used, {"subject_prefix": "Job picks", **before, **seen})
            self.assertIn(goes, self.run_main("--test")[0])
            self.assertIn("--turn-on", self.run_main("--test")[0])

    def test_while_the_password_sends_nothing_the_kit_still_knows_the_new_address(self):
        for before in ({"mode": "none", "to": "sam@example.net"}, {"mode": "claude", "to": "private@example.org"}):
            self.cfg.write_text(json.dumps({"email": before}), encoding="utf-8")
            self.configure(sender="typo@gmail.com")
            self.configure()
            used = self.on_file()
            self.assertEqual((used["mode"], used["to"], used["smtp_host"]), (before["mode"], before["to"], "smtp.gmail.com"))
            with mock.patch.object(mailbox, "saved_password", lambda address: "abcd"):
                box = mailbox.open_box(argparse.Namespace(job_alerts={}, email=used), None)
            self.assertEqual(box.address, "me@gmail.com")
            with mock.patch.object(send_email.paths, "data_dir", lambda: self.cfg.parent), self.assertRaises(SystemExit):
                send_email.load_email_config()          # there is no port, so nothing can be sent with these

    def test_the_saved_password_names_its_address(self):
        for before, waits in (({"mode": "none"}, False), (WORKS, True)):
            self.cfg.write_text(json.dumps({"email": before}), encoding="utf-8")
            self.configure()
            said = self.run_main("--password")[0]
            self.assertIn("Password for me@gmail.com saved", said)
            self.assertEqual("run --configure with it first" in said, waits, said)

    def test_a_schedule_with_a_fixed_mode_sends_nothing_with_settings_nobody_confirmed(self):
        self.cfg.write_text(json.dumps({"email": {**WORKS, "mode": "none"}}), encoding="utf-8")
        self.configure()
        with mock.patch.object(send_email.paths, "data_dir", lambda: self.cfg.parent), self.assertRaises(SystemExit) as stop:
            send_email.load_email_config()                  # what scanner/run.ps1 -Mail smtp starts
        self.assertIn("not set up", str(stop.exception))

    def test_a_new_password_waits_until_it_is_turned_on(self):
        store = {(email_setup.SERVICE, "me@example.org"): "old", (email_setup.SERVICE + "-server", "me@example.org"): "old.example.org"}
        fake = mock.Mock(get_password=lambda service, name: store.get((service, name)), set_password=lambda service, name, pw: store.__setitem__((service, name), pw),
                         delete_password=lambda service, name: store.pop((service, name)))
        live = {"mode": "smtp", "from": "me@example.org", "to": "me@example.org", "smtp_host": "old.example.org", "smtp_port": 465}
        self.cfg.write_text(json.dumps({"email": {**live, "new": {**live, "smtp_host": "new.example.org"}}}), encoding="utf-8")
        with mock.patch.dict(sys.modules, keyring=fake), redirect_stdout(io.StringIO()):
            email_setup.keep_password(fake, "me@example.org", "fresh", "new.example.org")
            self.assertEqual(send_email.get_password("me@example.org", "old.example.org"), "old")           # the daily email goes on
            self.assertEqual(send_email.get_password("me@example.org", "new.example.org", test=True), "fresh")
            email_setup.turn_on()
            self.assertEqual(send_email.get_password("me@example.org", "new.example.org"), "fresh")
        self.assertEqual(sorted(service for service, _ in store), [email_setup.SERVICE, email_setup.SERVICE + "-server"])

    def test_remove_finds_the_passwords_of_earlier_addresses(self):
        store = {}
        fake = mock.Mock(get_password=lambda service, name: store.get((service, name)), set_password=lambda service, name, pw: store.__setitem__((service, name), pw),
                         delete_password=lambda service, name: store.pop((service, name)))
        said = io.StringIO()
        with mock.patch.dict(sys.modules, keyring=fake), mock.patch.object(email_setup, "ensure_keyring", lambda: fake), mock.patch.object(email_setup, "password_box", lambda sender: "abcdefgh"), \
                mock.patch.object(email_setup, "gui_available", lambda: True), redirect_stdout(said):
            for sender, on in (("one@gmail.com", True), ("two@gmail.com", False), ("three@gmail.com", True), ("four@gmail.com", False)):
                with mock.patch.object(sys, "argv", ["email_setup.py", "--configure", "--from", sender]):
                    email_setup.main()
                email_setup.save_password()
                if on:
                    email_setup.turn_on()
            self.assertEqual({name for _, name in store}, {f"{n}@gmail.com" for n in ("one", "two", "three", "four")})
            email_setup.remove()
        self.assertEqual(store, {})
        self.assertIn("Saved password removed: four@gmail.com, one@gmail.com, three@gmail.com, two@gmail.com.", said.getvalue())

    def test_an_address_from_before_the_update_is_found_too(self):
        store = {(email_setup.SERVICE, f"{n}@gmail.com"): "abcdefgh" for n in ("old", "new")}
        fake = mock.Mock(get_password=lambda service, name: store.get((service, name)), delete_password=lambda service, name: store.pop((service, name)))
        live = {"mode": "smtp", "from": "old@gmail.com", "to": "old@gmail.com", "smtp_host": "smtp.gmail.com", "smtp_port": 465}
        self.cfg.write_text(json.dumps({"email": {**live, "new": {**live, "from": "new@gmail.com"}}}), encoding="utf-8")         # as 2.2.2 wrote it
        with mock.patch.dict(sys.modules, keyring=fake), mock.patch.object(email_setup, "ensure_keyring", lambda: fake), redirect_stdout(io.StringIO()):
            email_setup.turn_on()
            email_setup.remove()
        self.assertEqual(store, {})

    def test_the_commands_it_prints_can_be_pasted(self):          # from any folder, also on a Mac, where there is no "python"
        script = Path("/My Kit") / "tools" / "email_setup.py"
        with mock.patch.object(sys, "executable", "/opt/python3"), mock.patch.object(email_setup, "ROOT", Path("/My Kit")):
            self.assertEqual(email_setup.command("--password"), f'/opt/python3 "{script}" --password')
            said = self.configure() + self.run_main("--password")[0] + self.run_main("--test")[0]
            for flag in ("--password", "--test", "--turn-on"):
                self.assertIn(email_setup.command(flag), said)
            self.assertNotIn("python tools/", said)
            out = io.StringIO()
            with mock.patch.object(email_setup.subprocess, "run", return_value=mock.Mock(returncode=0)), \
                    mock.patch.object(email_setup, "ensure_keyring", lambda: None), mock.patch.object(email_setup.importlib, "invalidate_caches"), \
                    mock.patch.object(email_setup.site, "addsitedir"), redirect_stdout(out):
                email_setup.install_deps()
            self.assertIn(email_setup.command("--configure"), out.getvalue())

    def remove_with(self, cfg, store):
        """-> what --remove says. The password store is `store`."""
        fake = mock.Mock(get_password=lambda service, name: store.get((service, name)),
                         delete_password=lambda service, name: store.pop((service, name)))
        self.cfg.write_text(json.dumps(cfg), encoding="utf-8")
        out = io.StringIO()
        with mock.patch.object(email_setup, "ensure_keyring", lambda: fake), redirect_stdout(out):
            email_setup.remove()
        return out.getvalue()

    def test_remove_says_what_it_took_out(self):
        for service in ("-new", "-server"):
            store = {(email_setup.SERVICE + service, "me@example.org"): "x"}
            said = self.remove_with({"email": {"from": "me@example.org"}}, store)
            self.assertEqual((store, said), ({}, "Saved password removed: me@example.org.\n"), service)

    def locked(self, store, *refuses):
        """A password store that says no to some of its methods."""
        def no(*args):
            raise PermissionError("no")
        ways = {"get_password": lambda service, name: store.get((service, name)), "delete_password": lambda service, name: store.pop((service, name)),
                "set_password": lambda service, name, pw: store.__setitem__((service, name), pw)}
        return mock.Mock(**{**ways, **dict.fromkeys(refuses, no)})

    def test_remove_says_when_a_password_is_still_there(self):
        self.cfg.write_text(json.dumps({"email": {"from": "me@example.org"}}), encoding="utf-8")
        for service, refuses in (("", ("delete_password",)), ("-new", ("delete_password",)), ("", ("delete_password", "get_password"))):
            store = {(email_setup.SERVICE + service, "me@example.org"): "x"}
            out = io.StringIO()
            with mock.patch.object(email_setup, "ensure_keyring", lambda: self.locked(store, *refuses)), redirect_stdout(out), \
                    self.assertRaises(SystemExit) as stop:
                email_setup.remove()
            for words in ("me@example.org", "Credential Manager", "Keychain Access", email_setup.SERVICE):
                self.assertIn(words, str(stop.exception))
            self.assertNotIn("Saved password removed", out.getvalue())
            self.assertNotIn("No saved password found", out.getvalue())

    def test_an_empty_address_is_not_looked_up(self):
        self.cfg.write_text(json.dumps({"email": {"from": ""}}), encoding="utf-8")
        out = io.StringIO()
        with mock.patch.object(email_setup, "ensure_keyring", lambda: self.locked({}, "get_password")), redirect_stdout(out):
            email_setup.remove()
        self.assertIn("No saved password found", out.getvalue())

    def test_a_waiting_password_that_cant_be_moved_keeps_it_off(self):
        live = {"mode": "smtp", "from": "me@example.org", "to": "me@example.org", "smtp_host": "old.example.org", "smtp_port": 465}
        cfg = {"email": {**live, "new": {**live, "smtp_host": "new.example.org"}}}
        store = {(email_setup.SERVICE, "me@example.org"): "old", (email_setup.SERVICE + "-server", "me@example.org"): "old.example.org",
                 (email_setup.SERVICE + "-new", "me@example.org"): "fresh"}
        before = dict(store)
        for fake in (self.locked(store, "get_password"), self.locked(store, "set_password"), None):        # None: no keyring package
            self.cfg.write_text(json.dumps(cfg), encoding="utf-8")
            out = io.StringIO()
            with mock.patch.dict(sys.modules, keyring=fake), redirect_stdout(out), self.assertRaises(SystemExit) as stop:
                email_setup.turn_on()
            self.assertIn("not turned on", str(stop.exception))
            self.assertIn(email_setup.command("--turn-on"), str(stop.exception))
            self.assertEqual((out.getvalue(), json.loads(self.cfg.read_text(encoding="utf-8")), store), ("", cfg, before))

    def test_a_store_that_refuses_half_way_leaves_the_old_email_working(self):
        live = {"mode": "smtp", "from": "me@example.org", "to": "me@example.org", "smtp_host": "old.example.org", "smtp_port": 465}
        self.cfg.write_text(json.dumps({"email": {**live, "new": {**live, "smtp_host": "new.example.org"}}}), encoding="utf-8")
        store = {(email_setup.SERVICE, "me@example.org"): "old", (email_setup.SERVICE + "-server", "me@example.org"): "old.example.org",
                 (email_setup.SERVICE + "-new", "me@example.org"): "fresh"}
        before = dict(store)

        def save(service, name, value):
            if service == email_setup.SERVICE:
                raise PermissionError
            store[service, name] = value
        fake = mock.Mock(get_password=lambda service, name: store.get((service, name)), set_password=save)
        with mock.patch.dict(sys.modules, keyring=fake), self.assertRaises(SystemExit):
            email_setup.turn_on()
        self.assertEqual(store, before)

    def test_remove_takes_the_password_of_the_alert_mailbox_too(self):
        store = {(email_setup.SERVICE, "alerts@example.org"): "x"}
        cfg = {"email": {"from": "me@example.org"}, "job_alerts": {"enabled": True, "address": "alerts@example.org"}}
        self.assertIn("Saved password removed: alerts@example.org.", self.remove_with(cfg, store))
        self.assertEqual(store, {})
        for spaced in ({"job_alerts": {"address": "alerts@example.org "}}, {"email": {"from": " alerts@example.org"}}):
            store = {(email_setup.SERVICE, "alerts@example.org"): "x"}      # the mailbox reader looks it up without the spaces
            self.assertIn("Saved password removed: alerts@example.org.", self.remove_with(spaced, store), spaced)
            self.assertEqual(store, {}, spaced)
        store = {(email_setup.SERVICE, "me@example.org "): "x"}             # saved under the name as it is written
        self.remove_with({"email": {"from": "me@example.org "}}, store)
        self.assertEqual(store, {})
        for alerts in ("yes", None, {"address": ""}):
            self.assertIn("No saved password found", self.remove_with({"email": {"from": "me@example.org"}, "job_alerts": alerts}, {}))

    def test_the_password_goes_to_no_other_server(self):
        store = {(email_setup.SERVICE, "me@gmail.com"): "abcdefgh", (email_setup.SERVICE + "-server", "me@gmail.com"): "smtp.gmail.com"}
        fake = mock.Mock(get_password=lambda service, name: store.get((service, name)))
        box = lambda host: mailbox.open_box(argparse.Namespace(job_alerts={"imap_host": host}, email={"from": "me@gmail.com"}), None)
        with mock.patch.dict(sys.modules, keyring=fake):
            self.assertEqual(send_email.get_password("me@gmail.com", "smtp.gmail.com"), "abcdefgh")
            self.assertEqual(box("imap.gmail.com").password, "abcdefgh")
            with self.assertRaises(SystemExit) as stop:
                send_email.get_password("me@gmail.com", "smtp.example.net")
            self.assertIn("Nothing was sent", str(stop.exception))
            with self.assertRaises(mailbox.MailError):
                box("imap.example.net")
            store[email_setup.SERVICE + "-server", "me@gmail.com"] = "posteo.example"
            self.assertEqual((mailbox.other_server("me@gmail.com", "posteo.example"), mailbox.other_server("me@gmail.com", "evil.example")), ("", "posteo.example"))
            del store[email_setup.SERVICE + "-server", "me@gmail.com"]          # saved with an earlier version
            self.assertEqual(send_email.get_password("me@gmail.com", "smtp.example.net"), "abcdefgh")

    def test_the_password_and_the_test_email_use_the_new_settings(self):
        self.cfg.write_text(json.dumps({"email": WORKS}), encoding="utf-8")
        self.configure()
        keyring, sent = mock.Mock(), []
        with mock.patch.object(sys, "argv", ["x", "--password"]), redirect_stdout(io.StringIO()), \
                mock.patch.object(email_setup, "ensure_keyring", lambda: keyring), \
                mock.patch.object(email_setup, "gui_available", lambda: True), \
                mock.patch.object(email_setup, "password_box", lambda sender: "abcd efgh"):
            email_setup.main()
        self.assertEqual([c.args for c in keyring.set_password.call_args_list], [(email_setup.SERVICE, "me@gmail.com", "abcdefgh"),
                                                                                 (email_setup.SERVICE + "-server", "me@gmail.com", "smtp.gmail.com")])
        digest = self.cfg.parent / "digest.txt"
        digest.write_text("Batch: 1\n", encoding="utf-8")
        with mock.patch.object(send_email.paths, "data_dir", lambda: self.cfg.parent), redirect_stdout(io.StringIO()), \
                mock.patch.object(send_email, "send", lambda email, subject, body: sent.append((email["from"], email["to"], subject))):
            for words in (["--test"], ["--digest", str(digest), "--batch", "1"]):
                with mock.patch.object(sys, "argv", ["x", *words]):
                    send_email.main()
        self.assertEqual([x[:2] for x in sent], [("me@gmail.com", "me@gmail.com"), ("old@example.com", "old@example.com")])
        self.assertTrue(all(x[2].startswith("Mine") for x in sent), sent)

    def test_the_stand_ins_of_the_example_do_not_stay(self):
        example = json.loads((Path(__file__).resolve().parents[2] / "scanner" / "config.example.json").read_text(encoding="utf-8"))
        self.cfg.write_text(json.dumps(example), encoding="utf-8")
        self.configure()
        self.assertNotIn("you@example.com", json.dumps(self.on_file()))
        self.assertEqual(self.on_file()["mode"], "none")

    def test_remove_takes_out_the_old_and_the_new_password(self):
        self.cfg.write_text(json.dumps({"email": WORKS}), encoding="utf-8")
        self.configure()
        keyring = mock.Mock(get_password=lambda service, name: None)
        with mock.patch.object(email_setup, "ensure_keyring", lambda: keyring), redirect_stdout(io.StringIO()):
            email_setup.remove()
        self.assertEqual({c.args[1] for c in keyring.delete_password.call_args_list}, {"me@gmail.com", "old@example.com"})

    def test_each_step_says_what_comes_next(self):
        out = io.StringIO()
        with redirect_stdout(out):
            email_setup.configure(args())
        self.assertIn("stays off", out.getvalue())
        self.assertIn("--password", out.getvalue())
        self.assertIn("--test", self.run_main("--password")[0])
        said, code = self.run_main("--test")
        self.assertIn("--turn-on", said)
        self.assertEqual(code, 0)
        said, code = self.run_main("--test", code=1)
        self.assertNotIn("--turn-on", said)
        self.assertIn("stays off", said)
        self.assertEqual(code, 1)
        self.assertIn("docs/06", self.run_main("--turn-on")[0])
        self.assertEqual(self.run_main("--test"), ("", 0))          # it is on already, so there is nothing to add

    def test_nothing_to_turn_on_before_the_setup(self):
        for before in (None, {"email": {"mode": "none"}}):
            if before:
                self.cfg.write_text(json.dumps(before), encoding="utf-8")
            self.assertIn("--configure", str(self.run_main("--turn-on")[1]), before)
            self.assertEqual(self.cfg.exists() and json.loads(self.cfg.read_text(encoding="utf-8")), before or False)

    def test_spaces_stripped_only_for_gmail(self):
        gmail = {"email": {"smtp_host": "smtp.gmail.com"}}
        other = {"email": {"smtp_host": "smtp.mail.yahoo.com"}}
        self.assertEqual(email_setup.clean_password(gmail, "abcd efgh ijkl mnop"), "abcdefghijklmnop")
        self.assertEqual(email_setup.clean_password(other, "abcd efgh"), "abcd efgh")


class DepsAndRefusalTests(unittest.TestCase):
    def test_missing_keyring_message(self):
        with mock.patch.dict(sys.modules, {"keyring": None}):
            with self.assertRaises(SystemExit) as cm:
                email_setup.ensure_keyring()
        msg = str(cm.exception)
        self.assertIn("--install-deps", msg)
        self.assertIn("ask the user first", msg)

    def test_configure_stops_without_keyring_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "scanner-config.json"
            with mock.patch.object(email_setup, "CFG", cfg), mock.patch.dict(sys.modules, {"keyring": None}):
                with self.assertRaises(SystemExit):
                    email_setup.configure(args())
            self.assertFalse(cfg.exists())

    def test_a_failed_install_ends_in_plain_words(self):
        with mock.patch.object(email_setup.subprocess, "run", side_effect=lambda cmd, check=False: failed(cmd, check)), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            email_setup.install_deps()
        self.assertIn("lines above say why", str(cm.exception))

    def test_password_refused_when_not_interactive(self):
        class WinVaultKeyring:
            pass
        fake = mock.Mock()
        fake.get_keyring.return_value = WinVaultKeyring()
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "scanner-config.json"
            cfg.write_text(json.dumps({"email": {"from": "me@gmail.com", "smtp_host": "smtp.gmail.com"}}),
                           encoding="utf-8")
            with mock.patch.object(email_setup, "CFG", cfg), mock.patch.dict(sys.modules, {"keyring": fake}), \
                    mock.patch.object(email_setup, "gui_available", lambda: False), \
                    mock.patch.object(email_setup, "interactive", lambda: False), \
                    mock.patch.object(email_setup, "password_box") as box:
                with self.assertRaises(SystemExit) as cm:
                    email_setup.save_password()
        self.assertFalse(box.called)
        self.assertIn("USER must run this command themselves", str(cm.exception))
        self.assertIn(email_setup.command("--password"), str(cm.exception))
        fake.set_password.assert_not_called()

    def test_no_secure_store_refused(self):
        class PlaintextKeyring:
            pass
        fake = mock.Mock()
        fake.get_keyring.return_value = PlaintextKeyring()
        with mock.patch.dict(sys.modules, {"keyring": fake}):
            with self.assertRaises(SystemExit) as cm:
                email_setup.ensure_keyring()
        self.assertIn("No secure password store", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
