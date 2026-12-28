import datetime as dt
import unittest
from email.message import EmailMessage
from unittest import mock

from helpers import NOW, Case, Web, card, client, job, posting, settings

from engine import find_employer, mailbox
from engine.report import Report
from engine.sources import BOARDS, SOURCES, Context, SourceError
from engine.sources.job_alerts import parse_linkedin

LINE = "-" * 57
ALERT = f"""Hi Sam,
Acme is hiring for a Line Cook role. This is based on your alert for "cook".
Line Cook
Acme
Chicago, IL

2 connections
View job: https://www.linkedin.com/comm/jobs/view/4000000001/?trackingId=SECRET1&otpToken=SECRET2

{LINE}

Connections Coordinator, North (Remote)
Bolt, backed by Acme
Canada
Apply with resume & profile
View job: https://www.linkedin.com/comm/jobs/view/4000000002/?otpToken=SECRET2

{LINE}

See all jobs on LinkedIn: https://www.linkedin.com/comm/jobs/search-results/?originToLandingJobPostings=4000000001,4000000002
"""


def context(web, s=None, hours=None, **over):
    s = s or settings(**over)
    return Context(s, client(web), Report(), NOW, hours)


def alert_email(body=ALERT, sender="jobalerts-noreply@linkedin.com", when=NOW):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = f"LinkedIn Job Alerts <{sender}>", "sam@example.com", "New jobs"
    m["Date"] = when
    m.set_content(body)
    m.add_alternative("<html><body>the same in HTML</body></html>", subtype="html")
    return m.as_bytes()


class Alerts(Case):
    def test_reading_one_email(self):
        self.assertEqual(parse_linkedin(ALERT), [
            ("4000000001", "Line Cook", "Acme", "Chicago, IL"),
            ("4000000002", "Connections Coordinator, North (Remote)", "Bolt, backed by Acme", "Canada")])
        self.assertEqual(parse_linkedin("Your invoice is ready"), [])

    def find(self, **alerts):
        ctx = context(Web(), job_alerts={"enabled": True, "read_from": "folder", **alerts})
        ctx.alerts_folder = self.store.alerts
        return SOURCES["job_alerts"].find(ctx), ctx.report

    def test_saved_emails(self):
        self.store.alerts.mkdir()
        now = dt.datetime.now(dt.timezone.utc)
        (self.store.alerts / "a.eml").write_bytes(alert_email(when=now))
        (self.store.alerts / "b.eml").write_bytes(alert_email(sender="someone@example.com", when=now))
        (self.store.alerts / "old.eml").write_bytes(alert_email(ALERT.replace("40000", "11111"), when=now - dt.timedelta(days=30)))
        jobs, report = self.find()
        self.assertEqual([j["id"] for j in jobs], ["linkedin:4000000001", "linkedin:4000000002"])
        self.assertNotIn("SECRET", str(jobs))       # the sign-in codes in the links are dropped
        self.assertEqual(report.problems, [])

    def test_no_emails_is_said_out_loud(self):
        self.assertIn("none arrived", self.find()[1].problems[0])

    def test_mailbox_is_only_read(self):
        class Imap:
            log = []

            def __init__(self, host, timeout):
                self.log.append(("connect", host))

            def login(self, user, password):
                self.log.append(("login", user))

            def select(self, box, readonly=False):
                self.log.append(("select", box, readonly))
                return "OK", [b"1"]

            def search(self, charset, *query):
                self.log.append(("search", *query[:2]))
                return "OK", [b"1" if "jobalerts" in query[1] else b""]

            def fetch(self, number, what):
                self.log.append(("fetch", what))
                return "OK", [(b"1", alert_email()), b")"]

            def logout(self):
                self.log.append(("logout",))
        got = mailbox.ImapBox("sam@gmail.com", "imap.gmail.com", "pw", Imap).messages(("jobalerts-noreply@linkedin.com", "x@y.z"), 2)
        self.assertEqual(len(parse_linkedin(got[0][1])), 2)
        self.assertIn(("select", '"INBOX"', True), Imap.log)
        self.assertIn(("fetch", "(BODY.PEEK[])"), Imap.log)      # PEEK leaves the mail unread
        self.assertEqual(Imap.log[-1], ("logout",))

    def test_missing_password_says_what_to_do(self):
        original, mailbox.saved_password = mailbox.saved_password, lambda address: None
        self.addCleanup(setattr, mailbox, "saved_password", original)
        s = settings(job_alerts={"enabled": True}, email={"from": "sam@gmail.com"})
        with self.assertRaisesRegex(mailbox.MailError, "can be mailbox or folder"):        # a typing mistake never opens the real mailbox
            mailbox.open_box(settings(job_alerts={"enabled": True, "read_from": "files", "address": "sam@gmail.com"}), self.store.alerts)
        made = {}
        with mock.patch.object(mailbox.imaplib, "IMAP4_SSL", lambda host, **more: made.update(more)):
            mailbox.secure("imap.example.com", 30)
        self.assertTrue(made["ssl_context"].check_hostname)          # Python's own default doesn't check who answers
        with self.assertRaisesRegex(mailbox.MailError, "no saved app password"):
            mailbox.open_box(s, self.store.alerts)

    def test_the_password_is_the_one_the_email_setup_saves(self):
        import email_setup
        import send_email
        self.assertEqual({mailbox.SERVICE}, {email_setup.SERVICE, send_email.SERVICE})


