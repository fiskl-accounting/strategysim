import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from strategysim.engine import Engine, Scenario
from strategysim.policies import decide, price_cut, rd_shift, preserve_cash

DEMO = Path(__file__).resolve().parents[1] / "scenarios" / "demo.json"


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine(Scenario.from_dict(json.loads(DEMO.read_text())))

    def test_simultaneous_policies_and_noncompounding_price(self):
        for _ in range(3):
            base = self.engine.baseline_decisions()
            actions = decide(self.engine, {"challenger": price_cut, "leader": rd_shift})
            self.assertEqual(actions["challenger"].price, 32)
            self.assertEqual(actions["budget"], base["budget"])
            self.assertEqual(actions["leader"].marketing, base["leader"].marketing / 2)
            self.assertAlmostEqual(actions["leader"].marketing + actions["leader"].rd,
                                   base["leader"].marketing + base["leader"].rd)
            self.engine.step(actions)

    def test_cash_reserve(self):
        company = self.engine.companies["challenger"]
        self.engine.state["challenger"].cash = company.fixed_cost * 1.5
        action = decide(self.engine, {"challenger": preserve_cash})["challenger"]
        self.assertAlmostEqual(action.marketing, company.marketing / 2)

    def test_detached_observation(self):
        def policy(view):
            view["own"]["pipeline"][8] = 100
            return view["budget"]
        decide(self.engine, {"leader": policy})
        self.assertEqual(self.engine.state["leader"].pipeline, {})

    def test_unknown_company(self):
        with self.assertRaises(ValueError):
            decide(self.engine, {"missing": price_cut})

    def test_cli_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / name for name in ("a", "b")]
            for path in paths:
                subprocess.run([sys.executable, "-m", "strategysim", str(DEMO), "--output",
                                str(path), "--policy", "challenger=price-cut"],
                               check=True, capture_output=True)
            for report in ["manifest.json", "company_months.csv", "customer_flows.csv", "market_months.csv"]:
                self.assertEqual((paths[0]/report).read_bytes(), (paths[1]/report).read_bytes())
