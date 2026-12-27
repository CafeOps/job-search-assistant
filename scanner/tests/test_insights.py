import datetime as dt
import unittest

from helpers import BASE, NOW, Case, job, settings

from engine import insights
from engine.runlog import RunLog
from engine.settings import Settings, check
from engine.sources import BOARDS

FIELDS = {name: b.fields for name, b in BOARDS.items()}


class Log(Case):
    def test_what_a_scan_writes_down(self):
        self.scan([job(found_by="cook | Chicago"), job(jid="2", title="Clerk", desc="Grill", found_by="cook | Chicago")])
        run, = self.log("run")
        self.assertEqual((run["listings"], run["picks"], run["rejected"]), (2, 1, {"title not on your list": 1}))
        picked, rejected = sorted(self.log("job"), key=lambda x: x["result"])
        self.assertEqual((picked["number"], picked["result"]), (1, "picked"))
        self.assertEqual((rejected["why"], rejected["skills"]), ("title not on your list", ["grill"]))
        self.assertNotIn("Grill and Pastry", str(self.log()))         # never the posting's text

    def test_a_changed_rule_is_written_down(self):
        self.scan([])
        self.scan([], now=NOW + dt.timedelta(days=1), min_stack_hits=3)
        self.assertEqual(self.log("settings", NOW + dt.timedelta(days=1))[0]["changed"], {"min_stack_hits": [2, 3]})

    def test_old_months_go_and_a_damaged_line_is_skipped(self):
        log = RunLog(self.folder / "log", keep_days=60)
        log.add([{"kind": "run"}], NOW - dt.timedelta(days=200))
        log.add([{"kind": "run"}], NOW)
        with open(self.folder / "log" / f"{NOW:%Y-%m}.jsonl", "a", encoding="utf-8") as f:
            f.write('{"kind": "ru')
        log.prune(NOW)
        self.assertEqual(len(log.lines(400, NOW)), 1)
        self.assertEqual(len(list((self.folder / "log").iterdir())), 1)


