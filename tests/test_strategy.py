import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from examples.strategy import study
from strategysim.strategy import annual, draw, market, validate

ROOT = Path(__file__).resolve().parents[1]


class Investments(unittest.TestCase):
    def setUp(self):
        self.business, self.design, self.spec = [
            json.loads((ROOT/path).read_text()) for path in
            ("benchmarks/saas/helpdesk.json", "scenarios/lifecycle.json", "scenarios/strategy.json")]
        self.projects = self.spec["projects"]
        self.design["markets"] = 3

    def prices(self):
        return validate(self.business, self.design, self.spec)

    def paths(self):
        return market(self.business, self.design, self.spec, self.prices(), 0)[1]

    def test_budget_and_failure(self):
        self.assertEqual({annual(p) for p in self.projects.values()}, {312500})
        self.projects["sales"]["success"] = 0
        paths = self.paths()
        sales = paths["sales"][:12]
        self.assertEqual(sum(r["payroll"] for r in sales), 240000)
        self.assertAlmostEqual(paths["hold"][11]["contribution"]-sales[-1]["contribution"], 312500)

    def test_ramp_and_sunset(self):
        self.spec["funded_months"] = 12
        self.projects["sales"].update(success=1, effects={"paid_accounts_per_rep": 10})
        rows = self.paths()["sales"]
        self.assertEqual([r["new_accounts"] for r in rows[:5]], [0, 5, 10, 15, 20])
        self.assertEqual(rows[12]["spend"]+rows[12]["new_accounts"], 0)
        self.assertEqual(rows[-1]["original_nrr"], self.paths()["hold"][-1]["original_nrr"])

    def test_dependencies(self):
        self.projects["retention"].update(success=1, requires=["sales"], other_annual_cost=72500)
        self.projects["sales"].update(success=0, other_annual_cost=0)
        with self.assertRaises(ValueError):
            self.prices()
        self.spec["plans"]["retention"] = ["retention", "sales"]
        rows = self.paths()["retention"]
        self.assertFalse(any(r["active"] for r in rows))
        self.assertAlmostEqual(sum(r["spend"] for r in rows), 937500)
        self.projects["sales"]["success"] = 1
        self.assertEqual(self.paths()["retention"][2]["active"], "retention,sales")

    def test_paid_addon(self):
        self.spec["funded_months"] = 12
        self.projects["assistant"].update(success=1, effects=dict(adoption=.5, fee_per_unit=6, cost_per_unit=1.5))
        paths = self.paths()
        for i, (a, h) in enumerate(zip(paths["assistant"], paths["hold"])):
            ramp = min(1, max(0, (i-4)/3)) if i < 12 else 0
            self.assertAlmostEqual(a["closing_mrr"]-h["closing_mrr"], a["units"]*3*ramp)
            self.assertAlmostEqual(a["net"]-h["net"], a["units"]*2.25*ramp-a["spend"])
            self.assertAlmostEqual(a["opening_mrr"]+a["expansion_mrr"]-a["contraction_mrr"]-a["churn_mrr"],
                                   a["closing_mrr"])

    def test_baseline_continues(self):
        before = self.paths()
        self.spec.update(baseline_monthly_payers=60, funded_months=12)
        paths = self.paths()
        for rows in paths.values():
            self.assertEqual(rows[-1]["new_accounts"], 60)
            self.assertEqual(rows[-1]["baseline_cac"], 18750)
        self.assertEqual(paths["hold"][-1]["original_nrr"], before["hold"][-1]["original_nrr"])

    def test_reorder(self):
        first = draw(self.spec, 12)
        self.spec["projects"] = dict(reversed(list(self.projects.items())))
        self.assertEqual(first, draw(self.spec, 12))

    def test_validation(self):
        for key, value in (("annual_budget", 312499), ("funded_months", 4), ("baseline_monthly_payers", -1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(self.business, self.design, self.spec | {key:value})
        for effects in ({"adoption": .5}, {"extra_upgrade": 1}, {"churn_reduction": [.4,.2]},
                        {"extra_downgrade": -1}, {"unknown": 1}):
            self.projects["retention"]["effects"] = effects
            with self.subTest(effects=effects), self.assertRaises(ValueError):
                self.prices()

    def test_replay(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"original"
            study(self.business, self.design, self.spec, out)
            with ZipFile(out/"research.zip") as z:
                inputs = [json.loads(z.read(k+".json")) for k in ("business","lifecycle","strategy")]
                replay = Path(tmp)/"replay"
                study(*inputs, replay)
                for name in z.namelist():
                    self.assertEqual(z.read(name), (replay/name).read_bytes())
