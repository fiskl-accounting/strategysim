"""Dependency-free expected-value cohort simulation. Currency is USD, time is months."""
from dataclasses import dataclass, field, asdict
from math import exp, log, log1p, fsum, isfinite
from copy import deepcopy
import random

from .economics import Economics
from .product import allocation, fit, validate_vector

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
    preferences: dict[str, float] = field(default_factory=dict)
    minimum_capabilities: dict[str, float] = field(default_factory=dict)
    switching_cost: float = 0
    referral_source: str | None = None
    referrals_per_account: float = 0
    referral_capability: str | None = None
    extra_referrals: dict[str, float] = field(default_factory=dict)
    strict_fraction: float = 1
    price_multiplier: float = 1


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
    capabilities: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Decision:
    price: float
    marketing: float
    rd: float
    rd_allocation: dict[str, float] | None = None
    targeting: dict[str, float] | None = None


@dataclass
class CompanyState:
    cash: float
    price: float
    quality: float
    active: bool = True
    pipeline: dict[int, float] = field(default_factory=dict)
    capabilities: dict[str, float] = field(default_factory=dict)
    brand: dict[str, float] = field(default_factory=dict)
    feature_rd: float = 0
    technical_debt: float = 0
    satisfaction: dict[str, float] = field(default_factory=dict)
    releases: dict[int, dict[str, float]] = field(default_factory=dict)


