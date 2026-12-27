import csv
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples import boardroom, uncertainty
from examples.compare_study import compare
from examples.sensitivity_report import ranks
from strategysim import engineering as eng
from strategysim.uncertainty import draw, prepare, simulate, validate


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.d = boardroom.read(boardroom.ROOT/"scenarios/uncertainty.json")
        self.d["markets"] = 2

    def test_first_historical_market_and_independent_parameters(self):
        d = self.d
        validate(d)
        self.assertFalse(d["legacy_stream"])
        legacy = d | dict(legacy_stream=True)
        inputs, rows = simulate(legacy, 0)
        self.assertEqual(len(d["inputs"]), 41)
        self.assertEqual(len(inputs), 77)
        self.assertAlmostEqual(inputs["price_sensitivity_x"], .7106594163374782)
        self.assertAlmostEqual(rows[0]["value"], -1568786.6732161534, places=3)
        expected = [2142.98268, 1344.66814, 3130.99008, 93.61024, 2280.21887]
        self.assertEqual(len(rows), len(expected)+1)
        for r, delta in zip(rows[1:], expected):
            self.assertAlmostEqual(r["value"]-rows[0]["value"], delta, places=3)
        corrected, independent = simulate(d, 0)
        self.assertEqual(corrected, inputs)
        self.assertNotEqual(rows[0]["value"], independent[0]["value"])

    def test_serial_parallel_replay_and_audit(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            a, b = Path(tmp)/"one", Path(tmp)/"two"
            uncertainty.run(self.d, a)
            uncertainty.run(boardroom.read(a/"design.json"), b, 2)
            for name in ("design.json", "draws.csv", "results.csv", "summary.csv",
                         "sensitivity.csv", "yearly.csv", "pairs.csv", "findings.json", "report.md", "manifest.json"):
                self.assertEqual((a/name).read_bytes(), (b/name).read_bytes())
            with (a/"draws.csv").open() as source:
                fields = {r["seed"]: r for r in csv.DictReader(source)}
            with (a/"results.csv").open() as source:
                for row in csv.DictReader(source):
                    out = fields[row["seed"]]
                    plan = row["plan"]
                    if plan == "none":
                        out["none_value"] = row["value"]
                    else:
                        out[plan] = row["increment"]
                        out["rel12_"+plan] = row["released12"]
            reference = Path(tmp)/"reference.csv"

            def save():
                with reference.open("w", newline="") as dest:
                    writer = csv.DictWriter(dest, next(iter(fields.values())).keys())
                    writer.writeheader()
                    writer.writerows(fields.values())
            save()
            self.assertEqual(compare(a, reference)["values"], 12)
            fields["50001"]["balanced"] = "nan"
            save()
            with self.assertRaises(ValueError):
                compare(a, reference)

    def test_custom_project_rival_payroll_and_control(self):
        d = self.d | dict(inputs=[], preferences=None)
        m = d["model"]
        m["plans"] = {"stop": [], "try": ["new"], "repeat": ["new"]}
        d["baseline"] = "stop"
        m["projects"]["new"] = dict(effort=[1, .1, .1], scale=1, effects={"tax": .1})
        m["impact"]["new"] = 1
        m["rivals"]["sage"] = []
        m["payroll"]["fiskl"] = 1200
        validate(d)
        _, rows = simulate(d, 0)
        self.assertEqual(rows[1]["value"], rows[2]["value"])
        self.assertIn("new", rows[1]["launches"])
        self.assertNotIn("new", eng.PROJECTS)
        m["payroll"].clear()
        self.assertAlmostEqual(simulate(d, 0)[1][0]["profit"]-rows[0]["profit"], 72000)
        self.assertEqual(ranks([4, 1, 1, 3]), [3, .5, .5, 2])

    def test_neutral_draw_matches_standard_engine(self):
        d = self.d | dict(inputs=[], preferences=None)
        model, _ = draw(d, 0)
        raw, config, rules = prepare(model, False)
        a = eng.match(raw, eng.DEFAULT, "balanced", 100)
        b = eng.match(raw, config, "balanced", 100, experiment=rules)
        self.assertEqual(a, b)

    def test_reject_broken_designs(self):
        for path, bad in [
            (["markets"], 1), (["legacy_stream"], "false"), (["baseline"], "unknown"),
            (["inputs", 0, "path"], "team.missing"), (["inputs", 0, "range"], ["log", 0, 1]),
            (["model", "response", "price_cut"], 1), (["model", "rivals"], {}),
            (["model", "projects", "auto_coding", "effects"], {"missing": .1}),
            (["model", "payroll"], {"sage": -1}), (["model", "plans", "balanced"], ["absent"])
        ]:
            with self.subTest(path=path):
                d = deepcopy(self.d)
                node = d
                for k in path[:-1]:
                    node = node[k]
                node[path[-1]] = bad
                with self.assertRaises(ValueError):
                    validate(d)

    def test_one_rival_change_and_neutral_response(self):
        d = self.d | dict(inputs=[], preferences=None)
        m = d["model"]
        raw, cfg, rules = prepare(m, False)
        base, _ = eng.match(raw, cfg, "balanced", 71, experiment=rules)
        m["rivals"]["sage"] = []
        raw, cfg, rules = prepare(m, False)
        changed, _ = eng.match(raw, cfg, "balanced", 71, experiment=rules)
        self.assertNotEqual(base["sage"]["launches"], changed["sage"]["launches"])
        for seat in ("fiskl", "quickbooks", "xero"):
            self.assertEqual(base[seat]["launches"], changed[seat]["launches"])
        rules.update(price_cut=.2, discount_month=13, imitation=.6, imitation_lag=4)
        response, _ = eng.match(raw, cfg, "balanced", 71, experiment=rules)
        self.assertNotEqual(response["fiskl"]["value"], changed["fiskl"]["value"])
