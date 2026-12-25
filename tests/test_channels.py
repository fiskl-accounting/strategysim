import unittest
from math import fsum

from examples.compare_channels import scenario_data
from strategysim.engine import Engine, Scenario, OUTSIDE
from strategysim.policies import decide, focus


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.data = scenario_data()
        self.target = self.data["segments"][0]
        self.sid = self.target["id"]

    def engine(self):
        return Engine(Scenario.from_dict(self.data))

    def month(self):
        e = self.engine()
        _, markets, flows = e.step(e.baseline_decisions())
        market = next(r for r in markets if r["segment"] == self.sid)
        return market, [r for r in flows if r["segment"] == self.sid]

    def test_referrals_use_opening_accounts_and_current_capability(self):
        _, flows = self.month()
        leads = fsum(f["customers"] for f in flows if f["reason"].startswith("referral"))
        expected = sum(c["customers"]["accounting_firms"] * c["capabilities"]["collaboration"]
                       for c in self.data["companies"]) * self.target["referrals_per_account"]
        self.assertAlmostEqual(leads, expected)
        for c in self.data["companies"]:
            c["customers"]["accounting_firms"] = 0
        self.assertEqual(self.month()[0]["referral_leads"], 0)

    def test_referral_saturation_and_disjoint_search(self):
        self.target.update(outside=10, monthly_growth=0, search_rate=.3, referrals_per_account=100)
        market, flows = self.month()
        self.assertAlmostEqual(market["referral_leads"], 7)
        self.assertAlmostEqual(sum(r["customers"] for r in flows if r["from"] == OUTSIDE), 10)
        self.assertAlmostEqual(market["subscribed"] + market["outside"], market["population"])
        self.target.update(search_rate=1)
        self.assertEqual(self.month()[0]["referral_leads"], 0)

    def test_cost_only_changes_reviewing_customers(self):
        def counts(cost):
            self.target.update(switching_cost=cost)
            _, flows = self.month()
            return {(r["from"], r["to"], r["reason"]): r["customers"] for r in flows}
        free, costly = counts(0), counts(1000)
        for key in free:
            if key[0] == OUTSIDE or key[2] != "choice":
                self.assertEqual(free[key], costly[key])
        self.assertLess(costly["xero", "fiskl", "choice"], free["xero", "fiskl", "choice"])
        self.assertGreater(costly["xero", "xero", "choice"], free["xero", "xero", "choice"])

    def test_no_eligible_product_keeps_only_nonreviewers(self):
        self.target.update(minimum_capabilities={"tax": 1})
        market, flows = self.month()
        self.assertEqual(market["referral_leads"], 0)
        self.assertEqual({r["reason"] for r in flows if r["to"] != OUTSIDE}, {"not_reviewing"})
        self.target.update(review_rate=1)
        self.assertEqual(self.month()[0]["subscribed"], 0)

    def test_floor_is_inclusive_and_excludes_both_channels(self):
        self.target.update(minimum_capabilities={"tax": .8})
        _, flows = self.month()
        for reason in ("choice", "referral"):
            destinations = {r["to"] for r in flows if r["reason"] == reason and r["from"] == OUTSIDE}
            self.assertNotIn("fiskl", destinations)
            self.assertIn("quickbooks", destinations)

    def test_release_unlocks_demand_only_when_shipped(self):
        self.target.update(minimum_capabilities={"tax": .601})
        e = self.engine()
        for month in range(1, e.scenario.rd_delay + 2):
            _, _, flows = e.step(decide(e, {"fiskl": focus("tax")}))
            row = next(r for r in e.product_rows()[1] if r["company"] == "fiskl"
                       and r["segment"] == self.sid)
            unlocked = month > e.scenario.rd_delay
            self.assertEqual(row["eligible"], unlocked)
            self.assertEqual(row["missing_capabilities"], "" if unlocked else "tax")
            self.assertEqual(any(r["to"] == "fiskl" and r["segment"] == self.sid and
                                 r["reason"] == "referral" for r in flows), unlocked)

    def test_bad_rules_rejected(self):
        original = self.target.copy()
        for change in (dict(minimum_capabilities={"tax": 1.1}), dict(minimum_capabilities={"typo": 0}),
                       dict(referral_source="unknown"), dict(referral_capability="unknown"),
                       dict(referral_source=None), dict(referrals_per_account=-1),
                       dict(switching_cost=float("nan")), dict(switching_cost=-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.data["segments"][0] = original | change
                self.engine()
