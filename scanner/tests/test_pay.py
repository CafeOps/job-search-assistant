import re
import unittest

from helpers import job, settings

from engine import rules
from engine.pay import find_pay, pay_label

# text -> (currency, period, yearly low, yearly high). None: no pay in there
READS = {
    "Pay $90-110k per year": (None, "year", 90000, 110000),
    "$20,000-$25,000 per month": (None, "month", 240000, 300000),
    "$50 - $60 per hour": (None, "hour", 104000, 124800),
    "$50/hr to $60/hr": (None, "hour", 104000, 124800),
    "$90,000 to $110,000 CAD": ("CAD", "year", 90000, 110000), "Salary: $50,000 TO $60,000": (None, "year", 50000, 60000),
    "Salary: 59 500,00 $ - 84 000,00 $ CAD": ("CAD", "year", 59500, 84000), "Pay: $1,800 to $2.2k per week": (None, "week", 93600, 114400),
    "US$60,000 - $70,000 per year": ("USD", "year", 60000, 70000),
    "Salary: \u00a348,000 - \u00a355,000": ("GBP", "year", 48000, 55000),
    "\u20ac4,200/month": ("EUR", "month", 50400, 50400),
    "Base salary CAD 100,000 per year": ("CAD", "year", 100000, 100000),
    "$60/hr": (None, "hour", 124800, 124800),
    "The hourly rate is $32.50.": (None, "hour", 67600, 67600),
    "$1,200 per week": (None, "week", 62400, 62400),
    "Salary $90k-$110k plus 10% bonus": (None, "year", 90000, 110000),
    # office days and hours a week are not a pay period
    "Hybrid, 2 required office days a week. Permanent. Base $90,000 to $110,000 CAD.": ("CAD", "year", 90000, 110000),
    "Base $90k-$110k. Two days per week in office.": (None, "year", 90000, 110000),
    "Pay: $28 to $34 an hour, 37.5 hours per week": (None, "hour", 54600, 66300),
    "Pay: $30/hour, 20 hours per week": (None, "hour", 31200, 31200), "Rate: $30/hour. 20-25 hrs/week": (None, "hour", 39000, 39000),
    "Salary: EUR 15,50 per hour": ("EUR", "hour", 32240, 32240), "Salary: 3.500,00 EUR per month": ("EUR", "month", 42000, 42000),
    "Salary: INR 6,00,000 per year": ("INR", "year", 600000, 600000), "Salary: 42 000 - 48 000 SEK per month": ("SEK", "month", 504000, 576000),
    "CHF 90'000 - 110'000 per year": ("CHF", "year", 90000, 110000), "Salary: 32,000 to 38,000 per annum": (None, "year", 32000, 38000),
    "Salary: \u00a330,000pa": ("GBP", "year", 30000, 30000), "\u00a312.60ph, 40 hours": ("GBP", "hour", 26208, 26208), "Pay $77,427CAD to $134,352CAD": ("CAD", "year", 77427, 134352),
    "Pay: 59 500$ - 84 000$ CAD": ("CAD", "year", 59500, 84000), "Salary: USD $124,000 - USD $329,200 /Yr": ("USD", "year", 124000, 329200),
    "Salary: \u00a331,000 - \u00a337,500 per annum pension and bonus": ("GBP", "year", 31000, 37500),
    # money that isn't the salary
    "Night shift differential: $5.50 per hour": None, "Per diem $100/day": None, "Student loan repayment up to $10,000 per year": None,
    "Per Diem RN: $55.00 - $65.00 per hour": (None, "hour", 114400, 135200),
    "Salary packaging of up to $15,900 per annum": None, "$120/day per diem": None, "Pay: \u00a3120 per shift": None,
    "Training allowance $500-$900 per year. Salary $90k-$110k per year.": (None, "year", 90000, 110000),
    "$500 to $1,000 annual learning budget. Base salary: $95,000 to $115,000": (None, "year", 95000, 115000),
    # the slash forms
    "\u00a3300 p/d": ("GBP", "day", 78000, 78000), "\u00a315.50p/h": ("GBP", "hour", 32240, 32240), "\u00a3600 p/w": ("GBP", "week", 31200, 31200),
    "\u00a332,000 P/A": ("GBP", "year", 32000, 32000), "Salary: 32,000 p/a - 38,000 p/a": (None, "year", 32000, 38000),
    # the period after both ends of a range
    "\u00a312 p.h. - \u00a314 p.h.": ("GBP", "hour", 24960, 29120),
    "\u00a330,000pa - \u00a335,000pa": ("GBP", "year", 30000, 35000), "\u00a330,000 p.a. - \u00a335,000 p.a.": ("GBP", "year", 30000, 35000),
    "\u00a312 p/h - \u00a314 p/h": ("GBP", "hour", 24960, 29120), "$25 hourly to $30 hourly": (None, "hour", 52000, 62400),
    "\u20ac3.000 monthly - \u20ac3.500 monthly": ("EUR", "month", 36000, 42000),
    "\u00a3600pw - \u00a32,600pcm": ("GBP", "week", 31200, 31200),     # two ways to pay the same, not a range
    # one figure after a decimal comma
    "\u20ac15,5/hr": ("EUR", "hour", 32240, 32240), "Salary: \u20ac45,5k - \u20ac50,5k": ("EUR", "year", 45500, 50500),
    # as German, French and Dutch ads say it
    "Bis zu 83.000 \u20ac Jahresverg\u00fctung": ("EUR", "year", 83000, 83000), "Gehalt: um die 80.000 Euro pro Jahr": ("EUR", "year", 80000, 80000),
    "zwischen 55.000 \u20ac und 65.000 \u20ac brutto j\u00e4hrlich": ("EUR", "year", 55000, 65000), "18,50 \u20ac pro Stunde": ("EUR", "hour", 38480, 38480),
    "Salaire : 45 000 \u20ac brut par an": ("EUR", "year", 45000, 45000), "\u20ac3.500 per maand": ("EUR", "month", 42000, 42000),
    "Weiterbildungsbudget von 2.000 \u20ac pro Jahr": None, "Pr\u00e4mie von 1.000 \u20ac pro Jahr": None,
    "Prime de nuit : 800 - 900 \u20ac par mois. Salaire : 3 000 \u20ac par mois.": ("EUR", "month", 36000, 36000),
    "At Prime Healthcare we offer $28.50 to $35.10 an hour.": (None, "hour", 59280, 73008),
    "Supporting 50k to 100k users": None,
    "between 100 and 200 employees": None,
    "We raised $50 million": None,
    "Manage a $500,000 budget": None,
    "Sign-on bonus of $5,000": None,
}