class Answers(Case):
    def test_reading(self):
        want = [(1, "yes", ""), (2, "no", "too junior"), (3, "applied", "")]
        self.assertEqual(insights.parse_answers(["1 yes", "2 no, too junior", "3 applied"]), want)
        self.assertEqual(insights.parse_answers(["1 yes, 2 no: too junior, 3 applied"]), want)
        with self.assertRaises(ValueError):
            insights.parse_answers(["the second one was great"])

    def test_people_leave_out_the_no(self):
        self.assertEqual(insights.parse_answers(["3 yes, 5 too far, 9 way too far, 7 no houses, 2 looks good"]),
                         [(3, "yes", ""), (5, "no", "too far"), (9, "no", "way too far"), (7, "no", "houses"), (2, "yes", "looks good")])
        self.assertEqual(insights.parse_answers(["2 no, 40 miles is too far, 3 applied"]), [(2, "no", "40 miles is too far"), (3, "applied", "")])

    def test_a_number_in_the_reason_is_not_another_job(self):
        for reason in ("40,000 is too low", "12-hour shifts", "3rd shift", "18 an hour is too low", "10 and 12 hour shifts", "band 5 too junior", "10 days a month on call", "needs 5 years"):
            self.assertEqual(insights.parse_answers([f"2 no, {reason}"]), [(2, "no", reason)])

    def test_people_answer_in_their_own_way(self):
        short = lambda text: [(number, answer) for number, answer, _ in insights.parse_answers([text])]
        for text, want in (("1 and 3 yes, 2 no", [(1, "yes"), (3, "yes"), (2, "no")]), ("1, 3 & 4 no", [(1, "no"), (3, "no"), (4, "no")]), ("1 yes 2 no 3 too far", [(1, "yes"), (2, "no"), (3, "no")]),
                           ("2 already applied, 4 I applied, 5 no, already applied", [(2, "applied"), (4, "applied"), (5, "applied")]),
                           ("1 yeah, 4 not bad, 5 not interested, 6 pretty far", [(1, "yes"), (4, "yes"), (5, "no"), (6, "no")]),
                           ("3 will apply, 4 definitely, 5 definitely not, 6 i would like this, 7 i don't like it", [(3, "yes"), (4, "yes"), (5, "no"), (6, "yes"), (7, "no")])):
            self.assertEqual(short(text), want, text)
        for unclear in ("7 what does it pay?", "3 haven't applied yet", "4 not sure", "all of them"):         # ask again, never a silent no
            with self.assertRaises(ValueError, msg=unclear):
                insights.parse_answers([unclear])

    def test_a_short_list_names_the_titles_that_came_up_a_lot(self):
        found = [job(jid=str(n), title=t, company=f"Co {n}") for n, t in enumerate(
            ["Senior Accountant", "Intermediate Accountant", "Accountant (Tax)", "Accounts Payable Clerk", "Accounts Payable Coordinator", "Accounts Payable - Night", "Welder", "Welder II", "Welder"])]
        body, _, _ = self.scan(found, keywords=["bookkeeper"], wanted_titles=["bookkeeper"], min_skills_other_titles=9)
        self.assertIn("many jobs called accounts payable (3), accountant (3). They stay out", body)
        self.assertEqual(self.store.status()["near_titles"], [["accounts payable", 3], ["accountant", 3]])
        self.assertNotIn("FEW JOBS?", self.scan(found, wanted_titles=[], keywords=["bookkeeper"])[0])

    def test_answers_belong_to_the_last_digest_that_had_picks(self):
        self.scan([job(company="Acme"), job(jid="2", company="Bolt")])
        self.scan([], now=NOW + dt.timedelta(minutes=1), exclude_companies=["Acme", "Bolt"])
        lines, said = insights.answer_lines([(2, "applied", ""), (9, "no", "")], insights.numbered_picks(self.log()))
        self.assertEqual((lines[0]["company"], lines[0]["answer"]), ("Bolt", "applied"))
        self.assertIn('"Bolt | Line Cook | https://jobs.example.com/greenhouse/2"', said[1])
        self.assertIn("no pick number 9", said[2])

    def test_answers_to_an_older_email(self):
        self.scan([job(company="Acme")])
        self.scan([job(jid="2", company="Bolt", published=(NOW + dt.timedelta(days=1)).isoformat())], now=NOW + dt.timedelta(days=1), exclude_companies=["Acme"])
        log = self.log(now=NOW + dt.timedelta(days=1))
        self.assertEqual(insights.numbered_picks(log)[1]["company"], "Bolt")
        self.assertEqual(insights.numbered_picks(log, "2027-02-10")[1]["company"], "Acme")
        self.assertEqual(insights.numbered_picks(log, "2027-02-01"), {})


class Trying(Case):
    def test_edits(self):
        raw = {"a": 1, "words": ["x", "Manager"], "contracts": {"min_months": 12}}
        new = insights.change(raw, ["a=2", "words+=y", "words-=manager", "contracts.min_months=6", "currency=CAD"])
        self.assertEqual(new, {"a": 2, "words": ["x", "y"], "contracts": {"min_months": 6}, "currency": "CAD"})
        self.assertEqual(raw["words"], ["x", "Manager"])        # the real settings are never touched
        with self.assertRaises(ValueError):
            insights.change(raw, ["make it better"])
        self.assertEqual(insights.change({"stack_terms": [["grill", "postgres"], "baking"]}, ["stack_terms-=Grill"]), {"stack_terms": ["baking"]})
        self.assertIn("Did you mean 'min_stack_hits'?", insights.show_try([], [], BASE, ["min_stack_hit=2"]))
        self.assertIn("this changes nothing", insights.show_try([], [], BASE, ["skills-=cobol"]))
        self.assertIn("only a new search can show that", insights.show_try([], [], BASE, ["keywords+=nurse"]))
        self.assertEqual(insights.change({"min_stack_hits": 3}, ["min_skills=2"]), {"min_stack_hits": 2})      # both names work

    def test_on_postings_that_were_opened(self):
        self.scan([job(title="Line Cook A", desc="Grill only"), job(jid="2", title="Line Cook B")])
        saved = [{**p} for p in self.store.saved_postings(4000)]
        self.assertEqual(len(saved), 2)
        gained, lost = insights.compare(saved, BASE, {**BASE, "min_stack_hits": 1})
        self.assertEqual(([p["title"] for p, _ in gained], lost), (["Line Cook A"], []))
        gained, lost = insights.compare(saved, BASE, {**BASE, "min_stack_hits": 4})
        self.assertEqual((gained, [p["title"] for p, _ in lost]), ([], ["Line Cook B"]))
        text = insights.show_try(saved, self.log(), BASE, ["min_stack_hits=1"])
        self.assertIn("1 more would have been picked", text)
        self.assertIn("Nothing was changed", text)

    def test_a_title_rule_shows_what_would_be_opened(self):
        raw = {**BASE, "title_exclude_seniority": ["senior"]}
        self.scan([job(title="Senior Line Cook")], title_exclude_seniority=["senior"])
        self.assertIn("? Senior Line Cook - Acme", insights.show_try([], self.log(), raw, ["title_exclude_seniority-=senior"]))

    def test_a_place_rule_does_too(self):
        self.scan([job(location="Evanston, IL")])
        self.assertIn("? Line Cook - Acme (Evanston, IL)", insights.show_try([], self.log(), BASE, ["location_words+=evanston"]))