class Boards(unittest.TestCase):
    def find(self, entry, web):
        ctx = context(web, watchlist=[{"company": "Acme", **entry}])
        jobs = SOURCES["watchlist"].find(ctx)
        return jobs, ctx

    def test_greenhouse_uses_the_posting_date_not_the_edit_date(self):
        jobs, _ = self.find({"ats": "greenhouse", "slug": "acme"}, Web().add("/boards/acme/jobs", {"jobs": [
            {"id": 1, "title": "Line Cook", "location": {"name": "Chicago"}, "first_published": "2027-02-09", "updated_at": "2027-02-10",
             "absolute_url": "https://a/1", "content": "&lt;p&gt;Grill&lt;/p&gt;"}]}))
        self.assertEqual((jobs[0]["published_at"], jobs[0]["desc"], jobs[0]["company"]), ("2027-02-09", "Grill", "Acme"))

    def test_one_bad_record_never_costs_the_rest(self):
        jobs, ctx = self.find({"ats": "greenhouse", "slug": "acme"}, Web().add("/boards/acme/jobs", {"jobs": [
            {"title": "No id"}, {"id": 2, "title": "No link"}, "nonsense", {"id": 3, "title": "Good", "absolute_url": "https://a/3"}]}))
        self.assertEqual([j["title"] for j in jobs], ["Good"])
        ctx.report.finish()
        self.assertIn("3 of 4 records could not be used", ctx.report.problems[0])

    def test_lever(self):
        jobs, _ = self.find({"ats": "lever", "slug": "acme"}, Web().add("/postings/acme", [
            {"id": "x", "text": "Cook", "createdAt": 1770700000000, "hostedUrl": "https://l/x", "country": "CA", "workplaceType": "remote",
             "categories": {"location": "Remote", "commitment": "Full-time"}, "descriptionPlain": "Grill", "salaryRange": {"min": 1, "max": 2}}]))
        self.assertEqual((jobs[0]["country_hint"], jobs[0]["remote_search"], jobs[0]["published_at"][:4]), ("CA", True, "2026"))

    def test_ashby(self):
        jobs, _ = self.find({"ats": "ashby", "slug": "acme"}, Web().add("job-board/acme", {"jobs": [
            {"id": "x", "title": "Cook", "location": "Remote", "jobUrl": "https://s/x", "isRemote": True, "descriptionPlain": "Grill",
             "address": {"postalAddress": {"addressCountry": "Canada"}}, "compensation": {"compensationTierSummary": "$100K - $120K"},
             "secondaryLocations": [{"location": "Toronto"}]}]}))
        self.assertEqual((jobs[0]["salary_box"], jobs[0]["extra_loc"]), ("$100K - $120K", ["Toronto"]))

    def test_workday_stops_at_old_pages_and_reads_details(self):
        page = lambda age: {"total": 60, "jobPostings": [{"title": "Line Cook", "externalPath": f"/job/{age}", "locationsText": "2 Locations",
                                                          "postedOn": f"Posted {age} Days Ago"}]}
        web = Web().add("/jobs", page(5)).add("/job/5", {"jobPostingInfo": {"jobDescription": "<p>Grill</p>", "location": "Boston",
                                                                           "additionalLocations": ["Chicago"]}})
        jobs, ctx = self.find({"ats": "workday", "slug": "acme/careers", "host": "acme.wd5.myworkdayjobs.com"}, web)
        self.assertEqual(len(web.asked), 1)      # 5 days is well past the 2 days asked for
        self.assertTrue(any("estimated from 'Posted 5 Days Ago'" in f for f in jobs[0]["flags"]))
        self.assertEqual(BOARDS["workday"].read(jobs[0], ctx), "ok")
        self.assertEqual((jobs[0]["desc"], jobs[0]["extra_loc"]), ("Grill", ["Chicago"]))

    def test_smartrecruiters(self):
        web = Web().add("/companies/Acme/postings?", {"content": [{"id": "9", "name": "Cook", "releasedDate": "2027-02-10T01:00:00Z",
                                                                 "location": {"city": "Chicago", "country": "us", "fullLocation": "Chicago, IL, United States"}}]})
        web.add("/postings/9", {"jobAd": {"sections": {"jobDescription": {"text": "<p>Grill</p>"}, "qualifications": {"text": "Pastry"}}}})
        jobs, ctx = self.find({"ats": "smartrecruiters", "slug": "Acme"}, web)
        self.assertEqual(jobs[0]["link"], "https://jobs.smartrecruiters.com/Acme/9")
        self.assertEqual(BOARDS["smartrecruiters"].read(jobs[0], ctx), "ok")
        self.assertEqual(jobs[0]["desc"], "Grill\nPastry")

    def test_half_a_character_in_an_ad_does_not_end_the_search(self):
        """JSON allows it, but no file can hold it."""
        web = Web().add("/companies/Acme/postings?", {"content": [{"id": "9", "name": "Cook", "location": {"city": "Chicago"}}]})
        web.add("/postings/9", {"jobAd": {"sections": {"jobDescription": {"text": "<p>Grill \ud800 and fry</p>"}}}})
        jobs, ctx = self.find({"ats": "smartrecruiters", "slug": "Acme"}, web)
        self.assertEqual(BOARDS["smartrecruiters"].read(jobs[0], ctx), "ok")
        self.assertEqual(jobs[0]["desc"], "Grill \ufffd and fry")
        page = '<script type="application/ld+json">{"@type": "JobPosting", "description": "Cook \\ud800 for 80 guests.%s"}</script>' % (" Grill." * 40)
        j = job(src="breezy", desc="", title="Cook")
        self.assertEqual(BOARDS["breezy"].read(j, context(Web().add("jobs.example.com", page))), "ok")
        self.assertTrue(j["desc"].startswith("Cook \ufffd for 80 guests."))

    def test_a_page_that_describes_its_job_for_search_engines(self):
        page = """<html><script type="application/ld+json">{"@graph": [{"@type": "JobPosting", "description": "&lt;p&gt;Cook for 80 guests.&lt;/p&gt;%s",
          "employmentType": "PART_TIME", "baseSalary": {"currency": "USD", "value": {"minValue": 19, "maxValue": 22, "unitText": "HOUR"}}}]}</script>menu</html>""" % (" Grill." * 40)
        j = job(src="breezy", desc="", title="Cook")
        self.assertEqual(BOARDS["breezy"].read(j, context(Web().add("jobs.example.com", page))), "ok")
        self.assertTrue(j["desc"].startswith("Cook for 80 guests."))
        self.assertEqual((j["type"], j["salary_struct"]["min"]), ("part-time", 19))

    def test_what_came_before_a_failure_is_kept(self):
        full = [{"id": str(n), "name": f"Cook {n}", "releasedDate": "2027-02-10T01:00:00Z", "location": {"city": "Chicago"}} for n in range(100)]
        web = Web().add("/companies/Acme/postings?limit=100&offset=0", {"content": full}).add("offset=100", "", 503)
        jobs, ctx = self.find({"ats": "smartrecruiters", "slug": "Acme"}, web)
        self.assertEqual(len(jobs), 100)
        self.assertIn("gave only a part: HTTP 503", ctx.report.problems[0])
        self.assertIn("watchlist: Acme", ctx.report.incomplete)

    def test_workable_recruitee_teamtailor(self):
        jobs, _ = self.find({"ats": "workable", "slug": "acme"}, Web().add("accounts/acme", {"jobs": [
            {"shortcode": "A1", "title": "Cook", "url": "https://w/A1", "city": "Chicago", "state": "Illinois", "country": "United States",
             "published_on": "2027-02-09", "description": "<p>Grill</p>"}]}))
        self.assertEqual(jobs[0]["location"], "Chicago, Illinois, United States")
        jobs, _ = self.find({"ats": "recruitee", "slug": "acme"}, Web().add("acme.recruitee.com", {"offers": [
            {"id": 5, "title": "Cook", "careers_url": "https://r/5", "location": "Chicago", "created_at": "2027-02-09 10:00:00 UTC",
             "description": "Grill", "requirements": "Pastry", "salary": {"min": None}}]}))
        self.assertEqual((jobs[0]["desc"].split(), jobs[0]["published_at"]), (["Grill", "Pastry"], "2027-02-09 10:00:00+00:00"))
        rss = """<rss xmlns:tt="https://teamtailor.com/locations"><channel><item><title>Cook</title><description>&lt;p&gt;Grill&lt;/p&gt;</description>
          <pubDate>Tue, 09 Feb 2027 10:00:00 +0100</pubDate><link>https://t/1</link><guid>g1</guid><remoteStatus>fully</remoteStatus>
          <tt:locations><tt:location><tt:city>Chicago</tt:city><tt:country>United States</tt:country></tt:location></tt:locations></item></channel></rss>"""
        jobs, _ = self.find({"ats": "teamtailor", "host": "acme.teamtailor.com"}, Web().add("/jobs.rss", rss))
        self.assertEqual((jobs[0]["location"], jobs[0]["remote_search"], jobs[0]["desc"]), ("Chicago, United States", True, "Grill"))

    def test_a_broken_employer_is_reported(self):
        jobs, ctx = self.find({"ats": "lever", "slug": "gone"}, Web())
        self.assertEqual(jobs, [])
        self.assertIn("not found (HTTP 404), check the name", ctx.report.problems[0])


