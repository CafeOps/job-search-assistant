"""Addresses, pages, feeds, mail and model answers that come from strangers."""
import datetime as dt
import io
import socket
import ssl
import unittest
import urllib.error
import urllib.parse
from email.message import EmailMessage
from unittest import mock

from helpers import NOW, Case, Web, client, job, posting, settings

import linkedin_jobs as lj
import rate_jobs
from engine import digest, mailbox
from engine.report import Report
from engine.sources import SOURCES, Context, SourceError
from engine.sources.base import fetch_json, fetch_xml, read_page


def page(body="ok", status="200 OK", more="", length=None):
    return f"HTTP/1.1 {status}\r\n{more}Content-Length: {len(body) if length is None else length}\r\n\r\n{body}".encode()


def all_of(ips):
    return [ips] if isinstance(ips, str) else list(ips)


class Sockets:
    """Stands in for the network under the real opener. hosts: name -> (the address it leads to, or a list of them, what it answers).
    An address in dead does not answer."""

    def __init__(self, hosts, dead=()):
        self.hosts, self.dead, self.sent, self.taken = hosts, dead, [], []
        self.looked, self.called, self.waited, self.named = [], [], [], []

    def look_up(self, host, port, *a, **k):
        self.looked.append(host)
        ips = self.hosts[host][0] if host in self.hosts else host
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in all_of(ips)]

    def __call__(self, address, timeout=None, *a, **k):
        self.called.append(address[0])
        self.waited.append(timeout)
        if address[0] in self.dead:
            raise ConnectionRefusedError("nobody there")
        name = address[0] if address[0] in self.hosts else next(n for n, (ips, _) in self.hosts.items() if address[0] in all_of(ips))
        ip, answer = (address[0] if address[0] != name else all_of(self.hosts[name][0])[0]), self.hosts[name][1]
        sent, taken = self.sent, self.taken

        class Answer(io.BytesIO):
            def read(self, *a):
                out = super().read(*a)
                taken.append(len(out))
                return out

            def readinto(self, room):       # how Python 3.9 reads a page
                taken.append(super().readinto(room))
                return taken[-1]

        class Sock:
            def setsockopt(self, *a): pass
            def settimeout(self, *a): pass
            def close(self): pass
            def getpeername(self): return ip, address[1]
            def sendall(self, data): sent.append(bytes(data))
            def makefile(self, *a, **k): return Answer(answer)
        return Sock()


