"""Which ads are one vacancy, and which ones the user applied to. All employers are made up."""
import datetime as dt
import functools
import unittest

from helpers import NOW, Case, job, settings

from engine import insights, rules, scan as scan_module
from engine.jobs import job_key, merge_duplicates
from engine.runlog import RunLog
from engine.sources import rank

SURGICAL = ("Grill and Pastry and Sauces on the surgical ward. This is a permanent post of 37.5 hours a week on a rota of early, late and night "
            "shifts. You will care for patients before and after their operations, give medicines, record observations and support two new starters. "
            "You need a current registration and at least one year of experience on an acute ward. We offer 27 days of holiday and paid training.")
ELDERLY = ("Grill and Pastry and Sauces in elderly care. This temporary post covers a long absence and ends in the spring. You will help older "
           "people to wash, dress and move safely, talk with their families, plan discharges with social workers and lead the handover at the end "
           "of each day. Experience with dementia is useful. Weekend work is part of the job and the pay includes an allowance for it.")
NIGHTS = SURGICAL.replace("early, late and night shifts", "night shifts only")
DAYS = SURGICAL.replace("early, late and night shifts", "day shifts only")
NOTHING = ({"ids": {}, "keys": {}}, {"ids": set(), "keys": {}}, NOW.date())
NEXT_DAY = NOW + dt.timedelta(days=1)
APPLIED = ["Acme | Line Cook | https://jobs.example.com/greenhouse/1"]


def ad(desc=SURGICAL, src="greenhouse", jid="1", title="Line Cook", company="Acme", **extra):
    return job(title, company, desc=desc, src=src, jid=jid, **extra)


def other_site(desc="", jid="9", **over):
    return ad(desc, "linkedin", jid, **over)


class OneVacancyOrTwo(unittest.TestCase):
    def kept(self, *ads):
        return len(merge_duplicates([ad(), *ads], rank)[0])

    def test_ads_with_other_texts_are_not_melted(self):
        kept, dropped = merge_duplicates([ad(), other_site(ELDERLY, salary_box="$40,000 a year", type="Temporary")], rank)
        self.assertEqual((len(kept), len(dropped)), (2, 0))
        self.assertEqual((kept[0].get("salary_box"), kept[0].get("type")), (None, None))

    def test_a_copy_that_is_cut_or_laid_out_differently_is_one_job(self):
        sentences = SURGICAL.split(". ")
        for name, copy in (("cut", SURGICAL[:260] + "..."),
                           ("bullets", "<ul><li>" + "</li><li>".join(sentences) + "</li></ul>"),
                           ("a header and a footer", "About the job\n" + SURGICAL + "\n#LI-Hybrid"),
                           ("capitals and dashes", SURGICAL.upper().replace(", ", " - "))):
            self.assertEqual(self.kept(other_site(copy)), 1, name)

    def test_the_same_template_with_another_number_is_another_job(self):
        self.assertEqual(self.kept(other_site(SURGICAL.replace("37.5 hours", "22.5 hours"))), 2)

    def test_one_template_with_another_word_or_line_is_not_surely_one_job(self):
        self.assertEqual(len(merge_duplicates([ad(NIGHTS), other_site(DAYS)], rank)[0]), 2)
        self.assertEqual(self.kept(other_site(SURGICAL.replace("You will care", "Nights only. You will care"))), 2)

    def test_a_copy_whose_text_is_not_there_yet_waits_to_be_compared(self):
        self.assertEqual(self.kept(other_site("")), 2)


