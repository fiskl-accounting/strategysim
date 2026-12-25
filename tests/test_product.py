import json
import unittest
from dataclasses import replace
from pathlib import Path

from strategysim.engine import Engine, Scenario, OUTSIDE
from strategysim.policies import decide, focus, resolve

ACCOUNTING = Path(__file__).resolve().parents[1] / "scenarios/accounting.json"


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(ACCOUNTING.read_text())
        self.engine = Engine(Scenario.from_dict(self.raw))

    def test_opposite_preferences_reverse_first_purchase_and_retention(self):
        a, b = self.raw["companies"][:2]
        self.raw["companies"] = [a, b]
        b["capabilities"] = dict(a["capabilities"], multicurrency=.2, tax=1)
        a["capabilities"].update(multicurrency=1, tax=.2)
        for segment, key in zip(self.raw["segments"], ["multicurrency", "tax"]):
            segment["preferences"] = {k: float(k == key) for k in a["capabilities"]}
        engine = Engine(Scenario.from_dict(self.raw))
        _, _, flows = engine.step(engine.baseline_decisions())
        for segment, winner, other in [("freelancers", a, b), ("international_smes", b, a)]:
            def flow(src, dst):
                return sum(f["customers"] for f in flows if f["segment"] == segment
                           and f["from"] == src and f["to"] == dst)
            self.assertGreater(flow(OUTSIDE, winner["id"]), flow(OUTSIDE, other["id"]))
            self.assertGreater(flow(winner["id"], winner["id"]), flow(other["id"], other["id"]))

    def test_targeted_release_and_budget(self):
        e = self.engine
        opening = dict(e.state["fiskl"].capabilities)
        for month in range(1, 5):
            d = decide(e, {"fiskl": focus("collaboration")})
            rows, _, _ = e.step(d)
            products, segments = e.product_rows(d)
            for r in rows:
                self.assertAlmostEqual(sum(p["rd_spend"] for p in products
                                           if p["company"] == r["company"]), r["rd"])
                self.assertAlmostEqual(sum(s["mrr"] for s in segments
                                           if s["company"] == r["company"]), r["mrr"])
            scores = e.state["fiskl"].capabilities
            for key in scores:
                if key == "collaboration" and month == 4:
                    self.assertGreater(scores[key], opening[key])
                else:
                    self.assertEqual(scores[key], opening[key])

    def test_invalid_allocations_do_not_advance(self):
        e = self.engine
        for shares in [{"typo": 1}, {"tax": .5}, {"tax": -1, "automation": 2},
                       {"tax": float("nan")}, {}]:
            d = e.baseline_decisions()
            d["fiskl"] = replace(d["fiskl"], rd_allocation=shares)
            with self.assertRaises(ValueError):
                e.step(d)
            self.assertEqual(e.month, 0)
        with self.assertRaises(ValueError):
            resolve("focus:typo", e.scenario.capability_names)

    def test_malformed_scenarios(self):
        for key in ("preferences", "capabilities"):
            raw = json.loads(ACCOUNTING.read_text())
            raw["segments" if key == "preferences" else "companies"][0][key].pop("tax")
            with self.assertRaises(ValueError):
                Engine(Scenario.from_dict(raw))
        self.raw["segments"][0]["preferences"]["tax"] = .9
        with self.assertRaises(ValueError):
            Engine(Scenario.from_dict(self.raw))

    def test_isolated_observation(self):
        view = self.engine.observe("fiskl")
        view["competitors"]["sage"]["capabilities"]["tax"] = 0
        view["preferences"]["freelancers"]["tax"] = 0
        self.assertEqual(self.engine.state["sage"].capabilities["tax"], .9)
        self.assertEqual(self.engine.segments["freelancers"].preferences["tax"], .1)

    def test_bounded_scores_and_conserved_market(self):
        e = self.engine
        for _ in range(36):
            _, markets, _ = e.step(decide(e, {"fiskl": focus("multicurrency")}))
            for row in markets:
                self.assertAlmostEqual(row["population"], row["subscribed"] + row["outside"])
        self.assertEqual(e.state["fiskl"].capabilities["multicurrency"], 1)

    def test_split_allocation(self):
        e = self.engine
        policy = resolve({"automation": .4, "tax": .6}, e.scenario.capability_names)
        d = decide(e, {"fiskl": policy})
        e.step(d)
        products, _ = e.product_rows(d)
        costs = {r["capability"]: r["rd_spend"] for r in products if r["company"] == "fiskl"}
        self.assertEqual(costs["automation"], 4800)
        self.assertEqual(costs["tax"], 7200)
        self.assertEqual(sum(costs.values()), 12000)