class Fetching(unittest.TestCase):
    def get(self, url, hosts, proxies=None, dead=(), **over):
        self.net = net = Sockets(hosts, dead)

        def secure(context, sock, server_hostname=None, **k):
            net.named.append((server_hostname, context.verify_mode, context.check_hostname))
            return sock
        with mock.patch("socket.create_connection", net), mock.patch("socket.getaddrinfo", net.look_up), \
                mock.patch("urllib.request.getproxies", lambda: proxies or {}), mock.patch("urllib.request.proxy_bypass", lambda host: False), \
                mock.patch.object(ssl.SSLContext, "wrap_socket", secure):
            return lj.PoliteClient(pace=0, waits=()).get(url, **over), net.sent

    def test_only_web_addresses(self):
        for url in ("file:////somehost/share/x", "FILE:///etc/passwd", "ftp://a.example/x", "data:text/plain,hi", "no-scheme"):
            with mock.patch("os.stat", side_effect=AssertionError("the disk was touched")):
                self.assertEqual(self.get(url, {}), ((lj.NOT_ALLOWED, ""), []), url)

    def test_a_public_page_is_read(self):
        for url in ("http://jobs.example/x", "https://jobs.example/x"):
            self.assertEqual(self.get(url, {"jobs.example": ("93.184.216.34", page())})[0], (200, "ok"), url)

    def test_nothing_is_sent_to_the_own_computer_or_network(self):
        for ip in ("127.0.0.1", "10.1.2.3", "100.100.1.2", "172.31.0.1", "192.168.1.1", "169.254.169.254", "0.0.0.0", "::1", "fe80::1%4",
                   "fd00::1", "::ffff:192.168.1.1"):
            for scheme in ("http", "https"):
                got = self.get(f"{scheme}://sneaky.example/x", {"sneaky.example": (ip, page("secret"))})
                self.assertEqual(got, ((lj.NOT_ALLOWED, ""), []), ip)
                self.assertEqual(self.net.called, [], ip)       # not so much as a knock

    def test_every_way_of_writing_an_address_inside(self):
        for host in ("LocalHost", "LOCALHOST.", "a.LocalHost", "::127.0.0.1", "::10.0.0.1", "::ffff:127.0.0.1", "2002:7f00:1::", "2002:c0a8:101::1",
                     "64:ff9b::7f00:1", "64:ff9b::a00:1", "2001:0:4136:e378:8000:63bf:80ff:fffe", "192.0.2.1", "240.0.0.1",
                     "255.255.255.255", "2001:db8::1"):
            self.assertTrue(lj.private(host), host)
        # public ones, and 198.18.x.x, which proxy and VPN apps hand out in place of the real address
        for host in ("93.184.216.34", "2606:4700::1111", "::ffff:93.184.216.34", "2002:5db8:d822::", "64:ff9b::5db8:d822",
                     "2001:0:4136:e378:8000:63bf:a247:27dd", "198.18.0.5", "fc00::5", "fc00:3fff::1", "jobs.example", "localhost.example.com",
                     "m\u00fcller.de", "\u0646\u0627\u0645\u0647\u200c\u0627\u06cc.example"):
            self.assertFalse(lj.private(host), host)

    def test_a_coded_capital_in_localhost_is_no_link(self):
        for link in ("http://%4Cocalhost:8080/", "http://LOCALHOST/x", "http://%4C%4F%43%41%4C%48%4F%53%54/", "http://[::127.0.0.1]/",
                     "http://[2002:7f00:1::]/"):
            self.assertEqual(digest._address({"link": link}), "", link)

    def test_a_browser_reads_past_hidden_characters(self):
        # a soft hyphen, a zero-width space and the like. The last: letters newer than this Python may know, which a browser does
        hidden = ["local%sost" % (c + "h") for c in "\u00ad\u200b\u200c\u2060\u2064\u3164\u180e\u1806\ufe0f\ufeff\U000e0100"]
        hidden += ["127.0.0.\u00ad1", "192.168.1.\u200b1", "".join(chr(0x1CCD6 + ord(c) - ord("a")) for c in "localhost")]
        for host in hidden:
            self.assertTrue(lj.private(host), ascii(host))
            for written in (host, urllib.parse.quote(host)):
                self.assertEqual(digest._address({"link": f"http://{written}:8080/admin"}), "", ascii(written))
        for link in ("https://m\u00fcller.de/jobs", "https://m%C3%BCller.de/jobs", "https://xn--mller-kva.de/"):
            self.assertEqual(digest._address({"link": link}), link)

    def test_an_app_that_makes_up_both_kinds_of_address(self):
        hosts = {"jobs.example": (["198.18.0.5", "fc00::5"], page())}
        self.assertEqual(self.get("https://jobs.example/x", hosts)[0], (200, "ok"))

    def test_the_name_is_looked_up_once_and_the_checked_address_is_called(self):
        for scheme, named in (("http", []), ("https", [("jobs.example", ssl.CERT_REQUIRED, True)])):
            self.assertEqual(self.get(f"{scheme}://jobs.example/x", {"jobs.example": ("93.184.216.34", page())})[0], (200, "ok"))
            self.assertEqual((self.net.looked.count("jobs.example"), self.net.called, self.net.waited, self.net.named),
                             (1, ["93.184.216.34"], [30], named), scheme)      # the certificate is checked against the name
            self.assertIn(b"Host: jobs.example\r\n", self.net.sent[0])

    def test_one_address_inside_is_enough_to_refuse(self):
        for ips in (["93.184.216.34", "192.168.1.1"], ["127.0.0.1", "93.184.216.34"]):
            got = self.get("https://two.example/x", {"two.example": (ips, page("secret"))})
            self.assertEqual((got, self.net.called), (((lj.NOT_ALLOWED, ""), []), []), ips)

    def test_the_next_address_is_tried_when_one_does_not_answer(self):
        six, four = "2606:4700::1111", "93.184.216.34"      # a computer without IPv6
        hosts = {"both.example": ([six, four], page())}
        self.assertEqual(self.get("https://both.example/x", hosts, dead=[six])[0], (200, "ok"))
        self.assertEqual(self.net.called, [six, four])
        self.assertEqual(self.get("https://both.example/x", hosts, dead=[six, four])[0], (0, ""))

    def test_a_name_without_an_address_is_no_connection(self):
        with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror("no such name")), mock.patch("urllib.request.getproxies", lambda: {}):
            self.assertEqual(lj.PoliteClient(pace=0, waits=()).get("https://gone.example/x"), (0, ""))

    def test_a_forward_is_checked_too(self):
        hosts = {"jobs.example": ("93.184.216.34", page("", "302 Found", "Location: http://inside.example/x\r\n")),
                 "inside.example": ("192.168.0.2", page("secret"))}
        got, sent = self.get("http://jobs.example/x", hosts)
        self.assertEqual((got, len(sent)), ((lj.NOT_ALLOWED, ""), 1))

    def test_a_forwarding_answer_is_not_read_into_memory(self):
        for status in ("301 Moved", "302 Found", "303 See Other", "307 Temporary Redirect"):
            hosts = {"a.example": ("93.184.216.34", page("x" * 1000, status, "Location: http://b.example/x\r\n")),
                     "b.example": ("93.184.216.35", page())}
            self.assertEqual(self.get("http://a.example/x", hosts)[0], (200, "ok"), status)
            self.assertEqual(sum(self.net.taken), len("ok"), status)

    def test_a_proxy_on_the_own_network_still_works(self):
        hosts, proxies = {"10.0.0.8": ("10.0.0.8", page())}, {"http": "http://10.0.0.8:8080", "https": "http://10.0.0.8:8080"}
        for url in ("http://jobs.example/x", "https://jobs.example/x"):
            self.assertEqual(self.get(url, hosts, proxies)[0], (200, "ok"), url)
        for url in ("http://192.168.1.1/x", "https://localhost/x", "http://%31%32%37.0.0.1/x", "http://localhost./x",
                    "http://2130706433/x", "https://127.1/x", "http://0x7f.0.0.1/x", "https://127.0.0.%C2%AD1/x", "https://local%C2%ADhost/x",
                    "http://local%E2%80%8Bhost/x", "https://local\u2060host/x"):
            self.assertEqual(self.get(url, hosts, proxies), ((lj.NOT_ALLOWED, ""), []), url)

    def test_the_size_has_a_limit_and_a_cut_off_page_is_not_a_page(self):
        hosts = {"a.example": ("93.184.216.34", page("x" * 11))}
        self.assertEqual(self.get("http://a.example/", hosts, most=10)[0], (lj.TOO_BIG, ""))
        self.assertEqual(self.get("http://a.example/", hosts, most=11)[0], (200, "x" * 11))
        self.assertEqual(self.get("http://a.example/", {"a.example": ("93.184.216.34", page("half", length=9))})[0], (0, ""))
        self.assertLess(45_000_000, lj.MOST_BYTES)     # the list of employers is 21 MB, and a big employer's feed can be far more
        self.assertIn("too big", lj.explain(lj.TOO_BIG))


