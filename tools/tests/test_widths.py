import sys
import tempfile
import unittest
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
        low, high, _ = widths.find_band(["--band", "107-121"], SAMPLE.parent)
        printed = {x for kind, x in widths.read_lines(SAMPLE) if kind == "bullet"}
        bullets = [x for job in build_resume.jobs_in(build_resume.parse(SAMPLE.read_text(encoding="utf-8"))) for x in job]
        self.assertEqual([x for x in bullets if x not in printed or not low <= len(x) <= high], [])


if __name__ == "__main__":
    unittest.main()
