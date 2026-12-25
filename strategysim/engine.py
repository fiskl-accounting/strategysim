"""Dependency-free expected-value cohort simulation. Currency is USD, time is months."""
from dataclasses import dataclass, field, asdict
from math import exp, log, log1p, fsum, isfinite
from copy import deepcopy
import random

OUTSIDE = "__outside__"


def finite(value, name, minimum=0, maximum=float("inf")):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be a finite number in [{minimum}, {maximum}]")
    return float(value)


@dataclass(frozen=True)
class Segment:
    id: str
    outside: float
    monthly_growth: float
    search_rate: float
    review_rate: float
    involuntary_churn: float
    price_reference: float
    price_sensitivity: float
    quality_sensitivity: float
    switching_bonus: float
    outside_weight: float


@dataclass(frozen=True)
class Company:
    id: str
    name: str
    cash: float
    price: float
    quality: float
    awareness: dict[str, float]
    customers: dict[str, float]
    fixed_cost: float
    unit_cost: float
    marketing: float
    rd: float
    marketing_scale: float
    rd_scale: float


@dataclass(frozen=True)
class Decision:
    price: float
    marketing: float
    rd: float


@dataclass
class CompanyState:
    cash: float
    price: float
    quality: float
    active: bool = True
    pipeline: dict[int, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Scenario:
    name: str
    companies: tuple[Company, ...]
    segments: tuple[Segment, ...]
    rd_delay: int = 3
    rd_efficiency: float = 0.025
    marketing_elasticity: float = 0.7
    market_shock: float = 0.0

    @classmethod
    def from_dict(cls, raw):
        data = dict(raw)
        data.pop("notes", None)
        data["companies"] = tuple(Company(**x) for x in data["companies"])
        data["segments"] = tuple(Segment(**x) for x in data["segments"])
        return cls(**data)


class Engine:
    def __init__(self, scenario: Scenario, seed=42):
        self.scenario = deepcopy(scenario)
        scenario = self.scenario
        self.rng = random.Random(seed)
        self.month = 0
        self.companies = {c.id: c for c in sorted(scenario.companies, key=lambda c:c.id)}
        self.segments = {s.id: s for s in sorted(scenario.segments, key=lambda s:s.id)}
        if not self.companies or not self.segments or OUTSIDE in self.companies:
            raise ValueError("Need companies and segments; reserved outside id")
        if len(self.companies) != len(scenario.companies) or len(self.segments) != len(scenario.segments):
            raise ValueError("Duplicate ids")
        if type(scenario.rd_delay) is not int or scenario.rd_delay < 1:
            raise ValueError("rd_delay must be a positive integer")
        finite(scenario.rd_efficiency, "rd_efficiency", maximum=1)
        finite(scenario.marketing_elasticity, "marketing_elasticity", maximum=5)
        finite(scenario.market_shock, "market_shock", maximum=1)
        for s in self.segments.values():
            for k in ("outside", "price_sensitivity", "quality_sensitivity", "switching_bonus"):
                finite(getattr(s,k), k)
            finite(s.monthly_growth, "monthly_growth", maximum=1)
            for k in ("search_rate","review_rate","involuntary_churn"):
                finite(getattr(s,k), k, maximum=1)
            for k in ("outside_weight","price_reference"):
                finite(getattr(s,k), k, minimum=1e-9)
        for c in self.companies.values():
            for k in ("cash","fixed_cost","unit_cost","marketing","rd"):
                finite(getattr(c,k), k)
            for k in ("price","marketing_scale","rd_scale"):
                finite(getattr(c,k), k, minimum=1e-9)
            finite(c.quality, "quality", maximum=1)
            if set(c.customers) != set(self.segments) or set(c.awareness) != set(self.segments):
                raise ValueError("Each company needs exact segment keys for customers and awareness")
            for value in c.customers.values(): finite(value,"customers")
            for value in c.awareness.values(): finite(value,"awareness", minimum=1e-12, maximum=1)
        self.state = {i:CompanyState(c.cash,c.price,c.quality) for i,c in self.companies.items()}
        self.holdings = {s:{OUTSIDE:seg.outside, **{i:c.customers[s] for i,c in self.companies.items()}} for s,seg in self.segments.items()}

    def observe(self, company_id):
        """Policy contract: own state and public competitor price/quality/customer estimates only."""
        own = self.state[company_id]
        return {"month":self.month, "own":asdict(own),
                "own_customers":{s:h[company_id] for s,h in self.holdings.items()},
                "own_fixed_cost":self.companies[company_id].fixed_cost,
                "competitors":{i:{"price":v.price,"quality":v.quality,"active":v.active,
                                  "customers":fsum(h[i] for h in self.holdings.values())}
                               for i,v in self.state.items() if i != company_id}}

    def baseline_decisions(self):
        """Static budgets, reduced pro-rata if cash cannot cover fixed costs and spend."""
        decisions = {}
        for i,c in self.companies.items():
            st = self.state[i]
            if not st.active: continue
            budget = c.marketing+c.rd
            factor = min(1, max(0, st.cash-c.fixed_cost)/budget) if budget else 0
            decisions[i] = Decision(st.price,c.marketing*factor,c.rd*factor)
        return decisions

    def opening_rows(self):
        return [{"month":self.month, "company":i, "name":c.name, "cash":v.cash,
                 "customers":n, "mrr":n*v.price if v.active else 0, "price":v.price,
                 "quality":v.quality,"active":v.active}
                for i,c in self.companies.items() for v in [self.state[i]]
                for n in [fsum(h[i] for h in self.holdings.values())]]

    def step(self, decisions: dict[str, Decision]):
        """Validate every decision before changing state. Resolve all companies together."""
        active = {i for i,v in self.state.items() if v.active}
        if set(decisions) != active:
            raise ValueError("Provide exactly one decision per active company")
        for i,d in decisions.items():
            finite(d.price,"price",minimum=1e-9)
            finite(d.marketing,"marketing"); finite(d.rd,"rd")
            available = max(0,self.state[i].cash-self.companies[i].fixed_cost)
            if d.marketing+d.rd > available+1e-6:
                raise ValueError(f"{i}: discretionary spend exceeds opening cash less fixed costs")
        self.month += 1
        ids = sorted(active)
        before = {i:fsum(h[i] for h in self.holdings.values()) for i in self.companies}
        # Mature prior investments before current customers evaluate; current spend cannot improve quality instantly.
        for i in ids:
            v,c,d = self.state[i],self.companies[i],decisions[i]
            v.price = d.price
            v.quality = min(1.0,v.quality+v.pipeline.pop(self.month,0))
            due = self.month+self.scenario.rd_delay
            v.pipeline[due] = self.scenario.rd_efficiency*log1p(d.rd/c.rd_scale)
        market_rows = []
        flow_rows = []
        for sid,s in self.segments.items():
            old = self.holdings[sid]
            population = fsum(old.values())
            growth = population*s.monthly_growth*(1+self.rng.uniform(-self.scenario.market_shock,self.scenario.market_shock))
            outside = old[OUTSIDE]+growth
            new = {i:0.0 for i in old}
            # Log weights allow stable softmax, explicit outside option and calibrated visibility.
            u = {OUTSIDE:log(s.outside_weight)}
            for i in ids:
                c,v,d = self.companies[i],self.state[i],decisions[i]
                u[i] = (log(c.awareness[sid])-s.price_sensitivity*log(v.price/s.price_reference)
                        +s.quality_sensitivity*v.quality
                        +self.scenario.marketing_elasticity*log1p(d.marketing/c.marketing_scale))
            def move(src,dst,count,reason):
                if count:
                    new[dst]+=count
                    flow_rows.append({"month":self.month,"segment":sid,"from":src,"to":dst,"customers":count,"reason":reason})
            def allocate(origin,mass):
                vals = dict(u)
                # An existing subscriber already knows their own vendor. Do not
                # penalize renewal merely because that vendor has low visibility.
                if origin != OUTSIDE:
                    vals[origin] += s.switching_bonus-log(self.companies[origin].awareness[sid])
                hi = max(vals.values())
                weights = {j:exp(w-hi) for j,w in vals.items()}
                total = fsum(weights.values())
                for j,w in weights.items():
                    move(origin,j,mass*w/total,"choice")
            move(OUTSIDE,OUTSIDE,outside*(1-s.search_rate),"not_searching")
            allocate(OUTSIDE,outside*s.search_rate)
            for i in ids:
                n = old[i]
                forced = n*s.involuntary_churn
                remaining = n-forced
                move(i,OUTSIDE,forced,"involuntary_churn")
                move(i,i,remaining*(1-s.review_rate),"not_reviewing")
                allocate(i,remaining*s.review_rate)
            if abs(fsum(new.values())-population-growth) > max(1e-7,population*1e-12):
                raise RuntimeError("Customer population not conserved")
            self.holdings[sid] = new
            market_rows.append({"month":self.month,"segment":sid,"population":population+growth,"new_market_entrants":growth})
        rows=[]
        for i,c in self.companies.items():
            v=self.state[i]
            if i not in active: continue
            d=decisions[i]
            billable=fsum(h[i] for h in self.holdings.values())
            acquired=fsum(f["customers"] for f in flow_rows if f["to"]==i and f["from"]!=i)
            lost=fsum(f["customers"] for f in flow_rows if f["from"]==i and f["to"]!=i)
            opening_cash=v.cash
            revenue=billable*d.price
            variable=billable*c.unit_cost
            costs=c.fixed_cost+variable+d.marketing+d.rd
            v.cash=opening_cash+revenue-costs
            if v.cash < 0:
                v.active=False
                v.pipeline.clear()
                # Negative cash denotes an unmet funding gap, not bank credit.
                for sid,h in self.holdings.items():
                    n=h[i]
                    if n:
                        flow_rows.append({"month":self.month,"segment":sid,"from":i,"to":OUTSIDE,"customers":n,"reason":"insolvency"})
                    h[OUTSIDE]+=n
                    h[i]=0
                lost+=billable
            closing=fsum(h[i] for h in self.holdings.values())
            rows.append({"month":self.month,"company":i,"name":c.name,"opening_cash":opening_cash,
                         "cash":v.cash,"opening_customers":before[i],"customers":closing,"acquired":acquired,
                         "lost":lost,"billed_customers":billable,"revenue":revenue,"fixed_cost":c.fixed_cost,
                         "variable_cost":variable,"marketing":d.marketing,"rd":d.rd,"costs":costs,
                         "profit":revenue-costs,"mrr":closing*d.price,"price":d.price,"quality":v.quality,"active":v.active})
        for row in market_rows:
            h=self.holdings[row["segment"]]
            row.update(outside=h[OUTSIDE],subscribed=fsum(h[i] for i in self.companies))
        return rows,market_rows,flow_rows