class Reading(unittest.TestCase):
    def test_examples(self):
        for text, want in READS.items():
            with self.subTest(text):
                p = find_pay({"desc": text}, "USD")
                got = p and (p["currency"], p["period"], p["annual_low"], p["annual_high"])
                self.assertEqual(got, want)

    def test_pay_in_the_title(self):
        self.assertEqual(find_pay({"title": "Kitchen Coordinator $22.51 a hour"})["low"], 22.51)
        self.assertIsNone(find_pay({"title": "RN - $10,000 Sign-On Bonus!"}))

    def test_starting_figure_is_marked(self):
        p = find_pay({"desc": "starting at $55,000 per year"})
        self.assertTrue(p["open_top"])
        self.assertEqual(pay_label(p), "from $55,000 a year")

    def test_extras_on_top_are_not_a_starting_figure(self):
        for text in ("$90,000 + super", "$90,000 + 12% super", "$90,000+ superannuation", "$90,000 + great benefits", "$90,000 + pension"):
            self.assertFalse(find_pay({"desc": "Salary: " + text})["open_top"], text)
        for text in ("$90,000+", "$90k+ DOE", "$90,000 + commission", "from $90,000 + super"):
            self.assertTrue(find_pay({"desc": "Salary: " + text})["open_top"], text)

    def test_full_time_figure_is_marked(self):
        for want, texts in (("fte", ("\u00a330,000 FTE", "\u00a330,000 per annum, full-time equivalent", "\u00a330,000 p.a. pro rata (FTE)",
                                     "FTE salary: \u00a330,000", "\u00a330,000 - \u00a334,000 WTE", "\u00a330,000 FTE + benefits", "\u00a330,000 FTE equivalent.",
                                     "\u00a330,000 per annum based on full time equivalent", "\u00a330,000 (based on FTE)", "\u00a32,500 pcm FTE.",
                                     "\u00a330,000 FTE (18.5 hours per week)", "\u00a330,000 FTE\n25 days holiday", "\u00a330,000 FTE (\u00a316,216 pro rata)")),
                            ("pro rata", ("\u00a330,000 pro rata", "\u00a330,000pa pro-rata", "\u00a316,216 per annum pro rata, FTE \u00a330,000")),
                            (None, ("\u00a316,216 per annum (\u00a330,000 FTE)", "\u00a316,216 per annum, FTE \u00a330,000", "0.6 FTE: \u00a318,000 a year",
                                    "\u00a330,000 a year. Pro rata holiday.", "\u00a315 an hour pro rata",
                                    "\u00a316,216 per annum (FTE equivalent \u00a330,000)", "\u00a316,216 per annum (FTE annual salary \u00a330,000)",
                                    "\u00a316,216 per annum (FTE - \u00a330,000)", "\u00a316,216 per annum (FTE circa \u00a330,000)",
                                    "\u00a316,216 per annum (FTE rate \u00a330,000)", "\u00a316,216 per annum\nFTE\n\u00a330,000",
                                    "\u00a318,000 per annum, FTE 22.5 hours per week", "\u00a318,000 per annum, WTE 3 days per week",
                                    "\u00a318,000 per annum, FTE status: part-time", "(60% FTE): \u00a318,000 per annum",
                                    "60% FTE salary: \u00a318,000 per annum", "(60% of FTE): \u00a318,000 per annum"))):
            for text in texts:
                self.assertEqual(find_pay({"desc": "Salary: " + text}, "GBP").get("full_time"), want, text)

    def test_separate_fields(self):
        p = find_pay({"salary_struct": {"min": 100000, "max": 120000, "currency": "USD", "interval": "per-year-salary"}})
        self.assertEqual((p["annual_low"], p["annual_high"]), (100000, 120000))
        p = find_pay({"salary_struct": {"min": "90,000", "max": "110,000", "interval": None}})    # text must not stop a scan
        self.assertEqual((p["annual_low"], p["annual_high"]), (90000, 110000))
        self.assertIsNone(find_pay({"salary_struct": {"min": "soon", "max": {}}}))

    def test_preferred_and_avoided_ranges(self):
        text = "US locations: $150,000 - $180,000 a year. Ontario: $110,000 - $130,000 a year."
        p = find_pay({"desc": text}, "CAD", re.compile("Ontario"), re.compile("US locations"))
        self.assertEqual(p["annual_low"], 110000)

    def test_label_uses_the_right_sign(self):
        p = find_pay({"desc": "Salary: \u00a348,000 - \u00a355,000"}, "GBP")
        self.assertEqual(pay_label(p, "GBP"), "\u00a348,000 to \u00a355,000 a year")