class Feeds(unittest.TestCase):
    def read(self, body):
        ctx = Context(settings(), client(Web().add("feed", body)), Report(), NOW)
        return fetch_xml(ctx, "https://jobs.example.com/feed")

    def test_no_document_type_however_far_down(self):
        bad = '<!DOCTYPE r [<!ENTITY a "boom">]><r>&a;</r>'
        for body in (bad, "<!--" + "x" * 6000 + "-->" + bad, '\ufeff<?xml version="1.0"?>\n<?a <!-- ?>\n' + bad + "<?b --> ?>",
                     "".join(c + "\x00" for c in bad)):
            with self.assertRaisesRegex(SourceError, "for safety"):
                self.read(body)
        with self.assertRaisesRegex(SourceError, "a web page came back"):
            self.read("<!DOCTYPE html><html><body>Hi</body></html>")

    def test_a_job_text_may_still_quote_one(self):
        root = self.read('<?xml version="1.0"?><!-- jobs --><r><d><![CDATA[<!DOCTYPE html><p>Cook</p>]]></d></r>')
        self.assertIn("Cook", root.findtext("d"))

    def test_an_address_that_is_not_opened_is_said_in_words(self):
        ctx = Context(settings(), client(Web()), Report(), NOW)
        for fetch in (fetch_json, fetch_xml):
            with self.assertRaisesRegex(SourceError, "not a public web address"):
                fetch(ctx, "file:///x")
        self.assertEqual(read_page({"link": "file:///x"}, ctx, "Acme"), "failed")
        self.assertEqual(list(ctx.report.not_read), [("Acme", lj.explain(lj.NOT_ALLOWED))])
        big = Context(settings(), mock.Mock(get=lambda *a: (lj.TOO_BIG, "")), Report(), NOW)
        with self.assertRaisesRegex(SourceError, "too big"):
            fetch_json(big, "https://jobs.example.com/feed")


