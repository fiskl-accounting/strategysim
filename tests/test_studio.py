import csv
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from examples import studio as s
from strategysim.season import controls, Market


class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = s.profile()
        self.e = dict(s.EXAMPLE, markets=3, strategies={
            "Unassisted": s.BASE, "Booked": s.BASE | {"staffing": "booked"},
            "Mixed": s.BASE | {"upgrade": False, "direct_share": .5},
            "Custom": s.BASE | {"direct_share": .25, "spend_fraction": .8}})

    def test_archive_and_parity(self):
        dest = self.root / "first"
        s.run(self.p, self.e, dest)
        with ZipFile(dest / "research.zip") as archive:
            self.assertEqual(set(archive.namelist()), set(s.FILES))
            self.assertIsNone(archive.testzip())
            rows = list(csv.DictReader(archive.read("markets.csv").decode().splitlines()))
        self.assertEqual(len(rows), 12)
        deal = s.growth.Deal(**s.load(s.ROOT/"scenarios/distribution.json"))
        limits = s.growth.Limits(**s.load(s.ROOT/"scenarios/growth.json"))
        for seed in range(30001, 30004):
            expected = {r["strategy"]: r["value_score"] for r in controls(deal, limits, Market(seed))}
            actual = {r["strategy"]: float(r["value_score"]) for r in rows if int(r["seed"]) == seed}
            self.assertEqual(actual["Unassisted"], expected["adaptive_upgrade_none"])
            self.assertEqual(actual["Booked"], expected["adaptive_upgrade_booked"])
            self.assertEqual(actual["Mixed"], expected["hybrid_none"])
        with self.assertRaises(FileExistsError):
            s.run(self.p, self.e, dest)

    def test_history_snapshot_and_replay(self):
        left, right = self.root/"a", self.root/"b"
        s.run(self.p, self.e, left)
        self.p["delegation"] = .5
        s.run(self.p, self.e, right)
        self.assertEqual(len(s.history(self.root)), 2)
        diff = s.difference(left, right)
        self.assertEqual(diff["changed_inputs"], {"delegation": [1, .5]})
        self.assertEqual(diff["comparisons"][1]["change"], 0)
        self.assertNotEqual(diff["comparisons"][0]["change"], 0)
        again = self.root/"c"
        s.run(*s.read_run(left)[:2], again)
        for f in ("markets.csv", "report.html"):
            self.assertEqual((left/f).read_bytes(), (again/f).read_bytes())
        s.run(self.p, self.e | {"start": 7}, self.root/"d")
        with self.assertRaises(ValueError):
            s.difference(left, self.root/"d")

    def test_validation_and_html(self):
        for patch in ({"budget": 2}, {"blackout": [0]}, {"assisted_slots": True},
                      {"monthly_price": float("nan")}, {"delegation": 1.5}, {"extra": 2}):
            with self.assertRaises(ValueError):
                s.validate(self.p | patch, self.e)
        for patch in ({"direct_share": -1}, {"staffing": "invalid"}, {"upgrade": 1}):
            with self.assertRaises(ValueError):
                s.validate(self.p, self.e | {"strategies": {"Unassisted": s.BASE, "X": s.BASE | patch}})
        s.run(self.p | {"business": "</script><script>alert(1)"}, self.e, self.root/"safe")
        html = (self.root/"safe/report.html").read_text()
        self.assertNotIn("</script><script>", html)
        self.assertNotIn("https://", html)