class Floor(unittest.TestCase):
    def judge(self, text, **over):
        j = job(desc="Grill Pastry Sauces. " + text)
        return rules.judge(j, settings(**over)), j

    def test_under_floor(self):
        why, j = self.judge("$85,000 - $95,000 a year")
        self.assertEqual(why, "under pay floor")
        self.assertIn("under your floor", j["near_miss"])

    def test_range_across_the_floor_is_kept_and_flagged(self):
        why, j = self.judge("$90,000 - $110,000 a year")
        self.assertIsNone(why)
        self.assertTrue(any("crosses your floor" in f for f in j["flags"]))

    def test_other_currency_is_not_compared(self):
        why, j = self.judge("CAD 60,000 - 70,000 a year")
        self.assertIsNone(why)
        self.assertTrue(any("not compared" in f for f in j["flags"]))

    def test_starting_figure_under_the_floor_is_kept(self):
        self.assertIsNone(self.judge("starting at $80,000 per year")[0])

    def part_time(self, text, hourly, yearly=0):
        return self.judge(text, currency="GBP", pay_floor=yearly, contracts={"allowed": True, "hourly_floor": hourly})

    def test_full_time_equivalent_is_not_divided_by_part_time_hours(self):
        why, j = self.part_time("Salary: \u00a330,000 FTE. 20 hours per week.", 20)     # 15.38 an hour, not 28.85
        self.assertEqual(why, "under hourly floor")
        why, j = self.part_time("Salary: \u00a330,000 FTE. 20 hours per week.", 15)
        self.assertIsNone(why)
        self.assertIn("full-time figure", " ".join(j["flags"]))
        self.assertIsNone(self.part_time("Salary: \u00a316,216 per annum (\u00a330,000 FTE). 20 hours per week.", 15, 25000)[0])

    def test_monthly_full_time_figure(self):
        self.assertEqual(self.part_time("Salary: \u00a32,500 pcm FTE. 20 hours per week.", 20)[0], "under hourly floor")     # 15.38 an hour

    def test_pro_rata_can_mean_either_so_the_job_stays_with_a_note(self):
        for text in ("Salary: \u00a330,000 pro rata, 20 hours per week.", "Salary: \u00a316,216 per annum, pro rata. 20 hours per week."):
            why, j = self.part_time(text, 15)
            self.assertIsNone(why, text)
            self.assertIn("full-time figure", " ".join(j["flags"]), text)
        self.assertEqual(self.part_time("\u00a330,000 pro rata. 37.5 hours per week.", 15)[1]["flags"], [])

    def test_part_time_day_rate(self):
        self.assertEqual(self.part_time("Pay: \u00a3100 per day. 7.5 hours a day, 15 hours per week.", 17)[0], "under hourly floor")     # 13.33 an hour
        why, j = self.part_time("Pay: \u00a3150 per day. 15 hours per week.", 17)
        self.assertEqual((why, j["pay"]), (None, "\u00a3150.00 a day"))
        j = job(type="Part-time", desc="Grill Pastry Sauces. Day rate: \u00a3150, 2 days a week.")
        rules.judge(j, settings(currency="GBP", pay_floor=25000))
        self.assertEqual(j["pay"], "\u00a3150.00 a day")

    def test_a_day_of_unknown_length_stays_with_a_flag(self):
        for text, yearly in (("Monday to Friday, 9am to 1pm. 20 hours a week. \u00a380 per day.", 0),
                             ("This is a part-time position. \u00a380 per day. We are open 24 hours a day.", 0),
                             ("20 hours a week. \u00a380 per day.", 25000)):
            why, j = self.part_time(text, 18, yearly)
            self.assertEqual((why, j["pay"]), (None, "\u00a380.00 a day"), text)
            self.assertIn("how long a paid day is", " ".join(j["flags"]).lower(), text)
            self.assertIsNone(rules.recheck_queued(j, settings(currency="GBP", pay_floor=yearly, contracts={"hourly_floor": 18})), text)

    def test_a_french_night_bonus_is_not_the_salary(self):
        ad = job(desc="Grill Pastry Sauces. Prime de nuit : 800 - 900 \u20ac par mois. Salaire : 3 000 \u20ac par mois.")
        self.assertIsNone(rules.judge(ad, settings(currency="EUR", pay_floor=30000)))

    def test_other_ways_to_say_how_long_a_day_is(self):
        for text in ("\u00a3100 per day (7.5 hour day).", "2 x 7.5-hour days a week at \u00a3100 per day.", "7.5hr day. \u00a3100 per day.",
                     "Two 8 hour shifts a week, \u00a3100 per day.", "Hours per day: 7.5. \u00a3100 per day."):
            self.assertEqual(self.part_time("This is a part-time position. " + text, 18)[0], "under hourly floor", text)
        why, j = self.part_time("This is a part-time position. 4 hour shifts. \u00a380 per day.", 18)     # 20 an hour
        self.assertEqual((why, j["flags"]), (None, []))

    def test_a_year_that_is_enough_needs_no_word_about_the_day(self):
        why, j = self.part_time("20 hours a week. \u00a3100 per day.", 18, 25000)
        self.assertEqual((why, j["flags"]), (None, []))

    def test_day_rate_for_a_short_day(self):
        self.assertIsNone(self.part_time("Pay: \u00a360 per day. 3 hours a day, 15 hours per week.", 15)[0])     # 20 an hour

    def test_no_pay_posted(self):
        self.assertIsNone(self.judge("")[0])
        self.assertEqual(self.judge("", require_pay=True)[0], "no pay posted")


