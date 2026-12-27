import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.profile import initialise, review, load
from examples.investment import study
from strategysim.pricing import quote, quotes


def tariff(model, n=1, **options):
    return dict(model=model, unit_cost=.25, mix=[[n,1]], **options)


class PricingTests(unittest.TestCase):
    def test_graduated_and_volume(self):
        for mode, totals in [("graduated", [0,20,21,30,30.5]), ("volume",[0,20,11,20,10.5])]:
            for n, expected in zip((0,10,11,20,21), totals):
                r = tariff("tiered", n, mode=mode, tiers=[[10,2],[20,1],[None,.5]])
                self.assertEqual(quote(r)["list_price"], expected)

    def test_included_units_still_cost_money(self):
        for n, expected in ((0,25),(50,25),(51,25.4)):
            r = tariff("hybrid", n, base=25, included=50, unit_price=.4)
            self.assertEqual(quote(r)["list_price"], expected)
            self.assertEqual(quote(r)["unit_expense"], n*.25)

    def test_bill_before_averaging(self):
        r = tariff("hybrid", base=10, included=10, unit_price=1)
        r["mix"] = [[0,.5],[20,.5]]
        self.assertEqual(quote(r)["list_price"], 15)
        self.assertEqual(quote(tariff("usage", 0, unit_price=2))["list_price"], 0)
        self.assertEqual(quote(tariff("per_seat", 6, unit_price=11))["list_price"], 66)

    def test_invalid_inputs(self):
        r = tariff("tiered", mode="volume", tiers=[[10,2],[None,1]])
        for bad in (dict(mode="bogus"),dict(tiers=[[1,2],[1,2],[None,0]]),
                    dict(tiers=[[None,1],[10,1]]),dict(tiers=[[10,1]]),
                    dict(mix=[]),dict(mix=[[1,.2]]),dict(mix=[[True,1]]),
                    dict(unit_cost=-1),dict(unit_cost=float("nan")),dict(extra=0)):
            with self.assertRaises(ValueError):
                quote(r | bad)
        for n in (0, .5, -1):
            with self.assertRaises(ValueError):
                quote(tariff("per_seat", n, unit_price=9))
        with self.assertRaises(ValueError):
            quotes({"direct": r}, ["direct","partner"])

    def test_historical_inputs_and_calibration(self):
        self.assertEqual(quotes("flat", ["direct"]), {})
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"demo"
            preset = dict(channels=["direct"], pricing=dict(direct=tariff("usage",unit_price=2)))
            initialise(folder, "Demo", "2026-06-30", "2026-12-27", preset=preset)
            with (folder/"observations.csv").open("a") as f:
                f.write("2026-02,2026-04-01,small,direct,price,500,10,finance\n")
            with self.assertRaisesRegex(ValueError, "Aggregate price"):
                review(folder,"small",folder/"review")

    def test_two_channels_and_replay(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"test"
            rates = dict(direct=tariff("per_seat",3,unit_price=10),
                         partner=tariff("hybrid",10,base=30,included=5,unit_price=2))
            preset = dict(channels=["partner","direct"], pricing=rates,
                          deal=dict(discount=.25,commission=.1))
            initialise(folder,"Demo","2026-06-30","2026-12-27",preset=preset)
            review(folder,"small",folder/"review")
            spec = load(folder/"review/investment.json")
            design = load(folder/"review/customers.json") | dict(markets=3)
            out = folder/"run"
            study(spec,design,out)
            study(load(out/"investment.json"),load(out/"customers.json"),folder/"again")
            self.assertEqual((out/"markets.csv").read_bytes(),(folder/"again/markets.csv").read_bytes())
            with (out/"markets.csv").open() as f:
                for row in csv.DictReader(f):
                    direct = float(row["direct_units"])*10
                    partner = float(row["partner_units"])*4*.75
                    self.assertAlmostEqual(float(row["commission"]),partner*.1)
                    self.assertAlmostEqual(float(row["revenue"]),direct+partner)
                    self.assertAlmostEqual(float(row["delivery"]),
                                           (float(row["direct_units"])+float(row["partner_units"]))* .25)
                    costs = ("delivery","commission","support","service","payroll","acquisition",
                             "migration_spend","build_cost","running_cost")
                    self.assertAlmostEqual(float(row["net"]),direct+partner-sum(float(row[k]) for k in costs))
