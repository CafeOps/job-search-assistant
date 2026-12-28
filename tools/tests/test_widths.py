import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_resume  # noqa: E402
import widths  # noqa: E402

SAMPLE = ROOT / "examples" / "john-smith" / "resume.md"


class Widths(unittest.TestCase):
    def test_only_what_is_printed_counts(self):
        with tempfile.TemporaryDirectory() as t:
            text = Path(t) / "resume.md"
            text.write_text("# Ana Lopez\n## Experience\n- Cut denials from **11% to 4%**\n- **Orders:** packed 90\n* See [my page](https://example.com)\n", encoding="utf-8")
            self.assertEqual([x for kind, x in widths.read_lines(text) if kind == "bullet"], ["Cut denials from 11% to 4%", "Orders: packed 90", "See my page"])

    def test_the_example_is_inside_its_own_band(self):
        low, high, _ = widths.find_band(["--band", "80-121"], SAMPLE.parent)
        printed = {x for kind, x in widths.read_lines(SAMPLE) if kind == "bullet"}
        bullets = [x for job in build_resume.jobs_in(build_resume.parse(SAMPLE.read_text(encoding="utf-8"))) for x in job]
        self.assertEqual([x for x in bullets if x not in printed], [])
        rows = {x: len(build_resume.broken(x, build_resume.line_room())) for x in bullets}
        self.assertEqual({1, 2}, set(rows.values()))          # one line or two, and not all alike
        self.assertEqual([x for x, n in rows.items() if n == 1 and not low <= len(x) <= high], [])

    def test_one_line_or_two(self):
        with tempfile.TemporaryDirectory() as t:
            text = Path(t) / "resume.md"
            text.write_text("# Ana Lopez\n## Experience\n" + "".join(f"- {'x' * n}\n" for n in (40, 100, 108, 180, 230)), encoding="utf-8")
            with mock.patch.object(sys, "argv", ["x", str(text), "--band", "90-100"]), mock.patch("builtins.print") as said:
                widths.main()
        lines = {c.args[0].split()[0]: c.args[0] for c in said.call_args_list if c.args and c.args[0].startswith("  ")}
        self.assertTrue(lines["40"].endswith("  short"), lines["40"])
        self.assertNotIn("LONG", lines["100"] + lines["180"])          # one full line, and two
        self.assertIn("a second line of only a word or two", lines["108"])
        self.assertIn("three lines", lines["230"])
        self.assertIn("2 of 5 bullets are too long", " ".join(str(c.args[0]) for c in said.call_args_list if c.args))


if __name__ == "__main__":
    unittest.main()