class FindEmployer(unittest.TestCase):
    def test_links(self):
        for link, want in {
                "https://boards.greenhouse.io/embed/job_board/js?for=acme": ("greenhouse", "acme"), "https://jobs.lever.co/acme/1": ("lever", "acme"),
                "https://job-boards.greenhouse.io/acme/jobs/1": ("greenhouse", "acme"), "https://jobs.ashbyhq.com/acme": ("ashby", "acme"),
                "https://acme.wd3.myworkdayjobs.com/en-US/Careers": ("workday", "acme/Careers"), "https://acme.recruitee.com/o/x": ("recruitee", "acme"),
                "https://www.governmentjobs.com/careers/seattle": ("neogov", "seattle"), "https://www.applitrack.com/d211/onlineapp/": ("applitrack", "d211"),
                "https://careers.smartrecruiters.com/Acme": ("smartrecruiters", "Acme"), "https://apply.workable.com/acme/": ("workable", "acme")}.items():
            with self.subTest(link):
                ats, fields = find_employer.recognise(link)[0]
                self.assertEqual((ats, fields["slug"]), want)

    def test_from_the_employers_own_site(self):
        web = Web().add("api.lever.co/v0/postings/acme", [{"id": "1", "text": "Nurse", "hostedUrl": "https://l/1"}])
        web.add("acme.example", '<a href="/about">About</a> <a href="/careers">Careers</a>').add("acme.example/careers", '<iframe src="https://jobs.lever.co/acme">')
        entry, jobs = find_employer.find("acme.example", "", context(web))
        self.assertEqual(entry, {"company": "acme.example", "ats": "lever", "slug": "acme"})
        self.assertEqual(len(jobs), 1)

    def test_unknown_site(self):
        web = Web().add("acme.example", "<p>We are hiring, call us</p>").add("typeaheadType=COMPANY&query=acme", [{"id": "7", "displayName": "Acme Bakeries"}])
        ctx = context(web)
        with self.assertRaisesRegex(SourceError, "doesn't use a job system"):
            find_employer.find("https://careers.acme.example", "", ctx)
        self.assertEqual(find_employer.on_linkedin("careers.acme.example/jobs", "", ctx), "Acme Bakeries")
        self.assertIsNone(find_employer.on_linkedin("https://unknown.example", "", ctx))


    def test_by_name(self):
        rows = [{"ats": "workday", "name": "Lakeside Hospital", "slug": "x", "url": "https://lakeside.wd1.myworkdayjobs.com/careers", "options": ""},
                {"ats": "workday", "name": "Lakeside Hospital of Ohio", "slug": "x", "url": "https://ohio.wd1.myworkdayjobs.com/jobs", "options": ""},
                {"ats": "successfactors", "name": "City of Lakeside", "slug": "jobs.lakeside.example", "url": "https://jobs.lakeside.example", "options": ""},
                {"ats": "lever", "name": "Hospital Supplies", "slug": "h", "url": "https://jobs.lever.co/h", "options": ""}]
        found = find_employer.by_name("lakeside hospital", rows)
        self.assertEqual([e["company"] for e in found], ["Lakeside Hospital", "Lakeside Hospital of Ohio"])
        self.assertEqual(found[0]["slug"], "lakeside/careers")
        self.assertEqual(find_employer.by_name("City of Lakeside", rows), [{"company": "City of Lakeside", "ats": "successfactors", "host": "jobs.lakeside.example"}])

    def test_an_address_that_hides_the_job_system(self):
        self.assertEqual(find_employer.behind("jobs.lakeside.example", lambda h: ("x.jobs2web.com", ["jobs.lakeside.example"], [])),
                         [("successfactors", {"host": "jobs.lakeside.example"})])
        self.assertEqual(find_employer.behind("lakeside.example", lambda h: ("lakeside.example", [], [])), [])


