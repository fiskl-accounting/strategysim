import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.holdout import PAIRS, PRIMARY, compare, study


class HoldoutTests(unittest.TestCase):
    def test_pairing_and_ties(self):
        def row(score):
            return dict(value_score=score, mrr=0, waiting=0, contribution=score, terminal_value=0)
        pairs = [{"a": row(x), "b": row(y)} for x, y in [(5, 1), (100, 101), (1, 1.001)]]
        result = compare(pairs, "a", "b")
        self.assertEqual((result["wins"], result["ties"], result["losses"]), (1, 1, 1))
        self.assertAlmostEqual(result["mean_delta"], .99966666667)
        self.assertAlmostEqual(result["median_delta"], -.001)

    def test_paired_markets(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "study"
            study(out, markets=2)
            self.assertEqual(json.loads((out / "design.json").read_text())["primary"], list(PAIRS[0]))
            with (out / "paired.csv").open() as f:
                paired = list(csv.DictReader(f))
            self.assertEqual(len(paired), 3 * len(PAIRS))
            for level in (0, 50, 100):
                with (out / f"markets-{level}.csv").open() as f:
                    rows = list(csv.DictReader(f))
                self.assertEqual(len(rows), 64)
                ledger = {(int(r["seed"]), r["strategy"]): float(r["value_score"]) for r in rows}
                self.assertEqual(len(ledger), 64)
                self.assertEqual({seed for seed, _ in ledger}, {10001, 10002})
                expected = sum(ledger[s, PRIMARY]-ledger[s, PAIRS[0][1]] for s in (10001, 10002))/2
                match = next(r for r in paired if float(r["delegation"]) == level/100)
                self.assertAlmostEqual(float(match["mean_delta"]), expected)
            with self.assertRaises(FileExistsError):
                study(out, markets=2)

    def test_reject_development_range(self):
        with self.assertRaises(ValueError):
            study(Path("."), start=1)