class Inside(Web):
    """Refuses what the real opener refuses: a name or an address that leads into the user's own network."""

    def __call__(self, request, timeout=None):
        if "intranet." in request.full_url or "127.0.0.1" in request.full_url:
            raise lj._NotAllowed
        return super().__call__(request, timeout)


class RefusedAddresses(Case):
    TEXT = "We need a line cook for our busy kitchen: Grill and Pastry and Sauces, five shifts a week, with paid training."

    def feed(self, link, web):
        web.add("feed.example.com", f"<rss><channel><item><title>Line Cook</title><link>{link}</link>"
                                    f"<description>{self.TEXT}</description></item></channel></rss>")
        body, _, path = self.scan(web=web, watchlist=[{"company": "Acme", "ats": "feed", "url": "https://feed.example.com/rss", "place": "Chicago"}])
        return body, path.with_suffix(".html").read_text(encoding="utf-8")

    def no_link(self, body, shown):
        self.assertIn("1. Line Cook - Acme", body)
        self.assertIn("Flag: No link: the ad's address is not a public web page.", body)
        self.assertNotIn("<a ", shown)

    def test_an_address_on_this_computer_is_not_a_link(self):
        body, shown = self.feed("http://127.0.0.1/example", Inside())
        self.no_link(body, shown)
        self.assertNotIn("127.0.0.1", body + shown)
        self.assertIn(self.TEXT, next(self.store.picks.iterdir()).read_text(encoding="utf-8"))

    def test_a_name_that_leads_inside_is_not_a_link(self):
        body, shown = self.feed("http://intranet.example.com/job", Inside())
        self.no_link(body, shown)
        self.assertNotIn("intranet", body + shown)
        later = self.scan(now=NOW + dt.timedelta(days=1), dry=True)[0]       # it still waits, and the feed is not read again
        self.assertIn("1. Line Cook - Acme", later)
        self.assertNotIn("intranet", later)

    def test_the_record_keeps_the_address(self):
        """The list of applications and exclude_postings tell jobs apart by it."""
        self.feed("http://127.0.0.1/example", Inside())
        self.assertEqual(self.store.outbox()["jobs"][0]["link"], "http://127.0.0.1/example")

    def test_no_list_in_the_email_has_one(self):
        for link in ("http://192.168.1.1/x", "http://127.1/x", "http://%31%32%37.0.0.1/x", "file:///c:/x", "javascript:alert(1)", "http://[",
                     "http://127.0.0.1\\@jobs.example.com/x", "http:///127.0.0.1/x", "http://\uff11\uff12\uff17.0.0.1/x", "http://127\u30020.0.1/x",
                     "http://192.168.1.1\\admin/x", "http://127.0.0.1\\x"):
            found = [{**job(), "link": link}, {**job(title="Line Cook Too", jid="2", desc="Grill only"), "link": link}]
            body = self.scan(found, dry=True)[0]
            self.assertNotIn(link, body)
            self.assertIn("- Line Cook Too - Acme (Chicago, IL)", body)
            self.assertNotIn("\n  \n", body, link)
        self.assertIn("Link: https://jobs.example.com/greenhouse/1", self.scan([job()], dry=True)[0])


