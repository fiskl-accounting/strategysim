from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.targeting import market, strategies, vary, draw, simulate
from strategysim.calibration import calibrate
from strategysim.engine import Engine, Scenario, OUTSIDE
from strategysim.quarterly import Quarterly, scripted


class TargetingTests(unittest.TestCase):
    def setUp(self):
        self.raw = market()

    def run_month(self, target=None):
        e = Engine(Scenario.from_dict(self.raw))
        decisions = e.baseline_decisions()
        decisions["fiskl"] = replace(decisions["fiskl"], targeting=target)
        rows, markets, flows = e.step(decisions)
        for m in markets:
            self.assertAlmostEqual(m["population"], m["outside"]+m["subscribed"])
        return e, decisions, next(r for r in rows if r["company"] == "fiskl"), flows

    def test_targeting_reallocates_one_budget(self):
        a, _, broad, _ = self.run_month()
        b, d, focused, _ = self.run_month({"firms": 1})
        self.assertEqual(broad["marketing"], focused["marketing"])
        self.assertGreater(b.holdings["firms"]["fiskl"], a.holdings["firms"]["fiskl"])
        self.assertLess(b.holdings["solo"]["fiskl"], a.holdings["solo"]["fiskl"])
        segments = [r for r in b.product_rows(d)[1] if r["company"] == "fiskl"]
        self.assertAlmostEqual(sum(r["marketing_spend"] for r in segments), focused["marketing"])
        self.assertAlmostEqual(sum(r["mrr"] for r in segments), focused["revenue"])
        expected = sum(b.holdings[s["id"]]["fiskl"] * 40 * s["price_multiplier"]
                       for s in self.raw["segments"])
        self.assertAlmostEqual(focused["mrr"], expected)

    def test_broad_is_default_and_brand_persists(self):
        a, _, _, _ = self.run_month()
        b, _, _, _ = self.run_month(strategies()["broad"])
        self.assertEqual(a.holdings, b.holdings)
        c, _, _, _ = self.run_month({"firms": 1})
        self.assertGreater(c.state["fiskl"].brand["firms"], a.state["fiskl"].brand["firms"])

    def test_soft_requirements_split_choice_mass(self):
        def first_purchase(fraction):
            self.raw["segments"][0].update(minimum_capabilities={"tax": 1}, strict_fraction=fraction)
            _, _, _, flows = self.run_month()
            return sum(r["customers"] for r in flows if r["from"] == OUTSIDE
                       and r["segment"] == "solo" and r["to"] == "fiskl")
        self.assertGreater(first_purchase(0), 0)
        self.assertAlmostEqual(first_purchase(.25), .75 * first_purchase(0))
        self.assertEqual(first_purchase(1), 0)

    def test_extra_referrals_and_bad_routes(self):
        def referrals():
            return sum(f["customers"] for f in self.run_month()[3]
                       if f["reason"] == "referral" and f["segment"] == "solo")
        both = referrals()
        self.raw["segments"][0]["extra_referrals"] = {}
        self.assertGreater(both, referrals())
        for bad in ["firms", "unknown"]:
            self.raw["segments"][0]["extra_referrals"] = {bad: .1}
            with self.assertRaises(ValueError):
                self.run_month()

    def test_quarterly_targeting_replay_and_rejection(self):
        e = Engine(Scenario.from_dict(self.raw))
        for bad in ({"solo": .2}, {"unknown": 1}, {"solo": -1, "firms": 2}):
            with self.assertRaises(ValueError):
                Quarterly(e, {"fiskl": lambda v: scripted(v) | dict(targeting=bad)}).decide()
        game = Quarterly(e, {"fiskl": lambda v: scripted(v) | dict(targeting={"solo": 1})})
        e.step(game.decide())
        duplicate = Engine(e.scenario)
        duplicate.step(Quarterly(duplicate, {}, game.log).decide())
        self.assertEqual(duplicate.holdings, e.holdings)

    def test_pooled_calibration(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "counts.csv"
            header = "segment,metric,source,numerator,exposure\n"
            path.write_text(header + "solo,search_rate,,1,10\nsolo,search_rate,,3,90\n"
                            "solo,referrals,independent,8,100\n")
            s = calibrate(self.raw, path)["segments"][0]
            self.assertEqual(s["search_rate"], .04)
            self.assertEqual(s["extra_referrals"]["independent"], .08)
            for row in ("solo,search_rate,,5,0", "firms,strict_fraction,,6,3",
                        "solo,referrals,bad,2,3", "solo,review_rate,,nan,10"):
                path.write_text(header+row)
                with self.assertRaises(ValueError):
                    calibrate(self.raw, path)

    def test_paired_seed_and_fixed_budget(self):
        params = draw(6000)
        scenario = vary(self.raw, params)
        rows = [simulate(scenario, params, strategies()[key], 4) for key in ("direct", "partners", "direct")]
        self.assertEqual(rows[0], rows[2])
        self.assertEqual(rows[0]["marketing"], rows[1]["marketing"])

    def test_combined_runs_recompute_winners(self):
        from examples.compare_targets import combine
        from strategysim.__main__ import write
        with TemporaryDirectory() as tmp:
            paths = [Path(tmp)/name for name in ("one", "two")]
            for index, folder in enumerate(paths):
                folder.mkdir()
                write(folder/"results.csv", [
                    dict(seed=1, strategy="broad", profit=10, best=False),
                    dict(seed=1, strategy=folder.name, profit=11+index, best=True)])
            rows = list(combine(paths))
            self.assertEqual(len(rows), 3)
            self.assertEqual([r["strategy"] for r in rows if r["best"]], ["two"])
            write(paths[1]/"results.csv", [dict(seed=1, strategy="broad", profit=20, best=True)])
            with self.assertRaises(ValueError):
                list(combine(paths))
