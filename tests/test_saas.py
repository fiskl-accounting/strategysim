"""Offline acceptance tests, including unsupported model boundaries."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from examples.investment import study
from examples.profile import initialise, load, review
from strategysim.customers import market, validate
from strategysim.investment import draw, simulate

SUITE = Path(__file__).resolve().parents[1]/"benchmarks/saas"


class SaaSProfiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def create(self, name, **overrides):
        path = self.root/name
        preset = load(SUITE/(name+".json")) | overrides
        initialise(path, None, "2026-06-30", "2026-12-27", preset=preset)
        return path

    def test_reference_businesses(self):
        for name, expected in load(SUITE/"expected.json").items():
            with self.subTest(name=name):
                if isinstance(expected, str):
                    with self.assertRaisesRegex(ValueError, expected):
                        self.create(name)
                    self.assertFalse((self.root/name).exists())
                    continue
                path = self.create(name)
                review(path, "small", path/"review")
                design = load(path/"review/customers.json")
                spec = load(path/"review/investment.json")
                report = study(spec, design | dict(markets=12), path/"out")
                result = load(path/"out/findings.json")
                self.assertIn(design["business"]["name"], report)
                for p in ("activation", "migration"):
                    self.assertEqual(design["business"]["terms"][p] in report, p in expected)
                self.assertNotIn("practices", report)
                self.assertEqual((path/"out/stress.csv").exists(), len(expected)>2)
                rows = result["horizons"]["12"]["summary"]
                self.assertEqual({r["plan"] for r in rows}, set(expected))
                for r in rows:
                    self.assertAlmostEqual(r["mean_gain"], expected[r["plan"]], delta=.005)
                with (path/"out/first_market.csv").open() as f:
                    for r in csv.DictReader(f):
                        if "migration" not in expected:
                            for k in ("partner","partner_added","migration_spend","migration_work"):
                                self.assertEqual(float(r[k]), 0)
                        if "activation" not in expected:
                            for k in ("direct","direct_added","activation_work"):
                                self.assertEqual(float(r[k]), 0)

    def test_disabled_channel_no_effect(self):
        path = self.create("scheduling")
        design = load(path/"customers.json")
        spec = load(path/"investment.json")
        def run():
            d, f, lives, _ = market(design, 0)
            return list(simulate(d, f, lives, spec, draw(spec,42), "activation"))
        original = run()
        self.assertEqual(sum(r["acquisition"] for r in original), 45000)
        design["deal"].update(firm_cac=999999, firm_support=99999, clients_per_firm=0)
        design["ranges"]["discount"] = [0,1]
        self.assertEqual(run(), original)
        design["deal"]["businesses"] = 0
        with self.assertRaises(ValueError):
            validate(design, fixed_reach=False)

    def test_price_isolation(self):
        path = self.create("agency")
        design = load(path/"customers.json")
        spec = load(path/"investment.json")
        def partner(price):
            design["deal"]["monthly_price"] = price
            d, f, lives, _ = market(design, 0)
            return sum(r["partner"] for r in simulate(d,f,lives,spec,draw(spec,42),"hold"))
        self.assertEqual(partner(10), partner(90))
        design["deal"]["partner_list_price"] = 0
        self.assertGreater(partner(90), partner(10))

    def test_small_cohorts_and_inactive_observations(self):
        path = self.create("scheduling")
        config = load(path/"profile.json")
        config["tolerance_status"] = "approved"
        (path/"profile.json").write_text(json.dumps(config))
        with (path/"observations.csv").open("a") as f:
            for m in ("04","05","08","09"):
                f.write(f"2026-{m},2026-{m}-28,small,direct,activation,1,1,events\n")
        audit = review(path, "small", path/"review")
        self.assertEqual(audit["applied"], [])
        self.assertEqual(audit["results"][0]["status"], "insufficient")
        with (path/"observations.csv").open("a") as f:
            f.write("2026-05,2026-05-28,small,partner,uptake,1,1,events\n")
        with self.assertRaisesRegex(ValueError, "disabled channel"):
            review(path, "small", path/"review2")

    def test_bad_configuration(self):
        for opts in (dict(channels=[]),dict(channels=["unknown"]),dict(terms={"unknown":"trial"}),
                     dict(terms={"activation":"a\nb"}),dict(deal={"firms":10})):
            with self.assertRaises(ValueError):
                self.create("scheduling", **opts)
