import csv
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

from examples import portfolio as lab
from strategysim import portfolio as m


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.p = lab.studio.profile()
        self.e = deepcopy(m.DEFAULT)
        self.e["markets"] = 3
        self.plan = self.e["strategies"]["Balanced"]

    def test_conservation_and_shared_budget(self):
        r, cells = m.simulate(self.p, self.e, self.plan, 9)
        self.assertEqual(len(cells), 6)
        self.assertAlmostEqual(sum(x["mrr"] for x in cells.values()), r["mrr"])
        self.assertAlmostEqual(sum(x["acquisition"] for x in cells.values()), r["marketing"]+r["sales"])
        self.assertLessEqual(sum(r[k] for k in m.FUNCTIONS), 36*self.p["monthly_sales_limit"]+.0001)
        self.assertAlmostEqual(r["contribution"]+r["terminal_value"], r["value_score"])
        for x in cells.values():
            self.assertAlmostEqual(x["acquired"], x["activated"]+x["waiting"])
        self.assertEqual((r, cells), m.simulate(self.p, self.e, self.plan, 9))

    def test_matching_and_response(self):
        before, cells = m.simulate(self.p, self.e, self.plan, 1)
        after, passive = m.simulate(self.p, self.e | {"response": 0}, self.plan, 1)
        self.assertTrue(all(x["responses"] == 0 for x in passive.values()))
        self.assertTrue(all(x["responses"] > 0 for x in cells.values()))
        self.assertGreater(after["mrr"], before["mrr"])
        self.e["regions"] = dict(reversed(list(self.e["regions"].items())))
        self.assertEqual((before, cells), m.simulate(self.p, self.e, self.plan, 1))

    def test_blackout_and_targeting(self):
        self.e["regions"]["UK"]["blackout"] = list(range(1, 13))
        self.plan["segments"] = dict(Freelancers=0, SMEs=0, Practices=1)
        _, cells = m.simulate(self.p | {"delegation": 0}, self.e, self.plan, 3)
        self.assertEqual(cells["UK", "Practices"]["active"], 0)
        self.assertGreater(cells["US", "Practices"]["active"], 0)
        self.assertEqual(cells["US", "SMEs"]["acquisition"], 0)
        _, assisted = m.simulate(self.p, self.e, self.plan, 3)
        self.assertGreater(assisted["UK", "Practices"]["active"], 0)

    def test_reject_invalid(self):
        m.validate(self.e)
        for change in ({"response": -1}, {"baseline": "Missing"}, {"markets": True}):
            with self.assertRaises(ValueError):
                m.validate(self.e | change)
        self.plan["allocation"]["sales"] = .6
        with self.assertRaises(ValueError):
            m.validate(self.e)

    def test_resume_frozen_study(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"session"
            lab.c.init(root, "Test")
            baseline = lab.run(root, "one", experiment=self.e)
            for item in baseline["comparisons"]:
                self.assertEqual(item["mean_delta"], item["contribution_delta"])
                self.assertEqual(item["wins"], item["cash_wins"])
                self.assertEqual(item["metric"], "cash")
            lab.c.append(root, "note", text="Decision", follow_up="Rival response?")
            archive = Path(tmp)/"export.zip"
            lab.c.export(root, archive)
            new = Path(tmp)/"restored"
            with ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                z.extractall(new)
            self.assertEqual(lab.memory(new)["questions"], ["Rival response?"])
            p, evidence = lab.c.current(new)
            lab.c.append(new, "import", profile=p | {"monthly_price": 99}, evidence=evidence)
            self.assertEqual(lab.memory(new)["profile_changes"]["monthly_price"], [40, 99])
            self.assertIn(baseline["winner"], baseline["next_question"])
            passive = lab.run(new, "two", follow="one")
            self.assertEqual(passive["previous_winner"], baseline["winner"])
            self.assertEqual(passive["response"], 0)
            d = new/"portfolios"/"two"
            self.assertEqual(lab.studio.load(d/"profile.json"), p)
            self.assertEqual(lab.studio.load(d/"experiment.json"), self.e | {"response": 0})
            with (d/"segments.csv").open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), 54)
            self.assertIn("Mean results by country", (d/"report.html").read_text())
            with self.assertRaises(ValueError):
                lab.run(new, "three", follow="two")
            with self.assertRaises(FileExistsError):
                lab.run(new, "one", experiment=self.e)