class TheCopyIsOpened(Case):
    def setUp(self):
        super().setUp()
        # Saved postings are kept for 30 days from the real today, and the test clock stands still.
        self.store.saved_postings = functools.partial(self.store.saved_postings, days=100000)

    def opens_as(self, text):
        """What LinkedIn's listing says once it is opened. None: it would not open."""
        source = type(scan_module.source_for("linkedin"))
        original = source.read
        source.read = lambda self_, j, ctx: "failed" if text is None else (j.update(desc=text), "ok")[1]
        self.addCleanup(setattr, source, "read", original)

    def scan_both(self, text, *employer_ads, **over):
        """The employer's ad and LinkedIn's listing, whose text is only there once it is opened."""
        self.opens_as(text)
        return self.scan([*(employer_ads or [ad()]), other_site()], max_picks=5, **over)[0]

    def test_the_same_job_is_shown_once(self):
        body = self.scan_both(SURGICAL[:260])
        self.assertEqual((body.count("Link: "), "1 found twice" in body, "Flag:" in body), (1, True, False))

    def test_another_opening_is_shown_with_a_flag(self):
        body = self.scan_both(ELDERLY)
        self.assertEqual(body.count("Link: "), 2)
        self.assertEqual(body.count("Flag: Another site has a job like this one"), 1)

    def test_a_copy_that_would_not_open_is_still_listed(self):
        body = self.scan_both(None)
        self.assertIn("COULD NOT CHECK", body)
        self.assertIn("https://jobs.example.com/linkedin/9  [the full posting could not be opened (it may be the same job as one on another site)]", body)

    def test_the_copy_of_an_applied_job_that_would_not_open_says_so(self):
        body = self.scan_both(None, exclude_postings=["Acme | Line Cook | https://jobs.example.com/greenhouse/1"])
        self.assertIn("(it may be the same job as one on another site)]", body)

    def test_a_copy_is_read_after_the_jobs_nothing_is_known_about(self):
        opened = []
        source = type(scan_module.source_for("linkedin"))
        original = source.read
        source.read = lambda self_, j, ctx: opened.append(j["id"]) or j.update(desc=SURGICAL) or "ok"
        self.addCleanup(setattr, source, "read", original)
        older = other_site(jid="7", company="Bolt", published=(NOW - dt.timedelta(hours=5)).isoformat())
        self.scan([ad(), other_site(), older], max_picks=5, max_detail_fetches=1)
        self.assertEqual(opened, ["linkedin:7"])

    def test_a_copy_that_was_left_out_hides_nothing_and_the_pick_says_why_it_was(self):
        for extra, why in ((" Salary $50,000 a year.", "under pay floor"), (" Salary $95,000 a year.", "under pay floor"),
                           (" Internal applicants only.", "internal applicants only")):
            body = self.scan_both(SURGICAL[:300], ad(SURGICAL + extra), dry=True)
            self.assertIn("Link: https://jobs.example.com/linkedin/9", body)
            self.assertIn(f"Flag: Another site's copy of this ad was left out ({why}). Check that before you apply.", body)
            self.assertIn(f"rejected: 1 {why}.", body) if "95,000" not in extra else self.assertIn("1 found twice", body)

    def test_the_other_shift_that_was_left_out_says_nothing_about_this_one(self):
        body = self.scan_both(DAYS, ad(NIGHTS + " Salary $50,000 a year."))
        self.assertNotIn("Flag:", body)

    def test_an_applied_job_does_not_hide_the_other_shift(self):
        body = self.scan_both(DAYS, ad(NIGHTS), exclude_postings=APPLIED)
        self.assertIn("Link: https://jobs.example.com/linkedin/9", body)

    def test_an_applied_job_hides_only_its_own_link_even_with_the_same_text(self):
        body = self.scan_both(SURGICAL, exclude_postings=APPLIED)
        self.assertIn("Link: https://jobs.example.com/linkedin/9", body)
        self.assertIn("Flag: You applied to a job with this title here.", body)

    def test_two_shifts_with_one_template_are_both_shown(self):
        body = self.scan_both(DAYS, ad(NIGHTS))
        self.assertEqual((body.count("Link: "), body.count("Flag: Another site has a job like this one")), (2, 1))

    def test_a_job_that_just_missed_on_two_sites_is_listed_once(self):
        low = SURGICAL + " Salary $95,000 a year."
        body = self.scan_both(low, ad(low))
        self.assertEqual((body.count("- Line Cook - Acme"), "1 under pay floor" in body, "1 found twice" in body), (1, True, True))

    def test_a_copy_of_a_pick_is_not_listed_as_just_missed(self):
        body = self.scan_both(SURGICAL, ad(SURGICAL + " Salary $95,000 a year."))
        self.assertNotIn("JUST MISSED", body)
        self.assertIn("Link: https://jobs.example.com/linkedin/9", body)

    def sent_the_day_before(self):
        _, batch, _ = self.scan([ad(NIGHTS)])
        self.store.mark_sent(batch, NOW)

    def test_a_job_sent_before_does_not_hide_another_text_on_another_site(self):
        self.sent_the_day_before()
        for text in (DAYS, ELDERLY):
            body = self.scan_both(text, ad(NIGHTS), now=NEXT_DAY, exclude_postings=APPLIED, dry=True)
            self.assertIn("Link: https://jobs.example.com/linkedin/9", body)
            self.assertIn("The text is different, so it may be another opening.", body)

    def test_a_job_sent_before_is_not_shown_again_from_another_site(self):
        self.sent_the_day_before()
        for text, employer in ((NIGHTS, [ad(NIGHTS)]), (NIGHTS[:260], [ad(NIGHTS)])):
            body = self.scan_both(text, *employer, now=NEXT_DAY, dry=True)
            self.assertNotIn("Link: ", body, text)

    def test_what_was_sent_hides_no_opening_in_another_town_or_weeks_later(self):
        _, batch, _ = self.scan([ad(NIGHTS, location="Chicago, IL")])
        self.store.mark_sent(batch, NOW)
        self.opens_as(NIGHTS + " Day shift only at our West Chicago clinic. Requisition 234.")
        for days in (1, 21):
            later = NOW + dt.timedelta(days=days)
            new = other_site(location="West Chicago, IL", published=(later - dt.timedelta(hours=9)).isoformat())
            self.assertIn("Link: ", self.scan([new], now=later, dry=True)[0], days)

    def test_two_short_ads_with_other_words_are_two_openings(self):
        _, batch, _ = self.scan([ad("Night shift only. Grill Pastry Sauces.")])
        self.store.mark_sent(batch, NOW)
        self.opens_as("Day shift only. Grill Pastry Sauces.")
        self.assertIn("Link: ", self.scan([other_site()], now=NEXT_DAY, dry=True)[0])

    def test_one_added_line_does_not_send_it_again_from_another_site(self):
        self.sent_the_day_before()
        self.opens_as("About the job. " + NIGHTS)
        body = self.scan([other_site()], now=NEXT_DAY, dry=True)[0]
        self.assertNotIn("Link: ", body)

    def test_the_employers_ad_with_an_intro_is_not_news_after_the_copy_was_sent(self):
        self.opens_as(NIGHTS)
        _, batch, _ = self.scan([other_site()])
        self.store.mark_sent(batch, NOW)
        body = self.scan([ad("Join us. " + NIGHTS), other_site()], now=NEXT_DAY, dry=True)[0]
        self.assertNotIn("Link: ", body)

    def one_left_waiting(self, src="greenhouse"):
        older = (NOW - dt.timedelta(hours=5)).isoformat()
        self.scan([ad(), ad(NIGHTS, src, "2", company="Bolt", published=older)], max_picks=1)
        self.assertEqual([j["company"] for j in self.store.outbox()["jobs"]], ["Acme", "Bolt"])
        self.store.mark_sent(max(self.store.outbox()["batches"]), NOW)

    def test_a_waiting_job_hides_its_copy_and_is_not_called_sent(self):
        self.one_left_waiting()
        self.opens_as("About the job. " + NIGHTS)
        body = self.scan([other_site(company="Bolt")], now=NEXT_DAY, max_picks=5, dry=True)[0]
        self.assertEqual(body.count("Link: "), 1)
        self.assertNotIn("You got a job", body)

    def test_another_opening_than_the_waiting_one_is_shown_and_nothing_was_sent(self):
        self.one_left_waiting()
        self.opens_as(DAYS)
        body = self.scan([other_site(company="Bolt")], now=NEXT_DAY, max_picks=5, dry=True)[0]
        self.assertEqual(body.count("Link: "), 2)
        self.assertNotIn("You got a job", body)

    def test_a_waiting_listing_under_a_new_number_is_still_one(self):
        self.opens_as(NIGHTS)
        self.one_left_waiting("linkedin")
        body = self.scan([other_site(company="Bolt")], now=NEXT_DAY, max_picks=5, dry=True)[0]
        self.assertEqual(body.count("Link: "), 1)


