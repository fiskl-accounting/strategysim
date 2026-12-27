import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from examples.pilot import study
from strategysim import pilot

ROOT = Path(__file__).resolve().parents[1]


class SalesPilot(unittest.TestCase):
    def setUp(self):
        self.inputs = [json.loads((ROOT/f).read_text()) for f in (
            "benchmarks/saas/helpdesk.json", "scenarios/lifecycle.json",
            "scenarios/strategy.json", "scenarios/pilot.json")]
        self.profile, self.design, self.spec, self.rule = self.inputs
        self.design["markets"] = 4

    def run_case(self):
        return pilot.simulate(*self.inputs, pilot.validate(*self.inputs), 0)

    def test_threshold(self):
        self.assertFalse(pilot.decide([0, 2, 4], .75, 9))
        self.assertTrue(pilot.decide([0, 2, 5], .75, 9))
        self.assertTrue(pilot.decide([9], 1, 9))

    def test_interval(self):
        self.assertEqual(pilot.rate_interval(0, 1)[0], 0)
        self.assertAlmostEqual(pilot.rate_interval(0, 1)[1], 3.688879, places=5)
        lo, hi = pilot.rate_interval(7, .75)
        self.assertAlmostEqual(lo, 3.752484, places=5)
        self.assertAlmostEqual(hi, 19.230234, places=5)

    def test_no_future_leak(self):
        for future in (0, 50):
            with patch.object(pilot, "poisson", side_effect=[0,2,4]+[future]*69):
                data, paths = self.run_case()
                self.assertFalse(data["scale"])
                self.assertEqual(data["observed"], 6)
                self.assertEqual(paths["pilot"][3]["spend"], 0)
                self.assertEqual(paths["immediate"][3]["new_accounts"], future*2)

    def test_delayed_second_hire(self):
        self.rule["minimum_monthly_payers"] = 0
        data, paths = self.run_case()
        self.assertTrue(data["scale"])
        rows = paths["pilot"]
        self.assertEqual(rows[2]["payroll"], 10000)
        self.assertEqual(rows[3]["payroll"], 20000)
        self.assertAlmostEqual(sum(r["spend"] for r in rows[:12]), 312500-39062.5+3000)
        for i, r in enumerate(rows):
            self.assertAlmostEqual(r["contribution"], paths["delayed"][i]["contribution"]-3000)
            self.assertAlmostEqual(sum(x["net"] for x in rows[:i+1]), r["contribution"])

    def test_failed_project_and_exit(self):
        self.spec["projects"]["sales"]["success"] = 0
        self.rule["exit_cost"] = 5000
        data, paths = self.run_case()
        self.assertFalse(data["scale"])
        self.assertAlmostEqual(paths["hold"][-1]["contribution"]-paths["pilot"][-1]["contribution"],
                               39062.5+3000+5000)
        self.assertAlmostEqual(sum(r["spend"] for r in paths["immediate"]), 937500)

    def test_independent_second_rep_cannot_change_decision(self):
        data, paths = self.run_case()
        self.rule["independent_failure"] = True
        other, alternative = self.run_case()
        self.assertEqual(data, other)
        self.assertEqual(paths["stop"], alternative["stop"])

    def test_bad_settings(self):
        for k, v in (("pilot_months", 1), ("pilot_months", 35), ("research_cost", 50000),
                     ("exit_cost", -1), ("minimum_monthly_payers", True),
                     ("independent_failure", "false"), ("project", "retention")):
            with self.subTest(key=k), self.assertRaises(ValueError):
                pilot.validate(*self.inputs[:3], self.rule | {k:v})

    def test_decomposition_and_replay(self):
        with TemporaryDirectory() as root:
            out = Path(root)/"original"
            study(*self.inputs, out)
            with ZipFile(out/"research.zip") as z:
                results = json.loads(z.read("findings.json"))
                for h in results["horizons"].values():
                    self.assertAlmostEqual(h["pilot_minus_immediate"]["mean"],
                                           h["staging"]["mean"]+h["acting"]["mean"]-3000)
                inputs = [json.loads(z.read(k+".json")) for k in ("business","lifecycle","strategy","pilot")]
                replay = Path(root)/"other"
                study(*inputs, replay)
                for name in z.namelist():
                    self.assertEqual(z.read(name), (replay/name).read_bytes())
