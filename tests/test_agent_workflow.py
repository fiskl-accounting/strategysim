import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from examples import research
from strategysim.season import controls, Market


class ResearchTests(unittest.TestCase):
    def test_invalid_configs(self):
        good = dict(research.DEFAULTS, template="onboarding")
        for changes in ({"template": "unmodelled"}, {"template": []}, {"markets": 1},
                        {"markets": True}, {"markets": 5001}, {"delegation": float("nan")},
                        {"monthly_fee": -1}, {"assisted_slots": 0}, {"budget": 29999},
                        {"start": 1.5}, {"extra": "unknown"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                research.validate(good | changes)

    def test_templates_match_existing_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, (a, b, _) in research.TEMPLATES.items():
                dest = Path(tmp) / name
                cfg = dict(research.DEFAULTS, template=name, markets=2)
                research.run(cfg, dest)
                meta = json.loads((dest / "manifest.json").read_text())
                all_rows = controls(research.Deal(**meta["deal"]), research.Limits(**meta["limits"]),
                                    Market(cfg["start"]))
                expected = {r["strategy"]: r["value_score"] for r in all_rows}
                with (dest / "markets.csv").open() as f:
                    rows = list(csv.DictReader(f))
                self.assertEqual([x["strategy"] for x in rows], [a, b, a, b])
                for r in rows[:2]:
                    self.assertEqual(float(r["value_score"]), expected[r["strategy"]])

    def test_agent_workflow_without_site_packages(self):
        def cli(*args):
            data = subprocess.check_output([sys.executable, "-S", "-m", "examples.research", *args],
                                           cwd=research.ROOT)
            return json.loads(data)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIn("onboarding", cli("capabilities")["templates"])
            cfg = cli("template", "onboarding") | dict(markets=4, delegation=.5)
            path = root / "experiment.json"
            path.write_text(json.dumps(cfg))
            self.assertTrue(cli("validate", path)["valid"])
            out = root / "report"
            result = cli("run", path, "--output", out)
            summary = result["paired"]
            self.assertEqual(sum(summary[k] for k in ("wins", "losses", "ties")), 4)
            with ZipFile(result["package"]) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(set(z.namelist()), {"experiment.json", "manifest.json",
                                                      "markets.csv", "report.md", "summary.json"})
                self.assertIn("30 assisted", z.read("report.md").decode())
                self.assertEqual(json.loads(z.read("experiment.json")), cfg)
                rows = list(csv.DictReader(z.read("markets.csv").decode().splitlines()))
            self.assertEqual(len(rows), 8)
            gains = []
            for left, right in zip(rows[::2], rows[1::2]):
                self.assertEqual(left["seed"], right["seed"])
                gains.append(float(left["value_score"])-float(right["value_score"]))
            self.assertAlmostEqual(mean(gains), summary["mean_delta"])
            with self.assertRaises(FileExistsError):
                research.run(cfg, out)
            replay = root / "replay"
            cli("run", out / "experiment.json", "--output", replay)
            for name in ("markets.csv", "summary.json", "report.md"):
                self.assertEqual((out/name).read_bytes(), (replay/name).read_bytes())
