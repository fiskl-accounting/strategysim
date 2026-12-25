import json
import unittest
from pathlib import Path
from dataclasses import replace
from strategysim.engine import Engine, Scenario, Decision, OUTSIDE

ROOT=Path(__file__).resolve().parents[1]
def scenario():
    return Scenario.from_dict(json.loads((ROOT/'scenarios/demo.json').read_text()))

class EngineTests(unittest.TestCase):
    def test_opening_state(self):
        e=Engine(scenario())
        row=next(r for r in e.opening_rows() if r['company']=='challenger')
        self.assertEqual(row['mrr'],50000)
        self.assertEqual(row['cash'],250000)
    def test_customer_conservation_and_cash(self):
        e=Engine(scenario())
        for _ in range(36):
            rows,markets,flows=e.step(e.baseline_decisions())
            for r in rows:
                self.assertAlmostEqual(r['cash'],r['opening_cash']+r['revenue']-r['costs'],places=6)
                self.assertAlmostEqual(r['customers'],r['opening_customers']+r['acquired']-r['lost'],places=6)
                self.assertGreaterEqual(r['customers'],0)
                self.assertAlmostEqual(r['mrr'],r['customers']*r['price'],places=6)
            for m in markets:
                self.assertAlmostEqual(m['population'],m['outside']+m['subscribed'],places=6)
    def test_order_independence_and_seed(self):
        s=scenario(); a=Engine(s,11); b=Engine(replace(s,companies=s.companies[::-1],segments=s.segments[::-1]),11)
        for _ in range(12):
            d=b.baseline_decisions()
            self.assertEqual(a.step(a.baseline_decisions()),b.step(dict(reversed(list(d.items())))))
    def test_no_market_movement(self):
        s=scenario()
        e=Engine(replace(s,segments=tuple(replace(x,search_rate=0,review_rate=0,involuntary_churn=0,monthly_growth=0) for x in s.segments)))
        rows,_,_=e.step(e.baseline_decisions())
        r=next(r for r in rows if r['company']=='challenger')
        self.assertAlmostEqual(r['mrr'],50000)
        self.assertAlmostEqual(r['cash'],250000+50000-66666.6666667)
    def test_price_affects_demand(self):
        a=Engine(scenario()); b=Engine(scenario())
        d=b.baseline_decisions(); d['challenger']=replace(d['challenger'],price=20)
        ra,_,_=a.step(a.baseline_decisions()); rb,_,_=b.step(d)
        self.assertGreater(next(r['customers'] for r in rb if r['company']=='challenger'),next(r['customers'] for r in ra if r['company']=='challenger'))
    def test_rd_is_delayed(self):
        e=Engine(scenario())
        initial=e.state['challenger'].quality
        for _ in range(e.scenario.rd_delay):
            e.step(e.baseline_decisions())
            self.assertEqual(e.state['challenger'].quality,initial)
        e.step(e.baseline_decisions())
        self.assertGreater(e.state['challenger'].quality,initial)
    def test_invalid_decision_atomic(self):
        e=Engine(scenario()); before=e.opening_rows()
        d=e.baseline_decisions(); d['challenger']=Decision(40,1e10,0)
        with self.assertRaises(ValueError): e.step(d)
        self.assertEqual(e.month,0); self.assertEqual(e.opening_rows(),before)
        d=e.baseline_decisions(); d['challenger']=Decision(float('nan'),0,0)
        with self.assertRaises(ValueError): e.step(d)
    def test_insolvency_releases_customers(self):
        s=scenario()
        e=Engine(replace(s,companies=tuple(replace(c,cash=0,fixed_cost=1e9) if c.id=='challenger' else c for c in s.companies)))
        rows,market,flows=e.step(e.baseline_decisions())
        self.assertFalse(e.state['challenger'].active)
        self.assertTrue(any(f['reason']=='insolvency' for f in flows))
        self.assertTrue(all(h['challenger']==0 for h in e.holdings.values()))
        for m in market: self.assertAlmostEqual(m['population'],m['outside']+m['subscribed'],places=6)
        self.assertNotIn('challenger',e.baseline_decisions())
        e.step(e.baseline_decisions())
    def test_no_companies_can_remain(self):
        s=scenario()
        e=Engine(replace(s,companies=tuple(replace(c,cash=0,fixed_cost=1e12) for c in s.companies)))
        e.step(e.baseline_decisions())
        self.assertFalse(e.baseline_decisions())
        _,markets,_=e.step({})
        for m in markets: self.assertAlmostEqual(m['population'],m['outside'])
    def test_invalid_segments(self):
        s=scenario()
        with self.assertRaises(ValueError): Engine(replace(s,segments=(replace(s.segments[0],search_rate=2),*s.segments[1:])))

if __name__=='__main__': unittest.main()