class WhatTheWorkerPays(unittest.TestCase):
    """Money that goes the other way is never shown as the pay."""

    def pay(self, text):
        return find_pay(job(desc=text), "GBP")

    def test_a_cost_is_no_pay(self):
        for text in ("You pay \u00a335 for your DBS check", "You pay \u00a335.00 for your DBS check.", "Pay for your own DBS (\u00a338)", "New starters pay for their uniform (\u00a328)", "You'll be charged \u00a330 for your DBS", "Pay \u00a320 for your uniform",
                     "You will have to pay a \u00a350 deposit", "Pay a \u00a330 deposit for the uniform", "Pay a deposit of \u00a330", "Pay the \u00a340 uniform cost",
                     "You will need to pay a one-off registration fee of \u00a325", "Pay $99 to register", "You need to pay about $60 for the background check",
                     "You pay \u00a315 for training materials", "\u00a380 a week is deducted for accommodation", "We pay \u00a335 for your DBS check",
                     "You pay a non-refundable fee of \u00a335.", "Candidates pay a one-off charge of $40 for processing.", "Clients pay a fee of \u00a335.",
                     "To apply you pay \u00a335.", "There is a fee of \u00a320 to apply."):
            self.assertIsNone(self.pay(text), text)

    def test_the_pay_beside_a_cost_is_still_found(self):
        for text, want in (("You pay \u00a335 for your DBS check. \u00a311.50 an hour.", 11.5), ("Pay is \u00a312.50 per hour and you pay \u00a335 for your DBS check", 12.5),
                           ("\u00a312.50 per hour (uniform deposit \u00a320)", 12.5), ("\u00a312.50 per hour, \u00a335 deposit for the uniform", 12.5),
                           ("Uniform provided, \u00a312.50 per hour", 12.5), ("No joining fee \u00a312 an hour", 12), ("Weekly pay by direct deposit $18 an hour", 18),
                           ("Rate of pay \u00a312.60 for equipment operators", 12.6), ("Pay \u00a313.50 to register your interest call us", 13.5), ("Fee: \u00a3200 per day", 200),
                           ("\u00a312.50 an hour. You pay a non-refundable fee of \u00a335.", 12.5), ("Pay is \u00a312.50 an hour. You pay an application cost of \u00a335.", 12.5),
                           ("Starters pay \u00a312.50 an hour", 12.5), ("You pay 5% into the pension and we pay \u00a312.50 an hour.", 12.5)):
            self.assertEqual((self.pay(text) or {}).get("low"), want, text)


if __name__ == "__main__":
    unittest.main()
