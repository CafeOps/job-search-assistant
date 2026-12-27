import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import next_step  # noqa: E402

FRESH = (ROOT / "templates" / "profile" / "PROGRESS.md").read_text(encoding="utf-8")
DONE = {"setup": "done 2027-01-10", "harvest": "done (4 files)", "intake": "confirmed 2027-01-12", "rules": "confirmed 2027-01-13",
        "resume": "approved 2027-01-15", "scan": "tested 2027-01-16", "email": "verified 2027-01-17"}


def guide(**over):
    step = next_step.next_step("\n".join(f"- {k}: {v}" for k, v in {**DONE, **over}.items()))
    return step and step[1]


class NextStep(unittest.TestCase):
    def test_a_fresh_progress_file(self):
        self.assertEqual(next_step.next_step(FRESH)[1], "AGENTS.md")
        self.assertEqual(next_step.next_step(FRESH.replace("- setup: not started", "- setup: done 2027-01-10"))[1], "docs/02-document-harvest.md")

    def test_order(self):
        self.assertIsNone(guide())
        self.assertEqual(guide(intake="phase 3 of 6"), "docs/01-intake-interview.md")
        self.assertEqual(guide(resume="draft"), "docs/03-resume-rules.md")
        self.assertEqual(guide(scan="config drafted"), "docs/06-daily-scan.md")
        self.assertEqual(guide(email="scheduled 07:00"), "docs/09-tool-setup.md")

    def test_short_routes(self):
        quick = dict(harvest="skipped (quick start)", intake="quick start (phases 1, 3, 4) 2027-01-10", rules="deferred",
                     resume="imported, claims unconfirmed: x.docx")
        self.assertIsNone(guide(**quick))
        self.assertEqual(guide(**quick, scan="not set up"), "docs/06-daily-scan.md")
        self.assertIsNone(guide(scan="not wanted", email="not wanted", intake="resume only (phases 1, 3, part of 4) 2027-01-10"))
        self.assertIsNone(guide(harvest="skipped (resume only)", intake="skipped (LinkedIn only)", rules="deferred", resume="no prior resume",
                                scan="not wanted", email="not wanted"))

    def test_all_of_it_goes_on_the_next_day(self):
        jobs_first = dict(harvest="skipped (quick start)", intake="quick start (phases 1, 3, 4) 2027-01-10", resume="imported, claims unconfirmed: x.docx", scan="tested", email="verified")
        self.assertEqual(guide(**jobs_first, rules="to do"), "AGENTS.md")
        self.assertEqual(guide(**jobs_first, rules="confirmed 2027-01-11"), "docs/03-resume-rules.md")         # and the resume after that
        self.assertIsNone(guide(**{**jobs_first, "resume": "approved 2027-01-12"}, rules="confirmed 2027-01-11"))

    def test_persona_only_once_it_has_begun(self):
        self.assertIsNone(guide(persona="not started"))
        self.assertIsNone(guide(persona="declined 2027-01-10"))
        self.assertIsNone(guide(persona="positioning confirmed 2027-01-10"))
        self.assertEqual(guide(persona="interview: role 2 of 4"), "docs/persona/README.md")

    def test_a_persona_build_holds_the_interview(self):
        text = "- setup: done\n- harvest: done (4 files)\n- intake: not started\n- persona: sweep done 2027-01-10 (4 sources)\n- rules: not started\n"
        self.assertEqual(next_step.next_step(text)[1], "docs/persona/README.md")

    def test_new_user(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("a new user", next_step.describe(d))

    def test_someone_who_started_without_an_ai(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "scanner-config.json").write_text('{"keywords": ["nurse"]}', encoding="utf-8")       # written by hand
            self.assertIn("already finds jobs", next_step.describe(d))
            (Path(d) / "scanner-config.json").write_text('{"_answers": {}}', encoding="utf-8")
            self.assertIn("already finds jobs", next_step.describe(d))
            (Path(d) / "PROGRESS.md").write_text(FRESH, encoding="utf-8")       # the empty profile files are there now, and nothing has begun
            self.assertIn("already finds jobs", next_step.describe(d))
        self.assertIn("resume", next_step.next_step("\n".join(f"- {k}: {'needs review' if k == 'resume' else v}" for k, v in DONE.items()))[0])

    def test_the_five_questions_are_not_the_whole_interview(self):
        done = "- setup: done\n- harvest: skipped (quick start)\n- intake: quick start (five questions)\n- rules: deferred\n- resume: no prior resume\n- scan: {}\n- email: not wanted\n"
        self.assertIn("daily scan", next_step.next_step(done.format("config drafted"))[0])
        self.assertIn("rest of the interview", next_step.next_step(done.format("tested 2027-02-01"))[0])

    def test_the_example_is_finished(self):
        self.assertIn("nothing is pending", next_step.describe(ROOT / "examples" / "john-smith"))


if __name__ == "__main__":
    unittest.main()
