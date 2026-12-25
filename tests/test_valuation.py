import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from examples import ceo_lab as lab
from strategysim import growth as g, valuation as v, evaluation as ev


class ValueTests(unittest.TestCase):
    def setUp(self):
        self.d = g.Deal(**json.loads((lab.ROOT/"scenarios/distribution.json").read_text()))
        self.l = g.Limits(**json.loads((lab.ROOT/"scenarios/growth.json").read_text()))

    def test_discount_and_no_double_counting(self):
        tail = []
        rows, plans = g.simulate(self.d, self.l, g.fixed(.5), tail=tail)
        self.assertEqual((len(rows), len(tail), len(plans)), (36, 12, 12))
        self.assertTrue(all(r["firm_spend"]+r["direct_spend"] == 0 for r in tail))
        s = v.score(self.d, self.l, rows, tail)
        expected = sum(r["operating"]/1.01**i for i, r in enumerate(tail, 1))
        self.assertAlmostEqual(s["retained_value"]+s["pipeline_value"], expected)
        self.assertAlmostEqual(s["value_score"], 2401554.065812444)
        self.assertGreater(s["pipeline_value"], 0)

    def test_unneeded_upgrade_and_repeat(self):
        rows, _ = g.simulate(self.d, self.l, g.fixed(1), buy_quarter=1)
        ref, _ = g.simulate(self.d, self.l, g.fixed(1))
        self.assertEqual([r["slots"] for r in rows[:4]], [120,120,120,160])
        self.assertAlmostEqual(ref[-1]["cash"]-rows[-1]["cash"], v.COST)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            g.simulate(self.d, self.l, lambda view: self.plan(True), mode="value")

    def plan(self, buy):
        return g.fixed(.5)(None) | dict(priority="equal", invest=buy, memory="false claim",
                                       forecast=dict.fromkeys(ev.METRICS, 0))

    @patch("examples.ceo_lab.check")
    def test_live_comparison(self, check):
        calls = []
        def connect(model, session, on_usage, **kwargs):
            def complete(prompt):
                self.assertNotIn("false claim", prompt)
                self.assertNotIn("No terminal pipeline value", prompt)
                board = json.loads(prompt.splitlines()[-1])["board"]
                if board["quarter"] == 3:
                    self.assertEqual(board["verified_quarters"][1]["signed_firms"], 9)
                    self.assertFalse(board["can_invest"])
                calls.append(model)
                on_usage({"totalTokens": 100})
                return json.dumps(self.plan(board["quarter"] == 1))
            return complete

        with TemporaryDirectory() as folder, patch("examples.ceo_lab.bedrock", connect):
            old, new = Path(folder)/"old", Path(folder)/"new"
            p = self.plan(False)
            del p["invest"]
            plans = {n: [p]*12 for n in lab.EU}
            plans.update({k: [g.fixed(x)(None)]*12 for k,x in g.STRATEGIES.items()})
            g.run(self.d, self.l, old, {}, replay=plans)
            args = SimpleNamespace(action="run", models=list(lab.EU), max_calls=36, global_luna=False,
                                   baseline=old, output=new, account="123456789012", information="value")
            lab.execute(args)
            self.assertEqual(len(calls), 36)
            self.assertIn("haiku55,v0.9 haiku55", (new/"comparison.csv").read_text())
            self.assertIn("value_score_delta", (new/"comparison.csv").read_text())
            replay = Path(folder)/"replay"
            g.run(self.d, self.l, replay, {}, mode="value", replay=json.loads((new/"decisions.json").read_text()))
            self.assertEqual((new/"valuation.csv").read_bytes(), (replay/"valuation.csv").read_bytes())
