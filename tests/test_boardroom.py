import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from examples import boardroom as b


class BoardroomTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"match"
        b.start(self.root, 2)

    def plans(self):
        for i in b.SEATS:
            view = b.read(self.root/i/"q1.json")
            b.dump(self.root/i/"plan1.json", b.quarterly.scripted(view))

    def test_redacted_and_simultaneous(self):
        view = b.read(self.root/"fiskl/q1.json")
        self.assertEqual(set(view["competitors"]), set(b.SEATS)-{"fiskl"})
        for rival in view["competitors"].values():
            self.assertEqual(set(rival), {"active", "capabilities", "quality", "price", "customers"})
        self.assertNotIn("seed", view)
        self.plans()
        plan = b.read(self.root/"sage/plan1.json")
        b.dump(self.root/"sage/plan1.json", plan | {"rd": 999999})
        with self.assertRaises(ValueError):
            b.advance(self.root)
        self.assertEqual(b.read(self.root/"decisions.json"), [])
        b.dump(self.root/"sage/plan1.json", plan)
        self.assertEqual(b.advance(self.root)["quarter"], 2)
        later = b.read(self.root/"fiskl/q2.json")
        self.assertEqual(later["own"]["capabilities"], view["own"]["capabilities"])
        self.assertTrue(later["own"]["releases"])
        self.assertEqual(len(later["last_quarter"]), 3)
        self.assertEqual(len(later["past_plans"]), 1)

    def test_replay_and_rotation(self):
        scores = b.advance(self.root, scripted=True)
        self.assertEqual(scores, b.advance(self.root, prepare=True))
        self.assertEqual(len(scores), 4)
        self.assertAlmostEqual(sum(r["share"] for r in scores), 1)
        self.assertEqual(len(b.rotate(self.root)), 8)
        with (self.root/"rotations.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 96)
        with ZipFile(self.root/"match.zip") as z:
            self.assertIsNone(z.testzip())
            self.assertIn("segments.csv", z.namelist())
        with (self.root/"products.csv").open() as f:
            rows = list(csv.DictReader(f))
            first = {(r["company"], r["capability"]): float(r["score"]) for r in rows if r["month"] == "1"}
            self.assertTrue(any(float(r["score"]) > first[r["company"], r["capability"]]
                                for r in rows if r["month"] == "4"))

    @patch("examples.boardroom.providers.provider", return_value=b.quarterly.scripted)
    def test_opt_in_and_budget(self, provider):
        specs = [f"{i}=ollama:local" for i in b.SEATS]
        with self.assertRaises(ValueError):
            b.automate(self.root, specs, 0)
        self.assertEqual(b.automate(self.root, specs, 3)["calls"], 3)
        self.assertEqual(provider.call_count, 3)
        with self.assertRaises(ValueError):
            b.automate(self.root, [s+"2" for s in specs], 5)
        scores = b.automate(self.root, specs, 5)
        self.assertEqual(provider.call_count, 8)
        self.assertEqual(len(scores), 4)
