from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from examples.investment import check, study
from strategysim import customers
from strategysim.investment import PLANS, Team, draw, schedule, simulate


class InvestmentTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).parents[1]/"scenarios"
        self.spec = json.loads((root/"investment.json").read_text())
        self.design = json.loads((root/"customers.json").read_text())
        self.sample = draw(self.spec, 42) | dict(activation_ok=True, migration_ok=True,
                                               activation_effort=1, migration_effort=1)

    def run_plan(self, name):
        return list(schedule(self.spec, self.sample, name, 36))

    def test_payroll_supervision_and_design(self):
        t = Team(**self.spec["team"])
        self.assertEqual(t.payroll, 15000)
        self.assertEqual(replace(t, senior=0).capacity, 0)
        self.assertEqual(replace(t, design=0).capacity, 0)
        self.assertGreater(replace(t, junior=2).payroll, t.payroll)
        self.assertEqual(replace(t, junior=10).capacity, replace(t, junior=5).capacity)

    def test_debt(self):
        self.spec["team"]["maintenance_share"] = 0
        rows = self.run_plan("activation")
        self.assertGreater(rows[5]["debt"], rows[0]["debt"])
        self.assertLess(rows[5]["capacity"], rows[0]["capacity"])

    def test_failed_gate(self):
        self.sample["migration_ok"] = False
        rows = self.run_plan("migration_first")
        self.assertAlmostEqual(sum(r["migration_work"] for r in rows), 1.5)
        self.assertFalse(any(r["migration_live"] for r in rows))
        self.assertTrue(rows[-1]["activation_live"])

    def test_parallel_and_sequential(self):
        a, b = [self.run_plan(p) for p in ("activation_first", "parallel")]
        self.assertGreater(a[0]["activation_work"], b[0]["activation_work"])
        self.assertGreater(b[0]["migration_work"], 0)
        for rows in (a,b):
            for r in rows:
                self.assertLessEqual(r["activation_work"]+r["migration_work"]+r["upkeep"],
                                     r["capacity"]+1e-9)
                self.assertEqual(r["payroll"], 15000)
                if r["month"] > 12:
                    self.assertEqual(r["build_cost"], 0)
        self.assertLess(next(r["month"] for r in a if r["activation_live"]),
                        next(r["month"] for r in b if r["activation_live"]))

    def test_imitation_is_delayed_and_funded(self):
        self.spec["rival"]["budget"] = 6000
        rows = self.run_plan("activation_first")
        self.assertEqual(sum(r["rival_cost"] for r in rows), 6000)
        self.assertEqual(rows[2]["activation"], 0)
        self.assertEqual(rows[3]["activation"], 1)
        self.assertEqual(rows[8]["activation"], .7)
        self.assertEqual(rows[-1]["migration"], 1)

    def test_shared_shock(self):
        self.spec["correlation"] = 1
        for i in range(50):
            r = draw(self.spec, i)
            self.assertEqual(r["activation_ok"], r["migration_ok"])

    def test_local_effects_and_balance(self):
        d, f, lives, _ = customers.market(self.design, 4)
        plans = {p: list(simulate(d, f, lives, self.spec, self.sample, p)) for p in PLANS}
        for p, rows in plans.items():
            self.assertEqual(sum(r["acquisition"] for r in rows), 240000)
            for r, hold in zip(rows, plans["hold"]):
                self.assertAlmostEqual(r["net"], r["direct"]+r["partner"]-r["payroll"]
                                       -r["running_cost"]-r["build_cost"])
                if p == "activation" or not r["migration_live"]:
                    self.assertEqual(r["partner"], hold["partner"])
                if p == "migration" or not r["activation_live"]:
                    self.assertEqual(r["direct"], hold["direct"])

    def test_study_and_validation(self):
        self.design["deal"]["businesses"] = 600
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"out"
            study(self.spec, self.design | dict(markets=3), path)
            with ZipFile(path/"research.zip") as file:
                self.assertIsNone(file.testzip())
                self.assertIn("investment.json", file.namelist())
        for patch in (dict(migration_saving=[0,2]), dict(effort_multiplier=[1,0]),
                      dict(correlation=-1)):
            with self.assertRaises(ValueError):
                check(self.spec | patch, self.design)
