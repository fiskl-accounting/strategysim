"""Regression cases distilled from both independent v0.19 evaluations."""
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import correlation
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from examples import boardroom, engineering as study, integrity
from strategysim import engineering as e


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.raw = boardroom.read(boardroom.ROOT/"scenarios/accounting.json")
        self.raw["companies"] = [r for r in self.raw["companies"] if r["id"] in boardroom.SEATS]
        self.raw.update(economics={}, market_shock=.35)
        self.company = next(c for c in self.raw["companies"] if c["id"] == "fiskl")

    def test_parameters_independent_of_engine_shocks(self):
        # Exercise the actual parameter path without simulating 150 full tournaments.
        draws = []
        class Stop(Exception):
            pass

        def capture(scenario, seed):
            draws.append(scenario.segments[0].outside)
            raise Stop

        with patch.object(e, "Engine", capture):
            for seed in range(150):
                with self.assertRaises(Stop):
                    e.match(self.raw, e.DEFAULT, "balanced", seed)
        self.assertLess(abs(correlation(draws, [Random(i).random() for i in range(150)])), .25)

    def test_failed_company_remains_in_all_years(self):
        self.company.update(cash=30000, customers=dict.fromkeys(self.company["customers"], 60),
                            awareness=dict.fromkeys(self.company["awareness"], .01))
        result, years = e.match(self.raw, e.DEFAULT, "balanced", 19001)
        rows = [r for r in years if r["company"] == "fiskl"]
        self.assertEqual([r["year"] for r in rows], list(range(1, 6)))
        self.assertTrue(all(not r["active"] and r["mrr"] == 0 for r in rows))
        self.assertTrue(all(r["profit_to_date"] == result["fiskl"]["profit"] for r in rows))
        self.assertEqual(result["fiskl"]["failure_month"], 1)

    def test_survival_precedes_value_and_ties_are_explicit(self):
        rows = [dict(survived=False, value=-10), dict(survived=True, value=-100),
                dict(survived=True, value=-100.001)]
        integrity.rank(rows)
        self.assertEqual([r["rank"] for r in rows], [3, 1, 1])
        self.assertTrue(rows[1]["joint"])

    def test_delivery_roundoff_and_continuation_boundary(self):
        cfg = e.DEFAULT | dict(maintenance=1-2/3, seniors=8, review_share=.25, interruption=0)
        for start in (1, 9, 57):
            team = e.Team(cfg, ["bulk_migration"], 1, "fiskl")
            team.shared = start > 12
            state = SimpleNamespace(capabilities={"collaboration": 0, "bank_feeds": 0})
            for m in range(start, start+4):
                team.month(m, state, {})
            self.assertEqual(team.launches, [(start+3, "bulk_migration")])

    def test_fractional_capacity_after_debt_and_upkeep(self):
        engine = e.Engine(e.Scenario.from_dict(self.raw), 1)
        portion = e.funding(engine, "fiskl", 6000)
        self.assertAlmostEqual(portion, 1/3)
        engine.state["fiskl"].technical_debt = 3000
        self.assertEqual(e.funding(engine, "fiskl", 6000), 0)
        team = e.Team(e.DEFAULT, ["bulk_migration"], 1, "fiskl")
        team.month(1, None, {}, portion)
        self.assertTrue(11 < team.remaining[0] < 12)

    def test_unstarted_projects_and_idle_time_visible(self):
        for plan in (list(e.PROJECTS), ["practice_portal"]):
            cfg = e.DEFAULT | dict(plans=e.PLANS | dict(balanced=plan))
            row = e.match(self.raw, cfg, "balanced", 1)[0]["fiskl"]
            if len(plan) > 1:
                self.assertIn("import_wizard", row["dropped"])
                self.assertIn("import_wizard", row["unreleased"])
            else:
                self.assertGreater(row["idle_months"], 0)

    def test_vendor_effect_is_local(self):
        observed = {}
        original = e.Team.month

        def record(team, month, state, effects, funded):
            if month == 1:
                observed[team.queue[0]] = effects["auto_coding"]
            return original(team, month, state, effects, funded)

        cfg = e.DEFAULT | dict(vendor_impact={"fiskl": {"auto_coding": 0}})
        # Inspect both seat paths with a unique opening project for Fiskl.
        with patch.object(e.Team, "month", record):
            e.match(self.raw, cfg, "acquisition", 1)
        self.assertEqual(observed["trial_activation"], 0)
        self.assertGreater(observed["auto_coding"], 0)
        for bad in ({"vendor_impact": {"unknown": {}}}, {"minimum_gain": -1}):
            with self.assertRaises(ValueError):
                e.validate(e.DEFAULT | bad)

    def test_uncertainty_and_materiality(self):
        row = dict(best=True, joint_best=False, vs_balanced=1, failure_pair=False, value=20)
        compare = integrity.comparison
        self.assertEqual(compare([row]*40, 10)["verdict"], "Higher simulated value")
        self.assertEqual(compare([row]*40, 25)["verdict"], "No clear difference")
        mixed = compare([row, row | dict(value=-20)]*20, 0)
        self.assertLess(mixed["ci_low"], 0)
        self.assertEqual(mixed["verdict"], "No clear difference")
        self.assertIn("survival", compare([row | dict(failure_pair=True)]*40, 0)["verdict"])

    def test_tied_study_diagnostics_and_manifest(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"study"
            cfg = e.DEFAULT | dict(plans=dict.fromkeys(e.PLANS, e.PLANS["balanced"]))
            rows = study.study(out, cfg, 2)
            for r in rows:
                self.assertEqual((r["best_plan"], r["joint_best"], r["ties_balanced"]), (0, 2, 2))
                self.assertGreater(r["marketing_per_add"], 0)
            with ZipFile(out/"research.zip") as z:
                manifest = json.loads(z.read("manifest.json"))
                for name, digest in manifest["sha256"].items():
                    self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), digest)
                report = z.read("report.md").decode()
                for phrase in ("95% interval", "No technical debt", "payroll fixed", "Trial conversion"):
                    self.assertIn(phrase, report)

    def test_legacy_template_and_reversal_warning(self):
        legacy = {k: v for k, v in e.DEFAULT.items() if k not in ("minimum_gain", "vendor_impact")}
        e.validate(legacy)
        row = dict(plan="example", mean_gain=5, cash_pv_delta=-10, terminal_pv_delta=15,
                   verdict="No clear difference", ci_low=-4, ci_high=14, marketing_per_add=None,
                   monthly_exit_rate=None, y1_growth=None, failures=0, peak_debt=0,
                   idle_months=0, dropped_runs=0, constrained_runs=0)
        report = "\n".join(integrity.render([row], 0))
        self.assertIn("Reverses without continuation", report)
        self.assertIn("undefined", report)