def alert(results=(), title="Line Cook"):
    m = EmailMessage()
    for line in results:
        m["Authentication-Results"] = line
    m["From"], m["Date"] = "LinkedIn <jobalerts-noreply@linkedin.com>", NOW
    m.set_content(f"{title}\nAcme\nChicago, IL\nView job: https://www.linkedin.com/jobs/view/4000000001/\n")
    return m.as_bytes()


class AlertMail(Case):
    def test_the_mail_servers_check_counts(self):
        read = lambda *results: mailbox.message_text(alert(results))[2] is not None
        self.assertTrue(read())         # saved mail often has no note at all
        self.assertTrue(read("mx.example; dkim=pass header.i=@linkedin.com; spf=fail; dmarc=pass (p=REJECT) header.from=linkedin.com"))
        self.assertTrue(read("mx.example; dkim=fail header.d=list.example; dkim=pass header.d=linkedin.com"))
        self.assertTrue(read("spf=pass (sender ok) smtp.mailfrom=linkedin.com; dkim=pass header.d=linkedin.com;dmarc=pass action=none"))
        self.assertTrue(read("mx.example; spf=pass (was softfail; dmarc=fail) smtp.mailfrom=linkedin.com; dmarc=pass"))   # a remark
        self.assertFalse(read("mx.example; spf=pass; dmarc=fail (p=REJECT) header.from=linkedin.com"))
        self.assertFalse(read("mx.example; dkim=fail header.i=@linkedin.com"))
        self.assertFalse(read("mx.example; dmarc=fail", "forged.example; dmarc=pass"))     # the sender's own note comes below
        self.assertFalse(read("bimi.mail.example; bimi=none", "dmarc.mail.example; dmarc=fail header.from=linkedin.com"))

    def test_a_forged_alert_is_skipped_and_said_out_loud(self):
        self.store.alerts.mkdir()
        (self.store.alerts / "a.eml").write_bytes(alert(["mx.example; dmarc=fail"]))
        ctx = Context(settings(job_alerts={"enabled": True, "read_from": "folder"}), client(Web()), Report(), NOW, 24 * 3650)
        ctx.alerts_folder = self.store.alerts
        self.assertEqual(SOURCES["job_alerts"].find(ctx), [])
        self.assertEqual(len(ctx.report.problems), 1)
        self.assertIn("1 skipped", ctx.report.problems[0])
        self.assertIn("straight to this mailbox", ctx.report.problems[0])
        (self.store.alerts / "b.eml").write_bytes(alert().replace(b"/jobs/view/", b"/jobs/gone/"))     # genuine, but no job in it
        ctx.report = Report()
        SOURCES["job_alerts"].find(ctx)
        self.assertEqual(len(ctx.report.problems), 2)
        self.assertIn("layout", ctx.report.problems[1])

    def test_the_folder_and_sender_cannot_add_a_mail_command(self):
        asked = []

        class Imap:
            def __init__(self, host, timeout): pass
            def login(self, user, password): pass
            def select(self, box, readonly=False): return asked.append(box) or "OK", []
            def search(self, charset, *query): return asked.append(query[1]) or "OK", [b""]
            def logout(self): pass
        mailbox.ImapBox("sam@example.com", "h", "pw", Imap, folder='My "new"\\jobs\r\nA1 DELETE INBOX').messages(['a"b@x.example'], 1)
        self.assertEqual(asked, ['"My \\"new\\"\\\\jobsA1 DELETE INBOX"', '"a\\"b@x.example"'])

    def test_linkedins_own_page_wins_over_the_email(self):
        shown = ('<h2 class="top-card-layout__title">Warehouse Packer</h2><a class="topcard__org-name-link">Real Co</a>'
                 '<span class="topcard__flavor topcard__flavor--bullet">Dallas, TX</span>') + posting()

        def read(found_by, html=shown, location="Chicago, IL (Remote)"):
            ctx = Context(settings(), client(Web().add("jobPosting/", html)), Report(), NOW)
            j = job("Head Chef", "Fake Co", location, "", src="linkedin", found_by=found_by)
            SOURCES["linkedin"].read(j, ctx)
            return j["title"], j["company"], j["location"]
        self.assertEqual(read("job alert email + cook | Chicago"), ("Warehouse Packer", "Real Co", "Dallas, TX (Remote)"))
        self.assertEqual(read("job alert email", posting()), ("Head Chef", "Fake Co", "Chicago, IL (Remote)"))   # a page without them
        self.assertEqual(read("cook | Chicago"), ("Head Chef", "Fake Co", "Chicago, IL (Remote)"))


