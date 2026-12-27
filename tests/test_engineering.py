import csv
import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from examples import boardroom as b, engineering as study
from strategysim import engineering as e


class EngineeringTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        b.start(self.root/"game", five_year=True)
        self.match = b.read(self.root/"game/match.json")
        self.config = deepcopy(e.DEFAULT)

    def test_long_mode_replay(self):
        game = self.root/"game"
        self.assertEqual(self.match["quarters"], 20)
        packet = b.read(game/"fiskl/q1.json")
        self.assertEqual(packet["scoring"], "value")
        self.assertNotIn("seed", packet)
        scores = b.advance(game, scripted=True)
        self.assertEqual(len(b.read(game/"decisions.json")), 20)
        self.assertEqual(scores, b.advance(game, prepare=True))
        self.assertEqual([r["value"] for r in scores], sorted((r["value"] for r in scores), reverse=True))
        for r in scores:
            self.assertAlmostEqual(r["value"], r["cash_pv"]+r["terminal"]/(1.01**60))
        with (game/"months.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 240)

    def test_release_capacity(self):
        engine, _ = b.play(self.match, [])
        state = engine.state["fiskl"]
        original = state.capabilities["collaboration"]
        self.config.update(interruption=0, release_lag=2)
        team = e.Team(self.config, ["practice_portal"], 1, "fiskl")
        for m in range(1, 7):
            team.month(m, state, self.config["impact"])
        self.assertEqual(original, state.capabilities["collaboration"])
        team.month(7, state, self.config["impact"])
        self.assertAlmostEqual(original+.1, state.capabilities["collaboration"])
        self.config["maintenance"] = .65
        slow = e.Team(self.config, ["practice_portal"], 1, "fiskl")
        for m in range(1, 8):
            slow.month(m, state, self.config["impact"])
        self.assertFalse(slow.launches)

    def test_matched_and_terminal(self):
        def run():
            return e.match(self.match["scenario"], self.config, "balanced", 1)[0]["fiskl"]
        original = run()
        self.assertEqual(original, run())
        self.config.update(tail_months=0, monthly_discount=0)
        short = run()
        self.assertEqual(short["terminal"], 0)
        self.assertAlmostEqual(short["value"], original["profit"])
        self.assertEqual(original["mrr60"], short["mrr60"])
        self.assertEqual(original["launches"].split(", ")[:2], short["launches"].split(", ")[:2])

    def test_engineering_study(self):
        out = self.root/"study"
        self.config["plans"]["international"] = self.config["plans"]["balanced"]
        results = study.study(out, self.config, markets=2)
        self.assertEqual(len(results), 5)
        self.assertEqual(next(x["mean_gain"] for x in results if x["plan"] == "international"), 0)
        with ZipFile(out/"research.zip") as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(json.loads(z.read("config.json")), self.config)
        with (out/"tournaments.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 40)
        with self.assertRaises(FileExistsError):
            study.study(out, self.config, markets=2)

    def test_invalid_team_and_scope(self):
        for patch in ({"review_share": 0}, {"maintenance": 1}, {"seniors": True},
                      {"tail_months": -1}, {"impact": {}}, {"plans": {}}):
            with self.assertRaises(ValueError):
                e.validate(self.config | patch)
