import csv
import json
from pathlib import Path
import tempfile
import unittest

from examples.profile import initialise, private_path, review
from strategysim.evidence import assess


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"profile"
        initialise(self.root, "Example", "2026-06-30", "2026-12-27")
        self.path = self.root/"observations.csv"
        self.profile = json.loads((self.root/"profile.json").read_text())

    def add(self, month, n, x, channel="direct", metric="activation", segment="micro", date=None):
        with self.path.open("a", newline="") as f:
            csv.writer(f).writerow([month, date or month+"-28", segment, channel, metric, n, x, "events"])

    def approve(self):
        self.profile["tolerance_status"] = "approved"
        (self.root/"profile.json").write_text(json.dumps(self.profile))

    def test_empty(self):
        r = review(self.root, "micro", self.root/"a")
        self.assertEqual(r["status"], "unverified")
        self.assertEqual(len(r["unchanged_targets"]), 18)

    def test_holdout_no_leakage(self):
        self.add("2026-01", 1, 10)
        self.add("2026-02", 19, 30)
        self.add("2026-06", 0, 100, date="2026-07-30")
        self.add("2026-07", 49, 100)
        self.add("2026-08", 52, 100)
        a = review(self.root, "micro", self.root/"a")
        self.assertFalse(a["applied"])
        self.approve()
        b = review(self.root, "micro", self.root/"b")
        self.assertEqual(b["applied"], ["funnel.direct_activation"])
        row = b["results"][0]
        self.assertEqual(row["estimate"], .5)
        self.assertEqual(row["late_months"], 1)
        self.assertAlmostEqual(row["holdout_error"], .015)
        d = json.loads((self.root/"b/customers.json").read_text())
        self.assertNotIn("direct_activation", d["ranges"])
        self.assertEqual(d["funnel"]["direct_activation"], .5)
        self.assertIn("partner_activation", d["ranges"])

    def test_isolation_and_cost(self):
        self.approve()
        for m in ("2026-01","2026-02","2026-08","2026-09"):
            self.add(m, 2000, 10, metric="acquisition")
            self.add(m, 80, 100, segment="other")
            self.add(m, 80 if m < "2026-07" else 20, 100, channel="partner")
        a = review(self.root, "micro", self.root/"a")
        self.assertEqual(a["applied"], ["deal.direct_cac"])
        self.assertIn("review", [r["status"] for r in a["results"]])

    def test_bad_observations(self):
        header = self.path.read_text()
        for row in [("2026-01",1,0),("2026-01",2,1),("2026-01",.2,2),
                    ("2026-01",1,1,"partner","acquisition"),("2027-01",1,1),
                    ("2026-01", "nan", 20),("2026-01",2,5,"direct","unknown")]:
            self.path.write_text(header)
            self.add(*row)
            with self.assertRaises(ValueError):
                assess(self.profile, self.path)

    def test_duplicate(self):
        for _ in range(2):
            self.add("2026-01",1,1)
        with self.assertRaises(ValueError):
            assess(self.profile, self.path)

    def test_engineering_estimate(self):
        item = dict(project="migration", proof=.5, build=2, source="scope", as_of="2026-11-01")
        p = self.root/"engineering.json"
        p.write_text(json.dumps(dict(estimates=[item])))
        review(self.root, "micro", self.root/"a")
        self.assertEqual(json.loads((self.root/"a/investment.json").read_text())["projects"]["migration"]["proof"], .5)
        item["as_of"] = "2027-01-01"
        p.write_text(json.dumps(dict(estimates=[item])))
        with self.assertRaises(ValueError):
            review(self.root, "micro", self.root/"b")

    def test_private_outputs(self):
        (self.root/".git").mkdir()
        with self.assertRaises(ValueError):
            private_path(self.root/"docs")
        self.assertEqual(private_path(self.root/"private/demo"), self.root/"private/demo")
