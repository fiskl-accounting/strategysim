"""Illustrative regional expansion model. USD, monthly expected customer counts."""
from math import exp, isclose
from random import Random
import re

from . import valuation
from .engine import finite

FUNCTIONS = ("marketing", "sales", "engineering", "onboarding")
REGIONS = {
    "UK": dict(price=1, cac=1, demand=120, blackout=[1, 12]),
    "US": dict(price=1.25, cac=1.35, demand=180, blackout=[3, 4]),
}
SEGMENTS = {
    "Freelancers": dict(price=.65, cac=115, churn=1.35, managed=False, product=.35),
    "SMEs": dict(price=1.65, cac=300, churn=.75, managed=False, product=1.3),
    "Practices": dict(price=1, cac=95, churn=1, managed=True, product=.8),
}
BALANCED = dict(marketing=.35, sales=.35, engineering=.2, onboarding=.1)
DEFAULT = dict(title="Where should we invest our monthly budget?", start=40001, markets=100,
               regions=REGIONS, segments=SEGMENTS, response=1, baseline="Balanced",
               strategies={name: dict(allocation=allocation, regions=dict(UK=.5, US=.5),
                                       segments=dict(Freelancers=.25, SMEs=.35, Practices=.4))
                           for name, allocation in [
                               ("Balanced", BALANCED),
                               ("Product", dict(marketing=.25, sales=.25, engineering=.4, onboarding=.1)),
                               ("Partners", dict(marketing=.2, sales=.5, engineering=.1, onboarding=.2))]})


def exact(obj, keys):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError("Expected exactly " + ", ".join(keys))


def weights(obj, keys):
    exact(obj, keys)
    if not isclose(sum(finite(v, k, maximum=1) for k, v in obj.items()), 1, rel_tol=1e-10):
        raise ValueError("Each allocation must sum to one")


def validate(e):
    exact(e, DEFAULT)
    if not isinstance(e["title"], str) or not 1 <= len(e["title"].strip()) <= 150:
        raise ValueError("Supply a short question")
    for k, low, high in (("markets", 2, 5000), ("start", 1, 10**9)):
        if type(e[k]) is not int or not low <= e[k] <= high:
            raise ValueError(f"Invalid {k}")
    finite(e["response"], "response", maximum=2)
    for key in ("regions", "segments", "strategies"):
        block = e[key]
        if not isinstance(block, dict) or not 1 <= len(block) <= 12:
            raise ValueError("Expected 1–12 entries per group")
        if any(not re.fullmatch("[A-Za-z0-9][A-Za-z0-9 ._-]{0,59}", name) for name in block):
            raise ValueError("Use short alphanumeric names")
    if len(e["strategies"]) < 2 or e["baseline"] not in tuple(e["strategies"]):
        raise ValueError("Choose a baseline and at least one alternative")
    for r in e["regions"].values():
        exact(r, REGIONS["UK"])
        for k in ("price", "cac", "demand"):
            finite(r[k], k, .001, 10**6)
        months = r["blackout"]
        if not isinstance(months, list) or any(type(m) is not int or not 1 <= m <= 12 for m in months):
            raise ValueError("Expected calendar months")
        if len(set(months)) != len(months):
            raise ValueError("Repeated blackout month")
    for s in e["segments"].values():
        exact(s, SEGMENTS["SMEs"])
        for k in ("price", "cac", "churn", "product"):
            finite(s[k], k, .001 if k in ("price", "cac") else 0, 10**6)
        if type(s["managed"]) is not bool:
            raise ValueError("managed must be boolean")
    for plan in e["strategies"].values():
        exact(plan, ("regions", "segments", "allocation"))
        weights(plan["allocation"], FUNCTIONS)
        weights(plan["regions"], e["regions"])
        weights(plan["segments"], e["segments"])


def exit_rate(churn, segment_multiplier, boost, pressure):
    """Portfolio-only product retention assumption."""
    return min(1, churn*segment_multiplier*(1-.35*boost)*(1+.3*pressure))