class Applied(Case):
    def hidden(self, line, **over):
        j = ad(**over)
        return rules.early(j, settings(exclude_postings=[line]), *NOTHING) == "already applied"

    def test_a_link_hides_one_opening_also_behind_a_title_with_a_bar(self):
        line = "City Hospital | Staff Nurse | Nights | https://jobs.example.com/greenhouse/1"
        nurse = {"title": "Staff Nurse | Nights", "company": "City Hospital"}
        self.assertTrue(self.hidden(line, **nurse))
        self.assertFalse(self.hidden(line, jid="2", **nurse))
        self.assertFalse(self.hidden(line, jid="2", title="Staff Nurse", company="City Hospital"))
        self.assertTrue(self.hidden(line + " | by post", **nurse))

    def test_a_link_typed_without_its_start(self):
        self.assertTrue(self.hidden("Acme | Line Cook | jobs.example.com/greenhouse/1/"))
        self.assertTrue(self.hidden("Acme | Line Cook | www.jobs.example.com/greenhouse/1"))

    def test_a_short_number_counts_at_that_employer_only(self):
        self.assertTrue(self.hidden("Acme Inc | Line Cook | 318", jid="318"))
        self.assertFalse(self.hidden("Bolt | Line Cook | 318", jid="318"))
        self.assertTrue(self.hidden("Acme Group | Line Cook | 4000000318", jid="4000000318"))     # no two sites count that high

    def test_no_link_and_no_number_hides_nothing(self):
        self.assertFalse(self.hidden("Acme | Line Cook |"))
        self.assertFalse(self.hidden("Acme | Line Cook | R-20931"))

    def test_the_day_of_the_sent_one_stays_when_another_also_waits(self):
        j = other_site()
        sent = {"ids": {}, "keys": {job_key(j): "2027-02-09|linkedin|aaaaaaaaaa"}}
        waiting = {"ids": set(), "keys": {job_key(j): "2027-02-10|linkedin|bbbbbbbbbb"}}
        self.assertIsNone(rules.early(j, settings(), sent, waiting, NOW.date()))
        self.assertEqual(j["like_sent"], ("2027-02-09", "aaaaaaaaaa"))

    def test_employer_and_title_alone_still_hide_the_title(self):
        self.assertTrue(self.hidden("Acme | Line Cook"))
        self.assertTrue(self.hidden("Acme | Line Cook | Remote"))
        self.assertTrue(self.hidden("Acme | Line Cook | Nights", title="Line Cook | Nights"))
        self.assertTrue(self.hidden("Acme | Line Cook | Nights | applied", title="Line Cook | Nights"))

    def test_a_note_in_third_place_still_hides_the_title(self):
        for note in ("applied", "applied 3 May 2026", "applied online", "via Indeed", "interview", "no link", "n/a", "R 20931", "Nights"):
            self.assertTrue(self.hidden("Acme | Line Cook | " + note), note)

    def test_another_opening_with_the_title_comes_with_a_flag(self):
        for line in ("Acme | Line Cook | https://jobs.example.com/greenhouse/1", "Acme | Line Cook |"):
            body = self.scan([ad(jid="2")], exclude_postings=[line], dry=True)[0]
            self.assertIn("Flag: You applied to a job with this title here. Check that this is another opening.", body, line)

    def test_the_date_of_the_answer_stays_in_the_flag(self):
        RunLog(self.store.log).add([{"kind": "answer", "answer": "applied", "id": "x", "title": "Line Cook", "company": "Acme"}], NOW - dt.timedelta(days=3))
        body = self.scan([ad(jid="2")], exclude_postings=["Acme | Line Cook | https://jobs.example.com/greenhouse/1"])[0]
        self.assertEqual(body.count("You applied to a job with this title here"), 1)
        self.assertIn("here on 2027-02-07", body)