@dataclass(frozen=True)
class Scenario:
    name: str
    companies: tuple[Company, ...]
    segments: tuple[Segment, ...]
    rd_delay: int = 3
    rd_efficiency: float = 0.025
    marketing_elasticity: float = 0.7
    market_shock: float = 0.0
    capability_names: tuple[str, ...] = ()
    economics: Economics | None = None

    @classmethod
    def from_dict(cls, raw):
        data = dict(raw)
        data.pop("notes", None)
        if "capability_names" in data:
            if not isinstance(data["capability_names"], (list, tuple)):
                raise ValueError("capability_names must be an array")
            data["capability_names"] = tuple(data["capability_names"])
        if "economics" in data:
            if not isinstance(data["economics"], dict):
                raise ValueError("economics must be an object")
            data["economics"] = Economics(**data["economics"])
        defaults = {"quality": 0.0} if data.get("capability_names") else {}
        data["companies"] = tuple(Company(**(defaults | x)) for x in data["companies"])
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
        keys = scenario.capability_names
        if any(not isinstance(k, str) or not k.strip() for k in keys) or len(set(keys)) != len(keys):
            raise ValueError("Capability names must be unique nonempty strings")
        for s in self.segments.values():
            validate_vector(s.preferences, keys, s.id + ".preferences", shares=bool(keys))
            floors = s.minimum_capabilities
            if not isinstance(floors, dict) or not set(floors) <= set(keys):
                raise ValueError(f"{s.id}: unknown minimum capabilities")
            for key, value in floors.items():
                finite(value, f"{s.id}.minimum_capabilities.{key}", maximum=1)
            finite(s.strict_fraction, "strict_fraction", maximum=1)
            finite(s.price_multiplier, "price_multiplier", minimum=1e-6)
            if not isinstance(s.extra_referrals, dict) or not set(s.extra_referrals) <= set(self.segments):
                raise ValueError("Unknown extra referral source")
            if s.extra_referrals and (not s.referral_source or s.referral_source in s.extra_referrals):
                raise ValueError("Extra referral sources must supplement a distinct primary source")
            for rate in s.extra_referrals.values():
                finite(rate, "extra referral rate")
            finite(s.switching_cost, "switching_cost")
            finite(s.referrals_per_account, "referrals_per_account")
            if s.referral_source is None:
                if s.referrals_per_account or s.referral_capability is not None:
                    raise ValueError(f"{s.id}: missing referral_source")
            elif not isinstance(s.referral_source, str) or s.referral_source not in self.segments:
                raise ValueError(f"{s.id}: unknown referral_source")
            if s.referral_capability is not None and s.referral_capability not in keys:
                raise ValueError(f"{s.id}: unknown referral_capability")
            for k in ("outside", "price_sensitivity", "quality_sensitivity", "switching_bonus"):
                finite(getattr(s,k), k)
            finite(s.monthly_growth, "monthly_growth", maximum=1)
            for k in ("search_rate","review_rate","involuntary_churn"):
                finite(getattr(s,k), k, maximum=1)
            for k in ("outside_weight","price_reference"):
                finite(getattr(s,k), k, minimum=1e-9)
        for c in self.companies.values():
            validate_vector(c.capabilities, keys, c.id + ".capabilities")
            for k in ("cash","fixed_cost","unit_cost","marketing","rd"):
                finite(getattr(c,k), k)
            for k in ("price","marketing_scale","rd_scale"):
                finite(getattr(c,k), k, minimum=1e-9)
            finite(c.quality, "quality", maximum=1)
            if set(c.customers) != set(self.segments) or set(c.awareness) != set(self.segments):
                raise ValueError("Each company needs exact segment keys for customers and awareness")
            for value in c.customers.values(): finite(value,"customers")
            for value in c.awareness.values(): finite(value,"awareness", minimum=1e-12, maximum=1)
        self.partial = any(s.strict_fraction != 1 for s in self.segments.values())
        self.tiered = any(s.price_multiplier != 1 for s in self.segments.values())
        self.has_floors = any(s.minimum_capabilities for s in self.segments.values())
        self.has_referrals = any(s.referral_source is not None for s in self.segments.values())
        self.state = {i:CompanyState(c.cash,c.price,fsum(c.capabilities.values())/len(keys) if keys else c.quality, capabilities=dict(c.capabilities)) for i,c in self.companies.items()}
        self.holdings = {s:{OUTSIDE:seg.outside, **{i:c.customers[s] for i,c in self.companies.items()}} for s,seg in self.segments.items()}

        if scenario.economics:
            for state in self.state.values():
                state.brand = {sid: 0 for sid in self.segments}
                state.satisfaction = {sid: .5 for sid in self.segments}

    def product_fit(self, company_id, segment_id):
        state = self.state[company_id]
        if not self.scenario.capability_names:
            return state.quality
        return fit(state.capabilities, self.segments[segment_id].preferences)

    def missing_capabilities(self, company_id, segment_id):
        scores = self.state[company_id].capabilities
        floors = self.segments[segment_id].minimum_capabilities
        return sorted(k for k, threshold in floors.items() if scores[k] < threshold)

    def referral_leads(self, segment, opening, eligible, pool):
        """Scale recommendations proportionally to the available non-searchers."""
        if not (segment.referrals_per_account or segment.extra_referrals) or not pool:
            return {}
        source = opening[segment.referral_source]
        key = segment.referral_capability
        demand = {i: (source[i] * segment.referrals_per_account +
                      sum(opening[s][i] * rate for s, rate in segment.extra_referrals.items())) *
                  (self.state[i].capabilities[key] if key else 1) for i in eligible}
        total = fsum(demand.values())
        if total > pool:
            return {i: n * (pool / total) for i, n in demand.items()}
        return demand

    def product_rows(self, decisions=None):
        """Closing product scores, fit and accounts by segment, plus R&D paid this month."""
        keys = self.scenario.capability_names
        products, segments = [], []
        if keys:
            for i, state in self.state.items():
                d = (decisions or {}).get(i)
                shares = allocation(keys, d.rd_allocation) if d else {}
                targeting = allocation(tuple(self.segments), d.targeting) if d else {}
                spend = state.feature_rd if self.scenario.economics else (d.rd if d else 0)
                for key in keys:
                    products.append(dict(month=self.month, company=i, capability=key,
                                         score=state.capabilities[key], rd_spend=spend*shares[key] if d else 0))
                for sid, holdings in self.holdings.items():
                    row = dict(month=self.month, company=i, segment=sid,
                               fit=self.product_fit(i, sid), customers=holdings[i],
                               mrr=holdings[i]*state.price*self.segments[sid].price_multiplier, active=state.active)
                    if self.tiered or (d and d.targeting is not None):
                        row["marketing_spend"] = d.marketing * targeting[sid] if d else 0
                    if self.scenario.economics and self.scenario.economics.brand_update:
                        row["brand"] = state.brand[sid]
                    if self.scenario.economics:
                        row["satisfaction"] = state.satisfaction[sid]
                    if self.has_floors:
                        missing = self.missing_capabilities(i, sid)
                        fraction = 1 - self.segments[sid].strict_fraction if missing else 1
                        if self.partial:
                            row["eligible_fraction"] = fraction if state.active else 0
                        row.update(eligible=state.active and fraction > 0,
                                   missing_capabilities="|".join(missing))
                    segments.append(row)
        return products, segments

    def observe(self, company_id):
        """Policy contract: own state and public competitor price/quality/customer estimates only."""
        own = self.state[company_id]
        return {"month":self.month, "own":asdict(own),
                "economics":asdict(self.scenario.economics) if self.scenario.economics else None,
                "preferences":{sid:dict(seg.preferences) for sid,seg in self.segments.items()},
                "market_rules":{sid: {k: deepcopy(getattr(seg, k)) for k in
                                      ("minimum_capabilities", "switching_cost", "referral_source",
                                       "referrals_per_account", "referral_capability", "extra_referrals",
                                       "strict_fraction", "price_multiplier")}
                                for sid, seg in self.segments.items()},
                "own_customers":{s:h[company_id] for s,h in self.holdings.items()},
                "own_fixed_cost":self.companies[company_id].fixed_cost,
                "competitors":{i:{"capabilities":dict(v.capabilities),"price":v.price,"quality":v.quality,"active":v.active,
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

    def mean_satisfaction(self, company):
        weights = {s: h[company] for s, h in self.holdings.items()}
        total = fsum(weights.values())
        values = self.state[company].satisfaction
        return fsum(values[s]*w for s, w in weights.items()) / total if total and values else None

    def mrr(self, company):
        price = self.state[company].price
        return fsum(h[company] * price * self.segments[s].price_multiplier for s, h in self.holdings.items())

    def opening_rows(self):
        return [{"month":self.month, "company":i, "name":c.name, "cash":v.cash,
                 "customers":n, "mrr":self.mrr(i) if self.tiered else n*v.price if v.active else 0, "price":v.price,
                 "quality":v.quality,"active":v.active}
                for i,c in self.companies.items() for v in [self.state[i]]
                for n in [fsum(h[i] for h in self.holdings.values())]]

    def step(self, decisions: dict[str, Decision]):
        """Validate every decision before changing state. Resolve all companies together."""
        active = {i for i,v in self.state.items() if v.active}
        if set(decisions) != active:
            raise ValueError("Provide exactly one decision per active company")
        keys = self.scenario.capability_names
        plans, targets = {}, {}
        for i,d in decisions.items():
            if d.targeting is not None:
                targets[i] = allocation(tuple(self.segments), d.targeting)
            if keys or d.rd_allocation is not None:
                plans[i] = allocation(keys, d.rd_allocation)
            finite(d.price,"price",minimum=1e-9)
            finite(d.marketing,"marketing"); finite(d.rd,"rd")
            available = max(0,self.state[i].cash-self.companies[i].fixed_cost)
            if d.marketing+d.rd > available+1e-6:
                raise ValueError(f"{i}: discretionary spend exceeds opening cash less fixed costs")
        self.month += 1
        ids = sorted(active)
        before = {i:fsum(h[i] for h in self.holdings.values()) for i in self.companies}
        econ = self.scenario.economics
        roadmap, burden, reach = {}, {}, {}
        # Mature prior investments before current customers evaluate; current spend cannot improve quality instantly.
        for i in ids:
            v,c,d = self.state[i],self.companies[i],decisions[i]
            v.price = d.price
            due = self.month + self.scenario.rd_delay
            roadmap[i] = d.rd
            if econ:
                roadmap[i], burden[i] = econ.maintain(v, d.rd, c.rd_scale)
                v.feature_rd = roadmap[i]
                reach[i] = econ.marketing(d.marketing, c.marketing_scale)
            else:
                reach[i] = log1p(d.marketing / c.marketing_scale)
            gain = self.scenario.rd_efficiency * log1p(roadmap[i] / c.rd_scale)
            if keys:
                for key, delta in v.releases.pop(self.month, {}).items():
                    v.capabilities[key] = min(1.0, v.capabilities[key] + delta)
                v.quality = fsum(v.capabilities.values()) / len(keys)
                v.releases[due] = {key: gain * plans[i][key] for key in keys}
            else:
                v.quality = min(1.0, v.quality + v.pipeline.pop(self.month, 0))
                v.pipeline[due] = gain
        lifts = {i: {} for i in ids}
        market_rows = []
        flow_rows = []
        # Segment balances are replaced, never mutated, during choice.
        opening = self.holdings.copy()
        for sid,s in self.segments.items():
            old = self.holdings[sid]
            population = fsum(old.values())
            growth = population*s.monthly_growth*(1+self.rng.uniform(-self.scenario.market_shock,self.scenario.market_shock))
            outside = old[OUTSIDE]+growth
            new = {i:0.0 for i in old}
            # Log weights allow stable softmax, explicit outside option and calibrated visibility.
            u = {OUTSIDE:log(s.outside_weight)}
            strict = [i for i in ids if not self.missing_capabilities(i, sid)]
            eligible = strict if s.strict_fraction == 1 else ids
            for i in ids:
                c,v,d = self.companies[i],self.state[i],decisions[i]
                lift = reach[i]
                if i in targets:
                    spend = d.marketing * targets[i][sid] * len(self.segments)
                    lift = econ.marketing(spend, c.marketing_scale) if econ else log1p(spend / c.marketing_scale)
                lifts[i][sid] = self.scenario.marketing_elasticity * lift
                if i not in eligible:
                    continue
                reputation = v.brand[sid] if econ else 0
                u[i] = (log(c.awareness[sid])-s.price_sensitivity*log(v.price*s.price_multiplier/s.price_reference)
                        +s.quality_sensitivity*self.product_fit(i, sid)
                        +lifts[i][sid]+reputation)
            def move(src,dst,count,reason):
                if count:
                    new[dst]+=count
                    flow_rows.append({"month":self.month,"segment":sid,"from":src,"to":dst,"customers":count,"reason":reason})
            def choose(origin, mass, choices):
                if not mass:
                    return
                vals = {j: u[j] for j in [OUTSIDE, *choices]}
                # An existing subscriber already knows their own vendor. Do not
                # penalize renewal merely because that vendor has low visibility.
                if origin != OUTSIDE:
                    if origin in vals:
                        vals[origin] += s.switching_bonus-log(self.companies[origin].awareness[sid])
                        if econ:
                            vals[origin] += econ.renewal_sensitivity * (self.state[origin].satisfaction[sid] - .5)
                    if s.switching_cost:
                        for j in choices:
                            if j != origin:
                                vals[j] -= s.price_sensitivity * log1p(
                                    s.switching_cost / (12 * self.state[j].price * s.price_multiplier))
                hi = max(vals.values())
                weights = {j:exp(w-hi) for j,w in vals.items()}
                total = fsum(weights.values())
                for j,w in weights.items():
                    move(origin,j,mass*w/total,"choice")
            def allocate(origin, mass):
                if strict == eligible:
                    choose(origin, mass, eligible)
                else:
                    choose(origin, mass*s.strict_fraction, strict)
                    choose(origin, mass*(1-s.strict_fraction), eligible)
            passive = outside * (1 - s.search_rate)
            leads = self.referral_leads(s, opening, eligible, passive)
            reached = fsum(leads.values())
            move(OUTSIDE, OUTSIDE, max(0, passive - reached), "not_searching")
            for i, count in leads.items():
                # A referred buyer knows one vendor and can decline.
                gap = u[OUTSIDE] - (u[i] - log(self.companies[i].awareness[sid]))
                odds = exp(-abs(gap))
                accepted = count * (odds if gap > 0 else 1) / (1 + odds)
                if i not in strict:
                    accepted *= 1 - s.strict_fraction
                move(OUTSIDE, i, accepted, "referral")
                move(OUTSIDE, OUTSIDE, count - accepted, "referral_declined")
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
            if econ:
                for i in ids:
                    v = self.state[i]
                    v.satisfaction[sid] = (econ.satisfaction(
                        v.satisfaction[sid], self.product_fit(i, sid), v.price*s.price_multiplier,
                        s.price_reference, burden[i]) if new[i] else .5)
                    if econ.brand_update:
                        signal = lifts[i][sid] + v.satisfaction[sid] - .5
                        v.brand[sid] += econ.brand_update * (signal - v.brand[sid])
            self.holdings[sid] = new
            market = dict(month=self.month, segment=sid, population=population+growth,
                          new_market_entrants=growth)
            if self.has_referrals:
                sources = "|".join([s.referral_source, *s.extra_referrals]) if s.referral_source else None
                market.update(referral_leads=reached, referral_source=sources)
            market_rows.append(market)
        rows=[]
        for i,c in self.companies.items():
            v=self.state[i]
            if i not in active: continue
            d=decisions[i]
            billable=fsum(h[i] for h in self.holdings.values())
            acquired=fsum(f["customers"] for f in flow_rows if f["to"]==i and f["from"]!=i)
            lost=fsum(f["customers"] for f in flow_rows if f["from"]==i and f["to"]!=i)
            opening_cash=v.cash
            revenue=self.mrr(i) if self.tiered else billable*d.price
            variable=billable*c.unit_cost
            costs=c.fixed_cost+variable+d.marketing+d.rd
            if econ:
                support = econ.support_rate * v.technical_debt
                costs += support
            v.cash=opening_cash+revenue-costs
            if v.cash < 0:
                v.active=False
                v.pipeline.clear()
                v.releases.clear()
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
                         "profit":revenue-costs,"mrr":revenue if v.active else 0,"price":d.price,"quality":v.quality,"active":v.active})
            if econ:
                rows[-1].update(technical_debt=v.technical_debt, support_cost=support,
                                maintenance=d.rd-roadmap[i], feature_rd=roadmap[i],
                                marketing_lift=fsum(lifts[i].values())/len(self.segments) if i in targets else self.scenario.marketing_elasticity * reach[i],
                                satisfaction=self.mean_satisfaction(i))
        for row in market_rows:
            h=self.holdings[row["segment"]]
            row.update(outside=h[OUTSIDE],subscribed=fsum(h[i] for i in self.companies))
        return rows,market_rows,flow_rows
