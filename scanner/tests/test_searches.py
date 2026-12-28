"""The ready-made searches and the job names, with titles that employers in the US, Canada, the UK, Ireland and Australia use."""
import json
import unittest

from helpers import job

from engine import rules
from engine.occupations import title_words
from engine.settings import Settings

import start

# search -> (titles that have to count, titles that must not)
READY = {
    "care-work-england": (
        ["Care Assistant", "Health Care Assistant", "Night Carer", "Care Worker", "Support Worker", "Healthcare Support Worker", "Healthcare Support Assistant",
         "Care Support Assistant", "HCA - Nights", "Care Practitioner", "Care Companion", "Home Care Professional", "Care and Support Assistant",
         "Care & Support Assistant", "Home Care Aide", "Care Associate"],
        ["IT Support Technician", "Customer Support Advisor", "Customer Care Advisor", "Healthcare Recruitment Consultant", "Care Home Chef", "Care Coordinator",
         "Healthcare Professional"]),
    "software-and-data-remote": (
        ["Data Analyst", "Data Engineer", "Data Scientist", "Data Analytics Analyst", "BI Analyst", "Reporting Analyst", "Business Intelligence Developer",
         "Software Engineer", "Software Developer", "QA Engineer", "QA Analyst", "Software Test Engineer", "Software Tester", "Data and Analytics Analyst",
         "Data & Insights Analyst", "Data Quality Analyst"],
        ["Data Entry Clerk", "Data Center Technician", "Data Protection Officer"]),
    "office-and-reception-united-states": (
        ["Office Assistant", "Office Clerk", "Office Administrator", "Office Coordinator", "Medical Office Specialist", "Office Associate", "Office Support II",
         "Office Services Assistant", "Office Secretary", "Office Aide", "Office Generalist", "Front Office Assistant", "Receptionist", "Administrative Assistant",
         "Office Admin", "Office Admin Assistant"],
        ["Office Cleaner", "Office Furniture Installer", "Police Office Cadet"]),
    "school-support-canada": (
        ["School Secretary", "Educational Assistant", "Education Assistant", "Office Clerk", "Office Assistant", "School Office Administrator", "School Administrator",
         "School Administrative Assistant", "Office Coordinator", "Custodian", "Office Admin", "Educational Support Assistant", "Educational Aide"],
        ["Office Cleaner", "Educational Psychologist", "Education Sales Consultant"]),
    "it-support-and-systems-united-states": (
        ["System Administrator", "Systems Administrator", "IT Technician", "Service Desk Analyst", "Help Desk Technician", "IT Support Specialist"],
        ["Sales Engineer", "Sound System Installer"]),
    "retail-and-hospitality-ireland": (
        ["Sales Assistant", "Retail Assistant", "Retail Sales Associate", "Store Assistant", "Customer Assistant", "Shop Assistant", "Waitress", "Waiting Staff", "Barista"],
        ["Sales Representative", "Retail Manager", "Accounts Assistant"]),
}
# what somebody types -> (titles that count, titles that don't)
JOBS = {
    "support worker": (["Care Assistant", "Care Worker", "Healthcare Assistant", "Disability Support Worker", "Support Assistant", "Care Support Assistant"],
                       ["IT Support Officer", "Support Coordinator", "Support Clerk"]),
    "personal support worker": (["PSW - Nights", "Health Care Aide", "Home Support Worker", "Continuing Care Assistant", "Personal Care Aide", "Personal Support Assistant"],
                                ["Personal Banking Associate", "Support Coordinator"]),
    "healthcare assistant": (["HCA", "Health Care Assistant", "Care Assistant", "Healthcare Support Worker", "Healthcare Worker"], ["Healthcare Administrator", "Healthcare Recruiter"]),
    "care worker": (["Carer", "Care Assistant", "Support Worker", "Caregiver", "Care Associate"], ["Care Coordinator", "Customer Care Officer"]),
    "retail assistant": (["Sales Assistant", "Customer Assistant", "Shop Assistant", "Sales Associate", "Store Associate"], ["Retail Coordinator", "Retail Operations Officer"]),
    "warehouse associate": (["Order Picker", "Material Handler", "Storeperson", "Warehouse Operative", "Packer"], ["Store Manager", "Data Administrator"]),
    "warehouse worker": (["Storeperson"], []),
    "accounts payable clerk": (["AP Clerk", "Accounts Payable Specialist", "Purchase Ledger Clerk"], ["Accounts Manager", "Payroll Officer"]),
    "payroll clerk": (["Payroll Specialist", "Payroll Officer", "Payroll Administrator"], ["Accounts Payable Clerk"]),
    "service desk analyst": (["Help Desk Technician", "IT Support Officer", "Desktop Support Analyst", "Service Desk Engineer"], ["Data Analyst", "Business Analyst"]),
    "dental nurse": (["Trainee Dental Nurse", "Dental Assistant"], ["Staff Nurse", "Registered Nurse", "Veterinary Nurse"]),
    "veterinary nurse": (["Registered Veterinary Nurse", "Vet Nurse", "Veterinary Technician", "RVN"], ["Staff Nurse", "Dental Nurse"]),
    "vet nurse": (["Veterinary Nurse", "Vet Tech"], ["Staff Nurse"]),
    "RVN": (["Veterinary Nurse", "Vet Nurse"], ["Staff Nurse"]),
    "early years practitioner": (["Nursery Practitioner", "Early Years Educator", "Nursery Nurse", "Early Childhood Educator"],
                                 ["Nurse Practitioner", "General Practitioner", "Staff Nurse"]),
    "nursery practitioner": (["Early Years Practitioner", "Early Years Educator", "Nursery Nurse", "Childcare Practitioner", "Early Childhood Educator"],
                             ["Nurse Practitioner", "General Practitioner", "Staff Nurse"]),
    "childcare practitioner": (["Nursery Practitioner", "Early Years Practitioner", "Early Years Educator", "Nursery Nurse"],
                               ["Nurse Practitioner", "General Practitioner", "Staff Nurse"]),
    "nurse practitioner": (["Advanced Nurse Practitioner"], ["General Practitioner", "Nursery Practitioner"]),
}


class ReadyMade(unittest.TestCase):
    def test_titles_both_ways(self):
        for name, (good, bad) in READY.items():
            lane = Settings(json.loads((start.HERE.parent / "examples" / "searches" / f"{name}.json").read_text(encoding="utf-8"))).lane
            for title in good:
                self.assertTrue(lane.search(title), f"{name}: {title}")
            for title in bad:
                self.assertFalse(lane.search(title), f"{name}: {title}")

    def test_the_it_search_also_looks_for_remote_jobs(self):
        cfg = json.loads((start.HERE.parent / "examples" / "searches" / "it-support-and-systems-united-states.json").read_text(encoding="utf-8"))
        s = Settings(cfg)
        self.assertEqual(s.searches()[1], {"location": "United States", "distance": None, "remote": True})
        self.assertIsNone(rules.rejudge(job(title="Help Desk Technician", location="United States", desc="This is a fully remote role."), s))


class JobNames(unittest.TestCase):
    def test_titles_both_ways(self):
        for typed, (good, bad) in JOBS.items():
            lane = Settings({"keywords": [typed], "wanted_titles": title_words([typed])}).lane
            for title in good:
                self.assertTrue(lane.search(title), f"{typed}: {title}")
            for title in bad:
                self.assertFalse(lane.search(title), f"{typed}: {title}")


if __name__ == "__main__":
    unittest.main()
