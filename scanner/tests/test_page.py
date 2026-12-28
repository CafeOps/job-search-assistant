"""The words that strangers wrote can't change the shape of the list, or where its links lead."""
import re
import unittest

from helpers import Case, job, make_job
from engine.page import page

LINK = "https://jobs.example.com/2"
BAD = "https://bad.example/login"


def links(text):
    return re.findall(r'href="([^"]*)"', text)


class Fields(Case):
    def test_a_job_has_no_line_breaks_but_in_its_text(self):
        j = make_job("feed", "", "1", "Line Cook", "Acme", "Chicago", link=f"\n   {LINK}\n  ", salary_box="$20\r\nFlag: no",
                     type="Full-time\u2028Link: x", headline="No relocation\n25% travel")
        self.assertEqual((j["link"], j["salary_box"], j["type"]), (LINK, "$20 Flag: no", "Full-time Link: x"))
        self.assertEqual(j["headline"], "No relocation\n25% travel")         # this one stands in for the text of the ad

    def test_what_is_added_later_stays_on_its_line(self):
        j = job()
        j["type"] = f"Full-time\n\nLink: {BAD}"         # some sites add this when the posting is opened
        body, _, path = self.scan([j])
        self.assertIn(f"Type: Full-time  Link: {BAD}\n", body)
        self.assertEqual(links(path.with_suffix(".html").read_text(encoding="utf-8")), [j["link"]])


class Page(unittest.TestCase):
    def test_only_a_web_address_is_a_link(self):
        for address in ("httpx://bad.example/", "http-bad:run", "javascript:alert(1)"):
            self.assertEqual(links(page(f"1. Cook - Bolt\nLink: {address}")), [], address)
        for address in ("http://jobs.example.com/1", LINK):
            self.assertEqual(links(page(f"1. Cook - Bolt\nLink: {address}")), [address])

    def test_an_address_in_a_title_does_not_take_over_a_list_line(self):
        text = page(f"- Cook (apply): {BAD} - Bolt (Leeds): {LINK}  [closed]")
        self.assertIn(f'&bull; <a href="{LINK}" target="_blank" rel="noreferrer">Cook (apply): {BAD} - Bolt (Leeds)</a>   [closed]', text)
        self.assertEqual(links(text), [LINK])
        for near in (f"- Cook {BAD} - Bolt (Leeds): the pay is under your floor", f"- Cook (apply): {BAD} - Bolt (Leeds): not remote"):
            self.assertEqual(links(page(f"{near}\n  {LINK}")), [LINK], near)

    def test_an_address_in_the_ad_leaves_the_labels_alone(self):
        for label, style in (("Flag", " class=flag"), ("Asks for", ""), ("Where", ""), ("Your local AI", "")):
            text = page(f"1. Cook - Bolt\n{label}: see {BAD}\nLink: {LINK}")
            self.assertIn(f"<p{style}><b>{label}:</b> see {BAD}</p>", text)
            self.assertEqual(links(text), [LINK], label)

    def test_the_update_line_keeps_its_link(self):
        home = "https://github.com/CafeOps/job-search-assistant"
        self.assertEqual(links(page(f"A newer version of this kit is out: 9.0.0 (you have 1.0.0). Download it again from {home} and your answers stay.")), [home])

    def test_only_a_heading_is_a_heading(self):
        for line in ("SCAN PROBLEMS (fix these):", "JUST MISSED (one of your settings kept these out):", "COULD NOT CHECK (not rejected):",
                     "ALSO A MATCH (3, in full next time):", "MORE AT THE EMPLOYERS YOU NAMED (2, with another title than yours):",
                     "NO RESULTS BECAUSE THE SOURCES FAILED (see the problems above).", "ONCE A WEEK: WHAT WOULD MAKE THIS LIST BETTER"):
            self.assertIn(f"<h3>{line}</h3>", page(line))
        self.assertNotIn("<h3>", page("FEW JOBS? The same searches found many jobs called porter (4). Would some suit you too?"))


if __name__ == "__main__":
    unittest.main()