class PublicServices(unittest.TestCase):
    """Official job services and the job systems that cities, schools, hospitals and hotels use."""

    def test_job_bank_of_canada(self):
        feed = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry><title type="html"><![CDATA[cook]]></title>
          <link rel="alternate" href="https://www.jobbank.gc.ca/jobsearch/jobposting/12345"/><updated>2027-02-09T08:00:00Z</updated>
          <summary type="html"><![CDATA[<strong>Location:</strong> Regina (SK) <br /><strong>Employer:</strong> Prairie Diner<br /><strong>Salary:</strong> $19.50 hourly]]></summary></entry></feed>"""
        web = Web().add("jobSearchRSSfeed", feed).add("/jobposting/12345", "<main><h1>cook</h1><p>" + "Prepare meals. " * 20 + "</p></main>")
        ctx = context(web, job_banks=["canada-job-bank"], keywords=["cook"], linkedin={"searches": [{"location": "Regina, Saskatchewan, Canada"}]})
        j, = SOURCES["canada-job-bank"].find(ctx)
        self.assertEqual((j["title"], j["company"], j["location"], j["salary_box"]), ("Cook", "Prairie Diner", "Regina, SK", "$19.50 hourly"))
        self.assertIn("fprov=SK", web.asked[0])
        self.assertEqual(SOURCES["canada-job-bank"].read(j, ctx), "ok")
        self.assertIn("Prepare meals", j["desc"])

    def test_no_job_system_stays_silent_when_its_answer_changed(self):
        entry = {"company": "Acme", "slug": "acme/x", "host": "acme.example", "site": "x", "url": "https://acme.example/feed"}
        for name, board in BOARDS.items():
            for body in ({"something": "else"}, "<html><body>We moved</body></html>"):
                ctx = context(Web().add("", body))
                try:
                    board.find_at(dict(entry), ctx)
                except Exception:       # the watchlist turns every error into a problem line
                    continue
                ctx.report.finish()
                self.assertTrue(ctx.report.problems, f"{name}: {body}")

    def test_a_changed_answer_is_not_no_openings(self):
        web = Web().add("/boards/acme/jobs", {"openings": [{"id": 1, "title": "Nurse"}]})
        with self.assertRaisesRegex(SourceError, "may have changed"):
            BOARDS["greenhouse"].find_at({"company": "Acme", "slug": "acme"}, context(web))
        self.assertEqual(BOARDS["greenhouse"].find_at({"company": "Acme", "slug": "acme"}, context(Web().add("/boards/acme/jobs", {"jobs": []}))), [])
        entry, post = {"company": "Acme", "host": "a.example", "slug": "a/x"}, {"title": "Cook", "externalPath": "/job/1", "locationsText": "Leeds", "postedOn": "Posted Today"}
        self.assertEqual(len(BOARDS["workday"].find_at(entry, context(Web().add("/jobs", {"jobPostings": [post]})))), 1)        # no count, but a job
        with self.assertRaises(SourceError):
            BOARDS["workday"].find_at(entry, context(Web().add("/jobs", {"total": 20, "openings": [post]})))

    def test_nhs_jobs_and_teaching_vacancies(self):
        nhs = """<nhsJobs><vacancyDetails><id>1</id><reference>E1-26</reference><title>Porter</title><employer>Leeds Trust</employer><type>Permanent</type>
          <salary>24,000 a year</salary><postDate>2027-02-09T11:45:28.943281741</postDate><url>https://x/E1-26</url><locations><location>Leeds, LS1 3EB</location></locations></vacancyDetails></nhsJobs>"""
        s = settings(job_banks=["nhs-jobs", "teaching-vacancies"], keywords=["porter"], linkedin={"searches": [{"location": "Leeds, England", "distance": 10}]})
        j, = SOURCES["nhs-jobs"].find(context(Web().add("search_xml", nhs), s))
        self.assertEqual((j["title"], j["location"], j["published_at"], j["in_range"]), ("Porter", "Leeds, LS1 3EB", "2027-02-09T11:45:28", True))
        web = Web().add("search_xml", nhs)
        SOURCES["nhs-jobs"].find(context(web, settings(job_banks=["nhs-jobs"], keywords=["porter"], linkedin={"searches": [{"location": "Leeds Area, United Kingdom", "distance": 10}]})))
        self.assertIn("location=Leeds&", web.asked[0])          # "Leeds Area" is unknown there, and it would search somewhere else
        school = {"data": [{"title": t, "url": f"https://t/{n}", "datePosted": "2027-02-09", "description": "<p>School</p>", "hiringOrganization": {"name": "Hill School"},
                            "jobLocation": {"address": {"addressLocality": "Leeds"}}} for n, t in enumerate(["Site Porter", "Teacher of Science"])]}
        found = SOURCES["teaching-vacancies"].find(context(Web().add("page=1", school).add("page=2", {"data": []}), s))
        self.assertEqual([x["title"] for x in found], ["Site Porter"])

    def board(self, ats, entry, web):
        return BOARDS[ats].find_at({"company": "Lakeside", **entry}, context(web))

    def test_city_school_and_hotel_job_systems(self):
        city = """<rss xmlns:g="http://base.google.com/ns/1.0"><channel><item><title>CLERK (Lakeside, ON, CA, n/a)</title><description>&lt;p&gt;Counter work&lt;/p&gt;</description>
          <link>https://c/1</link><g:id>7</g:id><g:location>Lakeside, ON, CA, n/a</g:location></item></channel></rss>"""
        j, = self.board("successfactors", {"host": "jobs.lakeside.example"}, Web().add("sitemal.xml", city))
        self.assertEqual((j["title"], j["location"], j["desc"]), ("CLERK", "Lakeside, ON, CA", "Counter work"))
        county = """<rss xmlns:j="http://www.neogov.com/namespaces/JobListing"><channel><item><title>Bus Driver</title><link>https://g/2</link><description>Drive</description>
          <pubDate>Tue, 09 Feb 2027 10:00:00 GMT</pubDate><j:jobId>2</j:jobId><j:minimumSalary>24.10</j:minimumSalary><j:maximumSalary>30.00</j:maximumSalary>
          <j:salaryCurrency>USD</j:salaryCurrency><j:salaryInterval>Hour</j:salaryInterval><j:location>Transit Yard</j:location></item></channel></rss>"""
        j, = self.board("neogov", {"slug": "lakeside"}, Web().add("agency=lakeside", county))
        self.assertEqual((j["salary_struct"]["min"], j["in_range"]), ("24.10", True))        # "Transit Yard": the user knows where that is
        school = r"""<span class=\'title\'>3rd Shift Custodian <a href=\'x%3FAppliTrackJobId%3D3287%26y\'>view</a></span></td><td>2/8/2027</td><td>ASAP</td></tr>
          <tr><td><span class=\'label\'>ID:</span> 3287&nbsp;<span class=\'label\'>Location:</span> Hill High School&nbsp;</td></tr> applitrack"""
        j, = self.board("applitrack", {"slug": "d1", "place": "Lakeside, IL"}, Web().add("layoutmode=condensed", "").add("AppliTrackLayoutMode=condensed", school))
        self.assertEqual((j["title"], j["location"], j["published_at"]), ("3rd Shift Custodian", "Hill High School, Lakeside, IL", "2027-02-08"))
        hotel = {"items": [{"requisitionList": [{"Id": "5", "Title": "Cook", "PostedDate": "2027-02-09", "PrimaryLocation": "Chicago, IL, United States", "PrimaryLocationCountry": "US"}]}]}
        j, = self.board("oracle", {"host": "h.oraclecloud.com", "site": "CX"}, Web().add("recruitingCEJobRequisitions", hotel))
        self.assertEqual((j["title"], j["location"], j["link"]), ("Cook", "Chicago, IL, United States", "https://h.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/job/5"))


