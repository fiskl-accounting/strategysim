"""Regression cases from the other independent v0.21 evaluation."""
from contextlib import redirect_stdout
from copy import deepcopy
import csv
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples import boardroom, decision, integrity, uncertainty
from strategysim import engineering as e
from strategysim.uncertainty import validate


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.design = boardroom.read(boardroom.ROOT/"scenarios/uncertainty.json")
        self.design.update(markets=2, preferences=None, inputs=[])
        self.model = self.design["model"]

    def test_preflight_rejects_invalid_endpoint_before_output(self):
        self.design["inputs"] = [dict(name="churn", path="scenario.segments.*.involuntary_churn",
                                      range=["uniform", 0, 1.5])]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"rejected"
            with self.assertRaisesRegex(ValueError, "involuntary_churn"):
                uncertainty.run(self.design, folder)
            self.assertFalse(folder.exists())
        self.design["inputs"][0].update(range=["uniform", 1, 400], multiply=True)
        with self.assertRaisesRegex(ValueError, "involuntary_churn"):
            validate(self.design)

    def test_budget_is_conserved_for_different_destination_counts(self):
        raw = self.model["scenario"]
        for n in (4, 5, 6):
            if n > 4:
                segment = deepcopy(raw["segments"][0])
                sid = segment["id"] = f"extra{n}"
                raw["segments"].append(segment)
                for c in raw["companies"]:
                    c["customers"][sid] = 0
                    c["awareness"][sid] = .1
            _, _, sim = e.market(raw, e.DEFAULT, e.PROJECTS, 17, False)
            self.assertAlmostEqual(sum(s.referrals_per_account for s in sim.segments.values()),
                                   e.DEFAULT["referrals"])

    def test_milestones_are_independent_of_continuation(self):
        cfg = e.DEFAULT | dict(release_lag=60)
        raw = self.model["scenario"]
        def simulate(tail):
            return e.match(raw, cfg | dict(tail_months=tail), "balanced", 5)[0]["fiskl"]
        short, long = simulate(0), simulate(24)
        for field in ("started12", "completed12", "live12", "unreleased12", "unreleased60"):
            self.assertEqual(short[field], long[field])
        self.assertTrue(short["unreleasedend"])
        self.assertFalse(long["unreleasedend"])

    def test_outcomes_and_direct_comparison(self):
        rows = []
        for a, b, live in [(2, 1, True), (1, 1, True), (2, 1, False)]:
            m = dict(a=dict(value=a, survived=live), b=dict(value=b, survived=live))
            integrity.rank(list(m.values()))
            rows.append(m)
        self.assertEqual(decision.outcomes(rows, ["a", "b"]), dict(outright=1, joint=1, all_failed=1))
        self.assertEqual(decision.contrast(rows, "a", "b", 0)["both_failed"], 1)
        close = [dict(a=dict(value=100, survived=True), b=dict(value=v, survived=True))
                 for v in [99, 101]*30]
        self.assertEqual(decision.contrast(close, "a", "b", 0)["verdict"], "No clear difference")

    def test_all_failed_and_annual_accounting(self):
        for c in self.model["scenario"]["companies"]:
            c.update(cash=0, fixed_cost=1e8)
        self.design["provenance"] = {"model": "estimated"}
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            out = Path(tmp)/"out"
            uncertainty.run(self.design, out)
            f = boardroom.read(out/"findings.json")
            self.assertEqual(f["outcomes"]["all_failed"], 2)
            self.assertIsNone(f["comparison"])
            self.assertEqual(f["provenance"]["model"], "estimated")
            with (out/"yearly.csv").open() as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 2*6*4*5)
            for r in rows:
                self.assertAlmostEqual(float(r["revenue"])-float(r["costs"]), float(r["operating_profit"]))
                self.assertAlmostEqual(sum(float(r[k]) for k in ("opening","direct","referrals","switch_in")),
                                       sum(float(r[k]) for k in ("closing","switch_out","departures","involuntary","closure")))
