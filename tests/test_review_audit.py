"""Thirteen independent Opus audit cases adapted for the public synthetic fixture.

Characterisation tests pin economic limitations alongside warnings until the
corresponding engine changes. Tests for fixed defects assert the desired result.
"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from examples import boardroom, decision, uncertainty
from strategysim import engineering as eng, portfolio
from strategysim.engine import Engine, Scenario, OUTSIDE


def design():
    d = boardroom.read(boardroom.ROOT/"scenarios/uncertainty.json")
    d.update(markets=2, inputs=[], preferences=None)
    d["model"]["scenario"]["market_shock"] = 0
    return d


def engine(raw):
    return Engine(Scenario.from_dict(raw), 1)


def result(queue, imitation=0, **changes):
    scenario = design()["model"]["scenario"]
    cfg = eng.DEFAULT | dict(plans={"test": queue}) | changes
    return eng.match(scenario, cfg, "test", 1, experiment={
        "imitation": imitation, "imitation_lag": 3})[0]["fiskl"]


class ReviewAudit(unittest.TestCase):
    def warning(self, text):
        self.assertIn(text, " ".join(decision.WARNINGS))

    def test_time_reserve_and_financial_debt_are_separate(self):
        low, high = [result(["auto_coding"], maintenance=x) for x in (0, .6)]
        self.assertGreater(low["value"], high["value"])
        self.assertEqual((low["max_debt"], high["max_debt"]), (0, 0))
        self.warning("maintenance time reserve")

    def test_extra_capacity_requires_explicit_payroll(self):
        big = result(["auto_coding"], seniors=30, juniors=20, designers=10)
        self.assertGreater(big["value"], result(["auto_coding"])["value"])
        self.assertGreater(big["idle_months"], 20)
        self.warning("Adding staff")

    def test_base_churn_is_exogenous(self):
        losses = []
        for cap in (0, 1):
            raw = design()["model"]["scenario"]
            focal = next(c for c in raw["companies"] if c["id"] == "fiskl")
            focal["capabilities"] = dict.fromkeys(focal["capabilities"], cap)
            sim = engine(raw)
            flows = sim.step(sim.baseline_decisions())[2]
            losses.append(sum(x["customers"] for x in flows if x["from"] == "fiskl"
                              and x["reason"] == "involuntary_churn"))
        self.assertAlmostEqual(*losses)
        self.warning("Base churn")

    def test_awareness_excludes_referred_buyers(self):
        counts = []
        for awareness in (.1, .2):
            raw = design()["model"]["scenario"]
            for s in raw["segments"]:
                if s["id"] != "accounting_firms":
                    s.update(referral_source="accounting_firms", referral_capability="collaboration",
                             referrals_per_account=.2)
            focal = next(c for c in raw["companies"] if c["id"] == "fiskl")
            focal["awareness"] = dict.fromkeys(focal["awareness"], awareness)
            sim = engine(raw)
            flows = sim.step(sim.baseline_decisions())[2]
            counts.append([sum(x["customers"] for x in flows if x["to"] == "fiskl"
                               and x["from"] == OUTSIDE and x["reason"] == reason)
                           for reason in ("choice", "referral")])
        self.assertGreater(counts[1][0], counts[0][0])
        self.assertAlmostEqual(counts[0][1], counts[1][1])
        self.warning("Referred buyers")

    def test_imitation_excludes_conversion(self):
        def erosion(project):
            gains = [result([project], i)["value"]-result([], i)["value"] for i in (0, 1)]
            return 1-gains[1]/gains[0]
        self.assertLess(abs(erosion("trial_activation")), .05)
        self.assertGreater(erosion("auto_coding"), .05)
        self.warning("imitation")

    def test_additive_effects_without_complementarity(self):
        state = SimpleNamespace(capabilities={"collaboration": .1, "bank_feeds": .1})
        team = eng.Team(eng.DEFAULT, [], 1, "test")
        team.pending = [(1, "practice_portal"), (2, "bulk_migration")]
        for m in (1, 2):
            team.month(m, state, {})
        self.assertAlmostEqual(state.capabilities["collaboration"], .26)
        self.warning("synergy")

    def test_multicurrency_cap(self):
        state = SimpleNamespace(capabilities={"multicurrency": .9})
        team = eng.Team(eng.DEFAULT, [], 1, "test")
        team.pending = [(1, "foreign_currency")]
        team.month(1, state, {"foreign_currency": 3})
        self.assertEqual(state.capabilities["multicurrency"], 1)

    def test_migration_does_not_model_switching_cost_reduction(self):
        self.assertNotIn("switching_cost", eng.PROJECTS["bulk_migration"][3])
        self.warning("switching costs")

    def test_dropped_work_named_in_report(self):
        d = design()
        d["model"]["plans"] = {"none": [], "long": list(eng.PROJECTS)}
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            out = Path(tmp)/"study"
            uncertainty.run(d, out)
            self.assertIn("import_wizard (2)", (out/"report.md").read_text())
            self.assertEqual(boardroom.read(out/"findings.json")["delivery"]["long"]["dropped"]["import_wizard"], 2)

    def test_symmetric_companies(self):
        raw = design()["model"]["scenario"]
        for c in raw["companies"]:
            c["capabilities"] = dict.fromkeys(c["capabilities"], .7)
        sim = engine(raw)
        for _ in range(24):
            rows = sim.step(sim.baseline_decisions())[0]
            self.assertLess(max(r["customers"] for r in rows)-min(r["customers"] for r in rows), 1e-6)

    def test_marketing_per_add_is_only_a_proxy(self):
        sim = engine(design()["model"]["scenario"])
        row = next(r for r in sim.step(sim.baseline_decisions())[0] if r["company"] == "fiskl")
        self.assertLess(row["marketing"]/row["acquired"], 50)
        self.warning("gross addition")

    def test_portfolio_has_distinct_retention_model(self):
        self.assertLess(portfolio.exit_rate(.1, 1, 1, 0), portfolio.exit_rate(.1, 1, 0, 0))
        self.assertFalse(any("retention" in p[3] for p in eng.PROJECTS.values()))
        self.warning("Portfolio retention")

    def test_workflow_assets(self):
        from examples import engineering, distribution_report
        self.assertTrue(callable(engineering.study))
        self.assertTrue((boardroom.ROOT/"scenarios/uncertainty.json").is_file())
        self.assertTrue(Path(distribution_report.__file__).with_suffix(".html").is_file())