class ModelAnswers(Case):
    def test_why_is_one_short_line_without_links(self):
        said = "Apply at http://x.example/a or www.x.example or mailto:a@x.example\u2028today "
        why = rate_jobs.read_answer("FIT: yes\nWHY: " + said + "y" * 400, "")["why"]
        self.assertTrue(why.startswith("Apply at or or today y"), why)
        self.assertEqual(len(why), rate_jobs.MOST_WHY)

    def test_a_quote_needs_three_words(self):
        checked = lambda quote, text: rate_jobs.read_answer(f"FIT: yes\nWHY: x\nQUOTE: {quote}", text)["checked"]
        self.assertFalse(checked("the", "Join the team."))
        self.assertFalse(checked("the team", "Join the team."))
        self.assertTrue(checked("Join the team", "Join the team."))
        self.assertTrue(checked("経験三年以上の方", "経験三年以上の方"))       # Japanese puts no spaces between words
        short = rate_jobs.read_answer("FIT: yes\nWHY: x\nQUOTE: the team", "Join the team.")
        said = rate_jobs.as_text([{"rating": short}], 0)
        self.assertIn("too short or not in the posting", said)

    def test_only_this_computer_is_called_this_computer(self):
        (self.folder / "jobs.json").write_text('{"jobs": []}')
        (self.folder / "about.txt").write_text("Cook.")

        def said(url):
            class Model:
                def __init__(self, *a, **k):
                    self.url, self.model = url, "m"
            with mock.patch.object(rate_jobs, "LocalModel", Model), mock.patch("sys.stderr", io.StringIO()) as err, mock.patch("sys.stdout", io.StringIO()):
                rate_jobs.main([str(self.folder / "jobs.json"), "--about", str(self.folder / "about.txt"), "--url", url])
            return "not this computer" in err.getvalue()
        for url in ("http://localhost:11434", "http://127.0.0.1:1234", "http://[::1]:8080", "http://127.0.1.1:11434", "http://127.5.6.7",
                    "http://LocalHost:1"):
            self.assertFalse(said(url), url)
        for url in ("http://localhost.evil.example", "http://localhost@evil.example", "http://192.168.1.5:11434", "http://127.0.0.1.evil.example",
                    "http://128.0.0.1"):
            self.assertTrue(said(url), url)
        for broken in ("http://[", "localhost:11434", ""):
            self.assertFalse(rate_jobs.on_this_computer(broken), broken)

    def test_the_ai_app_is_asked_over_the_web_only(self):
        secret = self.folder / "private.json"
        secret.write_text('{"api_key": "made-up"}')
        for url in (secret.as_uri(), "data:application/json,%7B%7D", "ftp://a.example/x", "localhost:11434", "http://["):
            with self.assertRaisesRegex(rate_jobs.NoAnswer, "has to start with http|Invalid IPv6", msg=url):
                rate_jobs.call(url, timeout=1)

    def test_an_endless_reply_is_not_read_whole(self):
        taken = []

        class Endless(io.BytesIO):
            def read(self, size=-1):
                assert size is not None and 0 <= size <= 1 << 20, size
                taken.append(size)
                return b" " * size
        with mock.patch.object(rate_jobs, "MOST_BYTES", 3_000_000, create=True):
            with self.assertRaisesRegex(rate_jobs.NoAnswer, "too big"):
                rate_jobs.call("http://box:1/api/tags", opener=lambda request, timeout: Endless())
        self.assertEqual(sum(taken), 3_000_001)

        def refused(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 500, "x", {}, Endless())
        with self.assertRaisesRegex(rate_jobs.NoAnswer, "HTTP 500"):
            rate_jobs.call("http://box:1/api/chat", {}, opener=refused)


if __name__ == "__main__":
    unittest.main()
