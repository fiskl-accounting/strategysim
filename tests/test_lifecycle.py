from pathlib import Path
import json
import tempfile
import unittest
import zipfile

from examples.lifecycle import evaluate, hurdle, study
from strategysim.lifecycle import PLANS, draw, simulate, validate

ROOT = Path(__file__).resolve().parents[1]


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads((ROOT/"benchmarks/saas/helpdesk.json").read_text())
        self.d = json.loads((ROOT/"scenarios/lifecycle.json").read_text())
        self.simple = self.d | dict(churn=0, upgrade=0, downgrade=0, early_loss=0, ranges={})

    def test_paid_target_and_budget(self):
        rows = simulate(self.profile,self.simple,"acquire")
        self.assertEqual(sum(r["new_accounts"] for r in rows), 1000)
        self.assertAlmostEqual(rows[-1]["accounts"], 5000)
        self.assertAlmostEqual(rows[-1]["units"], 36500)
        self.assertAlmostEqual(rows[-1]["closing_mrr"], 657000)
        for r in rows:
            for key in ("original_nrr","original_grr","monthly_nrr","monthly_grr"):
                self.assertAlmostEqual(r[key], 1)
        for p in PLANS:
            case = simulate(self.profile,self.simple,p)
            self.assertEqual(sum(r["spend"] for r in case), 0 if p=="hold" else 312500)
            self.assertFalse(any(r["spend"] for r in case[12:]))

    def test_one_offer_only(self):
        rows = simulate(self.profile,self.simple | dict(take_up=1),"expand")
        self.assertAlmostEqual(sum(r["acceptances"] for r in rows),4000)
        self.assertAlmostEqual(rows[-1]["units"],4000*(8*.5+20*.35+32*.15))
        self.assertAlmostEqual(rows[-1]["original_grr"],1)
        self.assertGreater(rows[-1]["original_nrr"],1)
        self.assertEqual(rows[-1]["new_mrr"],0)

    def test_shrinking_and_losing_customers(self):
        d = self.simple | dict(downgrade=1)
        rows = simulate(self.profile,d,"hold")
        self.assertAlmostEqual(rows[-1]["units"],12000)
        self.assertAlmostEqual(rows[-1]["original_grr"],3/7.3)
        rows = simulate(self.profile,self.simple | dict(churn=1),"hold")
        self.assertEqual(rows[0]["churn_mrr"],525600)
        self.assertEqual(rows[-1]["original_nrr"],0)
        self.assertIsNone(rows[-1]["monthly_nrr"])

    def test_early_loss_once_for_new_accounts_only(self):
        d = self.simple | dict(early_loss=.2,campaign_months=1)
        rows = simulate(self.profile,d,"acquire")
        self.assertAlmostEqual(rows[0]["accounts"],5000)
        self.assertAlmostEqual(rows[1]["accounts"],4800)
        self.assertAlmostEqual(rows[-1]["accounts"],4800)
        self.assertAlmostEqual(rows[-1]["original_nrr"],1)

    def test_reconciliation(self):
        for plan in PLANS:
            n, units, mrr = 4000, 29200, 525600
            for r in simulate(self.profile,self.d,plan):
                n += r["new_accounts"]-r["churned_accounts"]
                units += r["added_units"]+r["new_units"]-r["dropped_units"]-r["churned_units"]
                mrr += r["new_mrr"]+r["expansion_mrr"]-r["contraction_mrr"]-r["churn_mrr"]
                self.assertAlmostEqual(r["accounts"],n)
                self.assertAlmostEqual(r["units"],units)
                self.assertAlmostEqual(r["closing_mrr"],mrr)
                self.assertAlmostEqual(r["net"],15*units-3*n-r["spend"])
                self.assertLessEqual(r["original_grr"],r["original_nrr"]+1e-12)

    def test_base_and_break_even(self):
        prices = validate(self.profile,self.d)
        _, cases = evaluate(self.profile,self.d,prices,[12,36])
        for h, target in ((12,31259.93),(36,-471843.11)):
            r = cases[h]
            self.assertAlmostEqual(r["expand"]["gain"]-r["acquire"]["gain"],target,delta=.01)
            rate, _ = hurdle(r,self.d)
            _, rerun = evaluate(self.profile,self.d | dict(take_up=rate),prices,[h])
            self.assertAlmostEqual(rerun[h]["expand"]["gain"],r["acquire"]["gain"],places=6)

    def test_usage_and_overages(self):
        for model in ("developer","tiered","hybrid"):
            profile = json.loads((ROOT/f"benchmarks/saas/{model}.json").read_text())
            d = self.simple | dict(levels=[20,120,500,1000])
            result = simulate(profile,d,"expand")
            self.assertGreater(result[-1]["original_nrr"],1)
            self.assertAlmostEqual(result[-1]["delivery"],result[-1]["units"]*.22)

    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"a"
            study(self.profile,self.d | dict(markets=3),path)
            with zipfile.ZipFile(path/"research.zip") as z:
                self.assertIsNone(z.testzip())
                study(json.loads(z.read("business.json")),json.loads(z.read("lifecycle.json")),path/"b")
            self.assertEqual((path/"markets.csv").read_bytes(),(path/"b/markets.csv").read_bytes())
            self.assertEqual((path/"months.csv").read_bytes(),(path/"b/months.csv").read_bytes())

    def test_validation_and_independent_draws(self):
        for patch in (dict(take_up=2),dict(campaign_months=40),dict(levels=[3,8,8]),
                      dict(levels=[3,8]),dict(ranges={"churn":[.4,.2]}),
                      dict(upgrade=.99),dict(new_payers=True),dict(markets=1)):
            with self.assertRaises(ValueError):
                validate(self.profile,self.d | patch)
        self.assertEqual(draw(self.d,3)["churn"],
                         draw(self.d | dict(ranges={"churn":self.d["ranges"]["churn"]}),3)["churn"])
