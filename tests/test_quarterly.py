import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from examples.compare_channels import scenario_data
from strategysim.engine import Engine, Scenario
from strategysim.quarterly import Quarterly, briefing, model_adapter, scripted, validate


class QuarterlyTests(unittest.TestCase):
    def setUp(self):
        self.scenario = Scenario.from_dict(scenario_data())
        self.e = Engine(self.scenario)
        self.view = briefing(self.e, "fiskl", self.e.baseline_decisions()["fiskl"])

    def test_simultaneous_decisions_and_quarterly_memory(self):
        seen = []
        def ceo(view):
            seen.append(view)
            view["own"]["capabilities"]["tax"] = 0
            return scripted(view) | {"price": 34}
        q = Quarterly(self.e, {"fiskl": ceo, "xero": ceo})
        for month in range(7):
            decisions = q.decide()
            self.assertEqual(decisions, q.decide())
            self.e.step(decisions)
        self.assertEqual([v["month"] for v in seen], [0, 0, 3, 3, 6, 6])
        self.assertEqual(seen[1]["competitors"]["fiskl"]["price"], 40)
        self.assertEqual(seen[3]["competitors"]["fiskl"]["price"], 34)
        self.assertNotIn("cash", seen[1]["competitors"]["fiskl"])
        self.assertGreaterEqual(self.e.state["fiskl"].capabilities["tax"], .6)
        self.assertEqual(seen[2]["previous_quarter"]["plan"]["price"], 34)

    def test_roadmap_capacity_and_budget(self):
        good = scripted(self.view)
        self.assertEqual(set(good["roadmap"]), {"tax", "collaboration"})
        for change in [dict(roadmap={"tax": .5, "automation": .25, "invoicing": .25}),
                       dict(roadmap={"tax": .8}), dict(roadmap={"unknown": 1}),
                       dict(roadmap={}), dict(price=1), dict(marketing=-1),
                       dict(rd=float("nan")), dict(rd=20001), dict(rationale=""),
                       dict(extra=1)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(self.view, good | change)
        self.assertEqual(validate(self.view, good | dict(rd=0, roadmap={})).rd, 0)

    def test_competitor_response(self):
        for rival in self.view["competitors"].values():
            rival["price"] = 30
        self.assertEqual(scripted(self.view)["price"], 32)
        self.assertEqual(scripted(self.view, adaptive=False)["price"], 40)

    def test_model_json_and_invalid_batch(self):
        prompts = []
        def complete(prompt):
            prompts.append(prompt)
            return json.dumps(scripted(self.view))
        q = Quarterly(self.e, {"fiskl": model_adapter(complete),
                                "xero": model_adapter(lambda prompt: '{"price": 5}')})
        with self.assertRaises(ValueError):
            q.decide()
        self.assertEqual(self.e.month, 0)
        self.assertEqual(q.log, [])
        self.assertEqual(json.loads(prompts[0].splitlines()[-1])["company"], "fiskl")
        del q.ceos["xero"]
        self.assertEqual(q.decide()["fiskl"].rd, 12000)

    def test_cash_clamp_and_insolvency(self):
        q = Quarterly(self.e, {})
        self.e.step(q.decide())
        self.e.state["fiskl"].cash = 54000
        d = q.decide()
        self.assertEqual((d["fiskl"].marketing, d["fiskl"].rd), (4000, 6000))
        self.assertEqual(q.log[0]["fiskl"]["rd"], 12000)
        self.e.step(d)
        self.e.state["fiskl"].cash = 0
        for holdings in self.e.holdings.values():
            holdings["fiskl"] = 0
        self.e.step(q.decide())
        self.assertNotIn("fiskl", q.decide())

    def test_cli_external_model_and_replay(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            stub = root / "ceo"
            stub.write_text("#!/bin/sh\ncat >/dev/null\necho '" + json.dumps(scripted(self.view)) + "'\n")
            stub.chmod(0o700)
            scenario = root / "market.json"
            scenario.write_text(json.dumps(scenario_data()))
            cmd = [sys.executable, "-m", "strategysim", str(scenario), "--months", "5"]
            subprocess.run(cmd + ["--ceo", "fiskl=model", "--model-command", str(stub),
                                  "--output", str(root / "one")], check=True, stdout=subprocess.PIPE)
            log = root / "one/decisions.json"
            self.assertEqual(len(json.loads(log.read_text())), 2)
            subprocess.run(cmd + ["--replay", str(log), "--output", str(root / "two")],
                           check=True, stdout=subprocess.PIPE)
            for path in (root / "one").glob("*.csv"):
                self.assertEqual(path.read_bytes(), (root / "two" / path.name).read_bytes())