class Report(Case):
    def test_answers_the_questions(self):
        for day in range(6):
            now = NOW + dt.timedelta(days=day)
            self.scan([job(jid=str(day), company=f"Co {day}", found_by="cook | Chicago", published=now.isoformat()),
                       job(jid=f"x{day}", company=f"Thin {day}", desc="Grill", found_by="clerk | Chicago", published=now.isoformat())], now=now)
            self.store.mark_sent(max(self.store.outbox()["batches"]), now)
        end = NOW + dt.timedelta(days=7)
        log = RunLog(self.store.log)
        log.add([{"kind": "search", "search": name, "found": n, "picks": p, "status": 200} for name, n, p in
                 (("cook | Chicago", 9, 1), ("clerk | Chicago", 40, 0)) for _ in range(5)], end)
        log.add([{"kind": "answer", "id": str(n), "company": "Meh Staffing", "answer": "no", "reason": "agency", "found_by": ""} for n in range(2)], end)
        text = insights.report(log.lines(30, end), self.store.saved_postings(4000), BASE, 30)
        self.assertIn("6 scans on 6 days", text)
        self.assertIn("cook | Chicago: 5 picks from 45 listings", text)
        self.assertIn("change or drop these first: clerk | Chicago (200 listings)", text)
        self.assertIn("min_skills alone kept out 6 with a title from your list. Too strict?", text)
        self.assertIn("0 yes, 2 no. Why not: agency (2)", text)
        self.assertIn("You said no to Meh Staffing 2 times", text)
        self.assertIn("min_skills at 1 would have added 6 jobs", text)

    def test_empty(self):
        self.assertIn("No scans yet", insights.report([], [], BASE, 30))

    def test_a_job_hidden_every_day_counts_once(self):
        for minutes in range(4):
            self.scan([job(title="Senior Line Cook")], now=NOW + dt.timedelta(minutes=minutes), title_exclude_seniority=["senior"])
        self.assertEqual(insights.summary(self.log())["hidden"], {"title too senior": 1})

    def test_bug_report_holds_nothing_personal(self):
        self.scan([job(title="Secret Title", company="Secret Co", found_by="secret keyword | Chicago")], keywords=["secret keyword"],
                  pay_floor="secret", exclude_companies=["Secret Employer"])
        status = {"last_failure": {"reason": "535 5.7.8 login failed for sam.secret@example.com (exit 1; Secret Co)"}}
        raw = {**BASE, "keywords": ["secret keyword"], "watchlist": [{"company": "Secret Employer", "ats": "lever"}], "secret note": 1}
        text = insights.bug_report(self.log(), status, raw, "2.0.0")
        self.assertNotIn("ecret", text)
        self.assertNotIn("Chicago", text)
        self.assertNotIn("sam", text)
        for word in ('"version": "2.0.0"', "a setting has a wrong value", "lever", "535 5.7.8"):
            self.assertIn(word, text)


