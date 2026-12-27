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

    def test_no_pay_posted(self):
        self.assertIsNone(self.judge("")[0])
        self.assertEqual(self.judge("", require_pay=True)[0], "no pay posted")


if __name__ == "__main__":
    unittest.main()
