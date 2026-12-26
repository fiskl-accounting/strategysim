import csv
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from examples import calibrate as c

DATA = "2026-01,4600,100,100,2,100,30\n2026-02,8900,200,200,1,50,30\n"


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"study"
        c.init(self.root, "Example")
        self.months = self.root/"monthly.csv"
        self.answers = self.root/"answers.csv"

    def ingest(self, body, monthly=True, replace=False):
        path = self.months if monthly else self.answers
        path.write_text(",".join(c.MONTHS if monthly else c.FIELDS)+"\n"+body, encoding="utf-8-sig")
        return c.ingest(self.root, path, replace)

    def test_pooled_and_missing(self):
        state = self.ingest(DATA)
        p = state["profile"]
        self.assertEqual((p["monthly_price"], p["direct_churn"], p["delegation"]), (45, .01, .4))
        self.assertEqual(state["evidence"]["delegation"]["status"], "observed")
        self.assertEqual(len(state["import_warnings"]), 1)
        self.assertFalse(any("authorise" in q for q in state["questions"]))
        self.assertIn("monthly_fee", state["unknown"])
        self.assertNotIn("direct_churn", state["unknown"])
        with self.assertRaises(ValueError):
            self.ingest(DATA)
        state = self.ingest("2026-03,0,0,0,0,3,1\n", replace=True)
        self.assertEqual(state["profile"]["monthly_price"], 45)
        self.assertEqual(state["profile"]["delegation"], 1/3)
        self.assertEqual(c.entries(self.root)[1]["profile"]["delegation"], .4)

    def test_csv_rejection_does_not_change_journal(self):
        for data in (DATA*2, "", "2026-01,1,0,0,0,0,0", "2026-01,0,0,2,3,0,0",
                     "2026-01,0,0,0,0,1,2", "2026-01,1,1,1,1,1,1,extra", "bad"):
            with self.assertRaises(ValueError):
                self.ingest(data)
        for data in ("name,42,observed,Unknown", "budget,50000,guessed,Quote",
                     "discount,2,observed,CRM", "delegation,0.5,estimated,CRM\ndelegation,1,observed,CRM"):
            with self.assertRaises(ValueError):
                self.ingest(data, False)
        self.assertEqual(len(c.entries(self.root)), 1)

    def test_study_and_portable_history(self):
        self.ingest(DATA)
        self.ingest('monthly_fee,6000,estimated,Quote\nblackout,"[12,1]",unknown,Scenario', False)
        e = c.studio.EXAMPLE | {"markets": 10}
        (self.root/"experiment.json").write_text(json.dumps(e))
        (self.root/"ranges.json").write_text('{"delegation":[0,0.4,1,1],"monthly_fee":[100000]}')
        item = c.analyse(self.root, "pilot")
        self.assertIn("blackout", item["unknown"])
        self.assertEqual(len(item["ranking"]), 2)
        folder = self.root/"studies/pilot"
        with (folder/"sensitivity.csv").open() as f:
            results = list(csv.DictReader(f))
        self.assertEqual(len(results), 3)
        self.assertEqual({r["baseline_status"] for r in results}, {"observed", "estimated"})
        for r in results:
            diff = c.studio.difference(folder/"base", folder/("case-"+r["case"]))
            self.assertEqual(list(diff["changed_inputs"]), [r["field"]])
            self.assertEqual(diff["comparisons"][0]["change"], float(r["change"]))
        with self.assertRaises(FileExistsError):
            c.analyse(self.root, "pilot")
        c.append(self.root, "note", text="Pilot", follow_up="Measure approvals")
        archive = self.root.parent/"study.zip"
        c.export(self.root, archive)
        restored = self.root.parent/"new"
        with ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            self.assertNotIn("monthly.csv", z.namelist())
            self.assertNotIn("answers.csv", z.namelist())
            z.extractall(restored)
        self.assertEqual(c.entries(self.root), c.entries(restored))
        self.assertEqual(c.guide(self.root), c.guide(restored))
        self.assertEqual(c.analyse(restored, "second")["ranking"], item["ranking"])

    def test_cash_ranking(self):
        (self.root/"experiment.json").write_text(json.dumps(c.studio.EXAMPLE | {"markets": 5}))
        item = c.analyse(self.root, "operating", "cash")
        with (self.root/"studies/operating/sensitivity.csv").open() as f:
            cases = list(csv.DictReader(f))
        self.assertEqual(item["ranking"][0]["metric"], "cash")
        self.assertIn("<option selected>Cash", (self.root/"studies/operating/base/report.html").read_text())
        self.assertEqual(sum(item["comparisons"][0]["cash_"+k] for k in ("wins","losses","ties")), 5)
        self.assertEqual(item["ranking"][0]["max_change"],
                         max(abs(float(r["cash_change"])) for r in cases))
        for r in cases:
            self.assertEqual(r["conflicting"] == "True", float(r["cash"])*float(r["tested"]) < 0)

    def test_protect_existing_workspace(self):
        with self.assertRaises(FileExistsError):
            c.init(self.root, "Other")
        for name in ("../other", "", "/absolute"):
            with self.assertRaises(ValueError):
                c.analyse(self.root, name)