class Advice(Case):
    """Made-up history, one line per event, the way the log keeps it."""

    def setUp(self):
        super().setUp()
        self.s, self.lines = settings(keywords=["line cook"]), []

    def add(self, kind, day, **fields):
        self.lines.append({"at": (NOW - dt.timedelta(days=30 - day)).isoformat(), "kind": kind, **fields})

    def runs(self, days, picks=1, received=20):
        for day in days:
            self.add("run", day, picks=picks, sources={"LinkedIn": {"received": received}, "Acme": {"received": 3}})

    def say(self):
        return "\n".join(insights.advice(self.lines, self.s))

    def test_a_source_that_went_silent(self):
        self.runs(range(5))
        self.runs(range(5, 8), received=0)
        self.assertIn("LinkedIn returned nothing in the last 3 scans", self.say())
        self.assertNotIn("Acme", self.say())

    def test_a_search_that_adds_nothing(self):
        for day in range(12):
            self.add("search", day, search="grill | Chicago", found=30, picks=0, only=0, status=200)
            self.add("search", day, search="reports | Chicago", found=30, picks=1, only=0, status=200)       # finds what another search finds too
            self.add("search", day, search="watchlist: City of Leeds", found=2, picks=0, only=0, status=200)
            self.add("search", day, search="line cook | Chicago", found=10, picks=1, only=1, status=200)
            self.add("search", day, search="refused | Chicago", found=0, picks=0, only=0, status=429)
        self.assertIn("The search 'grill | Chicago' went through 360 listings in 12 scans", self.say())
        self.assertNotIn("'line cook | Chicago'", self.say())
        for fine in ("refused", "reports", "City of Leeds"):    # never had a chance, has picks, was picked by hand
            self.assertNotIn(fine, self.say())

    def test_a_setting_that_hides_wanted_titles_alone(self):
        for n in range(4):
            self.add("job", n, id=str(n), title="Line Cook", company=f"Co {n}", result="rejected", why="too few of your skills")
            self.add("job", n, id=f"b{n}", title="Line Cook", company="Two reasons", result="rejected", why="under pay floor", also=["short contract"])
            self.add("job", n, id=f"c{n}", title="Truck Driver", company="Not wanted", result="rejected", why="title not on your list")
        for n in range(9):              # what the user ruled out on purpose stays ruled out
            self.add("job", n, id=f"d{n}", title="Line Cook", company="Vet", result="rejected", why="title you don't want")
        self.assertIn("One setting alone (min_skills) kept out 4 jobs", self.say())
        self.assertNotIn("title_exclude_words", self.say())
        self.assertNotIn("Two reasons", self.say())
        self.assertNotIn("Not wanted", self.say())

    def test_a_word_the_user_keeps_refusing(self):
        for n, title in enumerate(["Field Line Cook", "Field Cook, Data", "Line Cook (Field)", "Line Cook"]):
            self.add("answer", n, id=str(n), title=title, answer="no" if "Field" in title else "yes", reason="", found_by="")
        self.assertIn("You said no to 3 jobs with 'field' in the title and yes to none", self.say())
        self.assertNotIn("'data'", self.say())      # a word from their own search is never the culprit

    def test_a_skill_that_sorts_nothing(self):
        for n in range(20):
            self.add("job", n, id=str(n), title="Clerk", company=f"Co {n}", result="picked", skills=["communication"] + ["payroll"] * (n % 2))
        self.assertIn("The skill 'communication' is in nearly every posting", self.say())
        self.assertNotIn("payroll", self.say())

    def test_writing_down_an_application_is_not_a_change_of_the_rules(self):
        self.runs(range(5), picks=2)
        self.add("settings", 5, changed={"exclude_postings": [[], ["Acme | Clerk"]]})
        self.runs(range(6, 10), picks=0)
        self.assertNotIn("Undo", self.say())

    def test_what_the_last_change_did(self):
        self.runs(range(5), picks=2)
        self.add("settings", 5, changed={"pay_floor": [90000, 120000]})
        self.runs(range(6, 10), picks=0)
        self.assertIn("Since you changed pay_floor on 2027-01-16 there are 0.0 picks a scan instead of 2.0. Say: \"Undo my last change.\"", self.say())
        self.assertNotIn("120000", self.say())          # this text is emailed

    def test_listed_before(self):
        self.add("job", 10, id="linkedin:1", title="Line Cook", company="Acme Inc.", location="Chicago, IL", result="picked")
        self.assertEqual(insights.listed_before(job(src="linkedin", jid="2"), self.lines, NOW), "2027-01-21")
        self.assertIsNone(insights.listed_before(job(src="linkedin", jid="1"), self.lines, NOW))
        self.assertIsNone(insights.listed_before(job(src="linkedin", jid="2", location="Boston, MA"), self.lines, NOW))

    def test_once_a_week_in_the_digest(self):
        thin = lambda day: [job(jid=f"{day}-{n}", company=f"Co {day} {n}", desc="Grill", published=day.isoformat()) for n in range(2)]
        texts = []
        for n in range(16):
            day = NOW + dt.timedelta(days=n)
            texts.append(self.scan(thin(day), now=day)[0])
        with_advice = [n for n, text in enumerate(texts) if "ONCE A WEEK" in text]
        self.assertEqual(with_advice, [5, 12])      # after five scans, then a week later
        self.assertIn("One setting alone (min_skills) kept out", texts[5])


