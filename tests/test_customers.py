import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
import zipfile

from examples.customers import metrics, study
from strategysim.customers import PLANS, market, simulate, validate
from strategysim.distribution import cohort, summary


class CustomerTests(unittest.TestCase):
    def setUp(self):
        self.design = json.loads((Path(__file__).parents[1]/"scenarios/customers.json").read_text())
        self.d, self.f = validate(self.design)

    def test_recover_signed_baseline(self):
        f = replace(self.f, blackout=[], slots=1000, direct_activation=1, direct_payment=1,
                    partner_activation=1, partner_payment=1, friction=0, early_loss=0, trial_months=0)
        for p, name in [("direct", "direct"), ("accountant", "partner")]:
            original = summary(cohort(self.d, name))
            result = metrics(simulate(self.d, f, p))
            for key in ("paying", "contribution", "payback"):
                self.assertAlmostEqual(result[key], original[key])

    def test_trial_and_blackout(self):
        rows = simulate(self.d, self.f, "accountant")
        self.assertEqual(rows[0]["trials"], 0)
        self.assertEqual(rows[1]["trials"], 120)
        self.assertEqual(rows[1]["revenue"], 0)
        self.assertGreater(rows[2]["revenue"], 0)
        direct = simulate(self.d, self.f, "direct")
        self.assertEqual(direct[1]["added"], 640)
        self.assertEqual(direct[2]["early_loss"], 32)
        self.assertEqual(direct[3]["early_loss"], 0)

    def test_all_firms_exit_pending_or_paying(self):
        for age in (1, 2, 4, 10):
            rows = simulate(self.d, self.f, "accountant", [age]*20)
            self.assertEqual(rows[age]["exits"], 20)
            self.assertAlmostEqual(sum(r["revenue"]+r["support"] for r in rows[age:]), 0)
            self.assertAlmostEqual(sum(r["trials"]+r["unscheduled_lost"] for r in rows)
                                   + rows[age]["pending_lost"]-rows[age-1]["pending"], 800)

    def test_reconcile(self):
        for i in range(5):
            d, f, lives, _ = market(self.design, i)
            for p in PLANS:
                rows = simulate(d, f, p, lives)
                result = metrics(rows)
                self.assertEqual(result["reach"], d.businesses)
                self.assertLessEqual(result["project"]+result["acquisition"], self.design["budget"])
                balances = {}
                for r in rows:
                    key = (r["start"], r["channel"])
                    balances[key] = balances.get(key, 0)+r["added"]-sum(r[k] for k in
                        ("lost_with_firm", "preventable", "involuntary", "early_loss"))
                    self.assertAlmostEqual(balances[key], r["paying"])
                    self.assertAlmostEqual(r["net"], r["revenue"]-sum(r[k] for k in
                        ("support","service","team","commission","acquisition","migration","project")))
                for m in range(1, d.months+1):
                    used = sum(r["trials"] for r in rows if r["month"] == m and r["channel"] == "partner")
                    self.assertLessEqual(used, max(f.slots, f.assisted_slots)+1e-8)

    def test_activation_applies_to_both_once(self):
        rows = simulate(self.d, self.f, "hybrid_tools")
        self.assertEqual(sum(r["project"] for r in rows), self.f.tool_cost)
        for r in rows:
            rate = .85 if r["channel"] == "direct" else .98
            self.assertAlmostEqual(r["activated"], r["trials"]*rate)

    def test_team_economics(self):
        d = self.d
        f = replace(self.f, team_fee=7724.296532797976)
        self.assertAlmostEqual(metrics(simulate(d, f, "assisted"))["contribution"],
                               metrics(simulate(d, f, "accountant"))["contribution"])
        self.assertEqual(metrics(simulate(d, replace(f, blackout=[]), "assisted"))["team"], 0)

    def test_adaptive_no_lookahead(self):
        a = simulate(self.d, self.f, "adaptive", [36]*20)
        b = simulate(self.d, self.f, "adaptive", [7]*20)
        self.assertEqual(a[:15], b[:15])
        self.assertEqual(a[14]["channel"], "partner")
        c = simulate(replace(self.d, direct_cac=0), self.f, "adaptive")
        self.assertEqual(c[14]["channel"], "direct")

    def test_validation(self):
        for patch in (dict(ranges={"uptake":[0, 1.1]}), dict(markets=0),
                      dict(budget=199999), dict(ranges={"unknown":[0, 1]}),
                      dict(funnel=self.design["funnel"] | dict(blackout=[13]))):
            with self.assertRaises(ValueError):
                validate(self.design | patch)

    def test_study(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"demo"
            study(self.design | dict(markets=3), out)
            self.assertEqual(len(json.loads((out/"findings.json").read_text())["comparisons"]), 21)
            with zipfile.ZipFile(out/"research.zip") as z:
                self.assertIsNone(z.testzip())
                self.assertIn("months.csv", z.namelist())
