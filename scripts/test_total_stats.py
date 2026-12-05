import tempfile
import unittest
from pathlib import Path
from update_total_stats import PLATFORMS, URL, read_total, sync


class TotalStatsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "assets").mkdir()
        (self.root / "README.md").write_text(
            f'Other content\n<img src="{URL}?v=1-2-3" />\nUnchanged\n',
            encoding="utf-8")
        for name, count in zip(PLATFORMS, (577, 42, 61)):
            self.write_card(name, count)

    def write_card(self, name, count):
        (self.root / "assets" / f"{name}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg"><g>'
            f'<text>{count}</text><text>Total solved</text></g></svg>',
            encoding="utf-8")

    def test_sum_and_version(self):
        self.assertEqual(sync(self.root), 680)
        self.assertIn("Total problems solved: 680", self.svg())
        self.assertIn("?v=577-42-61", self.readme())
        self.assertTrue(self.readme().startswith("Other content\n"))
        self.assertTrue(self.readme().endswith("\nUnchanged\n"))

    def test_each_platform_updates_independently(self):
        for index, name in enumerate(PLATFORMS, 1):
            self.write_card(name, (577, 42, 61)[index - 1] + 1)
            self.assertEqual(sync(self.root), 680 + index)

    def test_unchanged_does_not_rewrite(self):
        sync(self.root)
        card = self.root / "assets" / "total.svg"
        before = card.stat().st_mtime_ns
        sync(self.root)
        self.assertEqual(card.stat().st_mtime_ns, before)

    def test_invalid_input_preserves_last_valid_total(self):
        sync(self.root)
        before = (self.svg(), self.readme())
        self.write_card("gfg", "—")
        with self.assertRaises(ValueError):
            sync(self.root)
        self.assertEqual((self.svg(), self.readme()), before)

    def test_comma_separated_counts(self):
        self.write_card("leetcode", "1,000")
        self.assertEqual(read_total(self.root / "assets" / "leetcode.svg"), 1000)

    def svg(self):
        return (self.root / "assets" / "total.svg").read_text(encoding="utf-8")

    def readme(self):
        return (self.root / "README.md").read_text(encoding="utf-8")