def simulate(p, e, plan, seed):
    cells = [(r, s) for r in sorted(e["regions"]) for s in sorted(e["segments"])]
    states = {key: dict(active=0., waiting=0., acquired=0., activated=0., mrr=0.,
                        pressure=0., revenue=0., acquisition=0., responses=0.) for key in cells}
    rng = Random(seed)
    funds = cash = p["budget"]
    product = future = 0.
    spend = dict.fromkeys(FUNCTIONS, 0.)
    closing = None
    for month in range(1, 37 + valuation.MONTHS):
        if month % 3 == 1:
            demand = {r: rng.uniform(.7, 1.3) for r in sorted(e["regions"])}
            friction = {k: rng.uniform(.75, 1.35) for k in cells}
        budget = min(funds, p["monthly_sales_limit"]) if month <= 36 else 0.
        allocation = {k: plan["allocation"][k]*budget for k in FUNCTIONS}
        for k in FUNCTIONS:
            spend[k] += allocation[k]
        boost = 1 - exp(-product/50000)
        # Both channels can reach each segment, with different efficiencies.
        ready = {}
        for key, x in states.items():
            r, s = key
            reg, seg = e["regions"][r], e["segments"][s]
            managed = seg["managed"]
            churn = p["partner_churn"] if managed else p["direct_churn"]
            loss = exit_rate(churn, seg["churn"], boost, x["pressure"])
            x["active"] *= (1-loss)*((1-p["firm_exit"]) if managed else 1)
            target = plan["regions"][r]*plan["segments"][s]
            amount = (allocation["marketing"]+allocation["sales"])*target
            effective = target*(allocation["marketing"]*(.5 if managed else 1.5)
                                + allocation["sales"]*(1.5 if managed else .5))
            x["acquisition"] += amount
            # Prior wins provoke local price discounts, promotion and product catch-up.
            rivalry = x["pressure"]
            x["responses"] += rivalry
            cac = seg["cac"]*reg["cac"]*friction[key]*(1+.6*rivalry)
            fit = (1+min(2, seg["product"]*boost))/(1+.25*rivalry)
            pool = reg["demand"]*demand[r]
            wins = pool*(1-exp(-effective*fit/(cac*pool)))
            x["acquired"] += wins
            x["waiting"] += wins
            ready[key] = x["waiting"]
            if managed and (month-1)%12+1 in reg["blackout"]:
                ready[key] = 0.
            x["pressure"] = .7*rivalry + .3*e["response"]*min(1, wins/(.25*pool))
        # Pro-rate shared practice and assisted slots, then shared platform capacity.
        managed_keys = [k for k in cells if e["segments"][k[1]]["managed"]]
        total = sum(ready[k] for k in managed_keys)
        for k in managed_keys:
            ready[k] *= min(1, p["firm_slots"]/total) if total else 0
        queue = sum(states[k]["waiting"]-ready[k] for k in managed_keys)
        extra = p["assisted_slots"]*p["delegation"]*allocation["onboarding"]/p["monthly_fee"]
        for k in managed_keys:
            ready[k] += (states[k]["waiting"]-ready[k])*min(1, extra/queue) if queue else 0
        total = sum(ready.values())
        ratio = min(1, p["onboarding_slots"]/total) if total else 0
        margin = 0.
        for (r, s), x in states.items():
            new = ready[r, s]*ratio
            x["waiting"] -= new
            x["activated"] += new
            x["active"] += new
            managed = e["segments"][s]["managed"]
            price = p["monthly_price"]*e["regions"][r]["price"]*e["segments"][s]["price"]
            x["mrr"] = x["active"]*price*(1-p["discount"] if managed else 1)
            x["revenue"] += x["mrr"]
            if managed:
                margin += x["mrr"]*(1-p["commission"])-new*p["migration_cost"]
                margin -= x["active"]*(p["partner_service"]+p["firm_support"]/p["clients_per_firm"])
            else:
                margin += x["mrr"]-x["active"]*p["direct_service"]
        product = product*.96 + allocation["engineering"]
        if month > 36:
            future += margin/(1+valuation.RATE)**(month-36)
            continue
        cash += margin-budget
        funds = max(0, min(cash, funds-budget+min(0, margin)+max(0, margin)*p["reinvest"]))
        if month == 36 or cash < 0:
            closing = {k: dict(x) for k, x in states.items()}
            if cash < 0:
                break
    return dict(contribution=cash-p["budget"], terminal_value=future,
                value_score=cash-p["budget"]+future, solvent=cash >= 0,
                mrr=sum(x["mrr"] for x in closing.values()),
                waiting=sum(x["waiting"] for x in closing.values()), **spend), closing