class Checking(unittest.TestCase):
    GOOD = {**BASE, "linkedin": {"searches": [{"location": "Chicago"}]}, "contracts": {"allowed": False}}

    def problems(self, **over):
        return "\n".join(check({**self.GOOD, **over}, FIELDS))

    def test_good_settings(self):
        self.assertEqual(self.problems(), "")

    def test_mistakes_are_named(self):
        for over, words in (({"min_stack_hit": 3}, "'min_stack_hit' is not a setting"), ({"Pay-Floor": 1}, "Did you mean 'pay_floor'?"),
                            ({"pay_floor": "lots"}, "'pay_floor' should be a number"), ({"stack_terms": {"a": 1}}, "'skills' should be a list"),
                            ({"min_skills": 9}, "No job can pass"), ({"min_skills": 1}, "'min_skills' and 'min_stack_hits' are the same setting"), ({"keywords": []}, "nothing to search"),
                            ({"watchlist": [{"company": "A", "ats": "nope"}]}, "Known: applitrack, ashby"), ({"watchlist": [{"company": "A", "ats": "workday"}]}, "missing slug, host"),
                            ({"exclude_companies": ["Current Employer Inc"]}, "Example values are still in: exclude_companies"),
                            ({"pay_prefer_pattern": "("}, "'pay_prefer_pattern' should be a valid search pattern"),
                            ({"job_alerts": {"enabled": "perhaps"}}, "'job_alerts.enabled' should be true or false"),
                            ({"linkedin": {"searches": [{"location": "Chicago"}], "pace_seconds": "five"}}, "'linkedin.pace_seconds' should be a number"),
                            ({"contracts": {"allowed": True}}, "'contracts.hourly_floor' is not set"),
                            ({"exclude_postings": ["Acme Line Cook"]}, "without a | is ignored")):
            with self.subTest(words):
                self.assertIn(words, self.problems(**over))

    def test_a_bad_value_never_stops_a_scan(self):
        s = Settings({"pay_floor": "lots", "keywords": "nurse", "min_stack_hits": "2", "pay_ceiling": "$120,000", "contracts": []})
        self.assertEqual((s.pay_floor, s.keywords, s.min_hits, s.pay_ceiling), (0, ["nurse"], 2, 120000))
        self.assertEqual(len(s.problems), 2)

    def test_off_means_off_however_it_is_written(self):
        for value, on in ((True, True), ("true", True), ("Yes", True), (False, False), ("false", False), ("off", False), (0, False), ("", False)):
            self.assertEqual(Settings({"job_alerts": {"enabled": value}}).alerts_on, on, repr(value))

    def test_the_towns_that_are_searched_count_without_location_words(self):
        s = Settings({"keywords": ["nurse"], "linkedin": {"searches": [{"location": "Leeds"}, {"location": "United Kingdom", "remote": True}]}})
        self.assertTrue(s.places.search("Leeds, England"))
        self.assertFalse(s.places.search("London, England, United Kingdom"))


if __name__ == "__main__":
    unittest.main()