class UnclearAnswers(unittest.TestCase):
    def read(self, text):
        return [(number, answer) for number, answer, _ in insights.parse_answers([text])]

    def test_a_question_or_another_job_is_asked_again(self):
        for text in ("1 applied?", "1 already applied?", "1 i applied elsewhere", "1 applied to another one", "1 applied to a different care home",
                     "1 and 2 applied?"):
            with self.assertRaises(ValueError, msg=text):
                insights.parse_answers([text])

    def test_no_stays_no(self):
        for text in ("1 no, applied elsewhere", "1 no, applied to a similar job", "1 no applied somewhere else", "1 no, applied there last year and never heard",
                     "1 no, applied, but for another role"):
            self.assertEqual(self.read(text), [(1, "no")], text)

    def test_a_clear_statement_is_applied(self):
        for text in ("1 applied", "1 already applied", "1 no, already applied", "1 i have applied", "1 no, applied for it last week",
                     "1 applied yesterday, fingers crossed", "1 already applied to this job", "1 already applied two weeks ago",
                     "1 I've applied to this one.", "1 applied, got an interview", "1 no, already applied through their website", "1 no, already applied there",
                     "1 no, already applied on their website", "1 no, I applied back in May", "1 no, already applied for this vacancy",
                     "1 already applied through LinkedIn", "1 already applied in May", "1 already applied there", "1 already applied thanks",
                     "1 applied, I have another interview too", "1 applied the other day"):
            self.assertEqual(self.read(text), [(1, "applied")], text)


if __name__ == "__main__":
    unittest.main()