class LinkedInSource(unittest.TestCase):
    PLACE = [{"id": "111", "displayName": "Chicago"}]

    def web(self):
        return Web().add("typeaheadType=GEO", self.PLACE).add("typeaheadType=COMPANY", [{"id": "7", "displayName": "Lakeside University"}]).add("/jobs/search?", card(1)).add("seeMoreJobPostings", "")

    def settings(self, **li):
        return settings(keywords=["cook", "grill"], linkedin={"searches": [{"location": "Chicago"}, {"location": "Chicago", "remote": True}],
                                                             "pages": 1, **li})

    def test_plan(self):
        plan = [tag for tag, _ in SOURCES["linkedin"].plan(self.settings(employers=["Lakeside University"]))]
        self.assertEqual(plan, ["employers 1 to 1 | Chicago", "cook | Chicago", "grill | Chicago", "employers 1 to 1 | Chicago (remote)",
                                "cook | Chicago (remote)", "grill | Chicago (remote)"])

    def test_a_cut_short_run_starts_the_next_one_there(self):
        web = self.web()
        ctx = context(web, self.settings())
        original = web.__class__.__call__

        def third_time_no(self_, request, timeout=None):
            if "keywords=grill&" in request.full_url:
                self_.refusing = 1
            return original(self_, request, timeout)
        web.__class__.__call__ = third_time_no
        try:
            SOURCES["linkedin"].find(ctx)
        finally:
            web.__class__.__call__ = original
        self.assertEqual(ctx.lookups["resume"], "grill | Chicago")
        self.assertIn("1 of 4 searches were cut short", ctx.report.problems[0])
        again = context(self.web(), self.settings())
        again.lookups = dict(ctx.lookups)
        SOURCES["linkedin"].find(again)
        self.assertEqual(again.report.searches[0]["search"], "grill | Chicago")
        self.assertNotIn("resume", again.lookups)

    def test_every_search_that_found_a_job_gets_the_credit(self):
        j, = SOURCES["linkedin"].find(context(self.web(), self.settings()))
        self.assertEqual(j["found_by"], "cook | Chicago + grill | Chicago + cook | Chicago (remote) + grill | Chicago (remote)")

    def test_reading(self):
        ctx = context(self.web().add("jobPosting/1", posting(pay="$1 - $2")), self.settings())
        j = SOURCES["linkedin"].find(ctx)[0]
        self.assertEqual(SOURCES["linkedin"].read(j, ctx), "ok")
        self.assertEqual((j["desc"], j["seniority"], j["type"]), ("Grill and Pastry\n\n- Sauces", "Associate", "Full-time"))


if __name__ == "__main__":
    unittest.main()
