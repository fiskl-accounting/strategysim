from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from strategysim.distribution import Deal, cohort, compare, risk, summary, thresholds


class DistributionTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "scenarios/distribution.json"
        self.d = Deal(**json.loads(path.read_text()))

    def test_equal_economics_equal_contributions(self):
        d = replace(self.d, discount=0, uptake=1, migration_months=1, firm_exit=0,
                    migration_cost=0, firm_support=0, partner_churn=self.d.direct_churn,
                    firm_cac=self.d.direct_cac*self.d.clients_per_firm)
        for a, b in zip(cohort(d, "direct"), cohort(d, "partner")):
            self.assertAlmostEqual(a["paying"], b["paying"])
            self.assertAlmostEqual(a["cumulative"], b["cumulative"])
        self.assertEqual(thresholds(d)["clients_per_firm_to_match"], 50)

    def test_direct_month_one(self):
        row = cohort(self.d, "direct")[0]
        self.assertEqual(row["paying"], 1000)
        self.assertEqual(row["mrr"], 40000)
        self.assertEqual(row["cumulative"], -163000)

    def test_migration_and_churn_conserve_clients(self):
        rows = cohort(self.d, "partner")
        previous = balance = 0
        for r in rows:
            previous += r["activated"] - r["lost_with_firm"] - r["cancelled"]
            self.assertAlmostEqual(previous, r["paying"])
            balance += r["operating"] - r["acquisition"] - r["investment"]
            self.assertAlmostEqual(balance, r["cumulative"])
            if r["month"] > 6:
                self.assertEqual(r["activated"], 0)
        self.assertLess(summary(rows)["activated"], 800)
        self.assertAlmostEqual(summary(cohort(self.d, "partner", departures={}))["activated"], 800)

    def test_no_conversion(self):
        s = summary(cohort(replace(self.d, uptake=0), "partner"))
        self.assertIsNone(s["payback"])
        self.assertIsNone(s["effective_cac"])
        self.assertEqual(s["revenue"], 0)
        self.assertLess(s["contribution"], -40000)

    def test_whole_firm_exit_stops_onboarding(self):
        rows = cohort(self.d, "partner", departures={2: 20})
        self.assertAlmostEqual(rows[0]["paying"], rows[1]["lost_with_firm"])
        self.assertEqual(rows[1]["activated"], 0)
        self.assertEqual(rows[-1]["firm_support"], 0)
        self.assertEqual(rows[-1]["cumulative"], rows[0]["cumulative"])

    def test_commission_after_discount_and_portal_once(self):
        d = replace(self.d, commission=.1, portal_investment=5000, migration_months=1)
        rows = cohort(d, "partner")
        self.assertEqual(rows[0]["commission"], 800*32*.1)
        self.assertEqual(sum(r["investment"] for r in rows), 5000)
        self.assertEqual(rows[0]["migration"], 8000)

    def test_thresholds_reconcile(self):
        d = replace(self.d, uptake=1, discount=0)
        t = thresholds(d)
        for field, key in [("uptake", "uptake_to_match"), ("discount", "discount_to_match"),
                           ("direct_cac", "direct_cac_to_match"), ("firm_cac", "firm_cac_to_match")]:
            self.assertAlmostEqual(thresholds(replace(d, **{field: t[key]}))["partner_advantage"], 0)
        n = thresholds(self.d)["clients_per_firm_to_match"]
        self.assertGreaterEqual(thresholds(replace(self.d, clients_per_firm=n))["partner_advantage"], 0)
        self.assertLess(thresholds(replace(self.d, clients_per_firm=n-1))["partner_advantage"], 0)

    def test_seed_and_expected_exit_model(self):
        self.assertEqual(risk(self.d, 20, 42), risk(self.d, 20, 42))
        for rate in (0, 1):
            d = replace(self.d, firm_exit=rate, portal_investment=1000)
            self.assertAlmostEqual(risk(d, 1, 1)[0]["contribution"],
                                   cohort(d, "partner")[-1]["cumulative"])

    def test_reject_bad_inputs(self):
        for kwargs in (dict(months=0), dict(firms=True), dict(discount=1.1),
                       dict(commission=-.1), dict(direct_cac=float("nan")), dict(monthly_price=0)):
            with self.assertRaises(ValueError):
                replace(self.d, **kwargs)
        for exits in ({1: 1}, {4: 21}, {3: 1.2}, {40: 1}):
            with self.assertRaises(ValueError):
                cohort(self.d, "partner", departures=exits)

    def test_cli_output_contract(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "cohorts"
            compare(self.d, 5, 0, out)
            self.assertEqual(set(p.name for p in out.iterdir()), {"assumptions.json", "summary.csv",
                             "metrics.json", "months.csv", "sensitivity.csv", "risk.csv"})
            with self.assertRaises(FileExistsError):
                compare(self.d, 5, 0, out)
