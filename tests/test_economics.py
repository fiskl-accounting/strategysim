from dataclasses import replace
from math import log1p
import unittest

from examples.arena import arena
from strategysim.economics import Economics
from strategysim.engine import Engine, Scenario, OUTSIDE
from strategysim.tournament import magnitude_score


class EconomicsTests(unittest.TestCase):
    def setUp(self):
        self.e = Engine(Scenario.from_dict(arena()))
        self.state = self.e.state["seat1"]

    def step(self, rd):
        d = self.e.baseline_decisions()
        d["seat1"] = replace(d["seat1"], rd=rd)
        rows, markets, _ = self.e.step(d)
        for market in markets:
            self.assertAlmostEqual(market["population"], market["subscribed"] + market["outside"])
        row = rows[0]
        products, _ = self.e.product_rows(d)
        self.assertAlmostEqual(sum(p["rd_spend"] for p in products if p["company"] == "seat1"),
                               row["feature_rd"])
        self.assertAlmostEqual(row["feature_rd"] + row["maintenance"], rd)
        self.assertAlmostEqual(row["costs"], sum(row[k] for k in
                               ("fixed_cost", "variable_cost", "marketing", "rd", "support_cost")))
        return row

    def test_reach_is_increasing_concave_and_capped(self):
        econ = Economics()
        values = [econ.marketing(x, 1) for x in range(20)]
        self.assertEqual(values[0], 0)
        gains = [b-a for a, b in zip(values, values[1:])]
        self.assertTrue(all(a > b > 0 for a, b in zip(gains, gains[1:])))
        self.assertLessEqual(econ.marketing(1e12, 1), log1p(econ.marketing_cap))

    def test_backlog_repayment_before_features(self):
        initial = self.state.quality
        first = self.step(750)
        self.assertEqual(first["technical_debt"], 2250)
        self.assertEqual(first["support_cost"], 45)
        self.assertLess(self.state.quality, initial)
        self.assertEqual(self.step(3000)["technical_debt"], 2250)
        paid = self.step(12000)
        self.assertEqual(paid["technical_debt"], 0)
        self.assertEqual(paid["feature_rd"], 6750)
        quality = self.state.quality
        for _ in range(2):
            self.step(3000)
            self.assertEqual(self.state.quality, quality)
        self.step(3000)
        self.assertGreater(self.state.quality, quality)

    def test_decay_can_close_a_market(self):
        self.state.capabilities["tax"] = .65
        self.assertFalse(self.e.missing_capabilities("seat1", "domestic_smes"))
        self.step(0)
        self.assertEqual(self.e.missing_capabilities("seat1", "domestic_smes"), ["tax"])

    def test_satisfaction_only_changes_review_choices(self):
        def flows(sat):
            e = Engine(self.e.scenario)
            e.state["seat1"].satisfaction["freelancers"] = sat
            return {(f["from"], f["to"], f["reason"]): f["customers"]
                    for f in e.step(e.baseline_decisions())[2] if f["segment"] == "freelancers"}
        low, high = flows(.1), flows(.9)
        self.assertLess(low["seat1", "seat1", "choice"], high["seat1", "seat1", "choice"])
        self.assertEqual(low[OUTSIDE, "seat1", "choice"], high[OUTSIDE, "seat1", "choice"])

    def test_satisfaction_lags_and_is_bounded(self):
        self.step(3000)
        expected = .5 + .25 * (self.e.product_fit("seat1", "freelancers") - .5)
        self.assertAlmostEqual(self.state.satisfaction["freelancers"], expected)
        for _ in range(24):
            self.step(0)
        self.assertTrue(all(0 <= x < .5 for x in self.state.satisfaction.values()))

    def test_config_validation(self):
        for change in (dict(marketing_cap=0), dict(decay=-1), dict(support_rate=True),
                       dict(satisfaction_update=1.2), dict(maintenance_fraction=float("nan"))):
            with self.assertRaises(ValueError):
                Economics(**change)

    def test_score_rewards_margins_and_requires_survival(self):
        rows = [dict(profit_ratio=x, mrr_growth=1, share=.5, survived=1) for x in (-1, 0, 1, 2)]
        rows.append(dict(rows[-1], survived=0))
        magnitude_score(rows)
        a, b, c, d, exit_row = [r["points"] for r in rows]
        self.assertTrue(0 < a < b < c < d < 100)
        self.assertEqual(exit_row, 0)

    def test_legacy_has_no_debt_or_decay(self):
        e = Engine(Scenario.from_dict(arena(legacy=True)))
        initial = e.state["seat1"].quality
        d = e.baseline_decisions()
        d["seat1"] = replace(d["seat1"], rd=0)
        rows, _, _ = e.step(d)
        self.assertNotIn("technical_debt", rows[0])
        self.assertEqual(e.state["seat1"].quality, initial)

    def test_scalar_quality_and_cash_reconcile(self):
        raw = arena()
        raw.pop("capability_names")
        for c in raw["companies"]:
            c.pop("capabilities")
            c["quality"] = .8
        for s in raw["segments"]:
            for k in ("preferences", "minimum_capabilities", "referral_capability"):
                s.pop(k, None)
        e = Engine(Scenario.from_dict(raw))
        d = {i: replace(v, rd=0) for i, v in e.baseline_decisions().items()}
        for r in e.step(d)[0]:
            self.assertLess(r["quality"], .8)
            self.assertAlmostEqual(r["cash"], r["opening_cash"] + r["revenue"] - r["costs"])
