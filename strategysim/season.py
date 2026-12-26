"""Illustrative January-start market. All entrants share each seeded demand path."""
from dataclasses import dataclass, asdict, replace
from random import Random


@dataclass(frozen=True)
class Market:
    seed: int
    blackout: tuple = (12, 1)
    firm_slots: int = 120
    assisted_slots: int = 60
    monthly_fee: int = 6000
    upgrade_monthly: int = 1000
    delegation: float = 1.0

    def quarter(self, month, deal, limits):
        rng = Random(self.seed*1000+(month-1)//3)
        uptake = rng.choice((.1, .3, .5, .8))
        failure = rng.choice((0, .1, .2))
        shock = rng.random() < .15
        price = rng.choice((1500, 2000, 3000))*(1.5 if shock else 1)
        return (replace(deal, uptake=uptake*(1-failure), firm_cac=price,
                        direct_cac=rng.choice((150, 200, 250))*(1.5 if shock else 1)),
                replace(limits, partner_delay=rng.choice((2, 3, 5))),
                dict(gross_uptake=uptake, migration_failure=failure, cost_shock=shock))

    def public(self, month):
        return {k:v for k,v in asdict(self).items() if k != "seed"} | dict(calendar_month=(month-1)%12+1)

    def capacity(self, month, team):
        normal = 0 if (month-1)%12+1 in self.blackout else self.firm_slots
        return normal + (self.assisted_slots*self.delegation if team else 0)

    def staffed(self, month, policy):
        return policy == "dedicated" or (policy == "seasonal" and (month-1)%12+1 in self.blackout)


def replay(deal, limits, market, plans, staffing):
    from . import growth, valuation
    tail = []
    def decide(view):
        i = (view["month"]-1)//3
        p = plans[i]
        return p | {"team": "none", "invest": p["invest"] and view["board"]["can_invest"]}

    rows, _ = growth.simulate(deal, limits, decide, mode="value", market=market, staffing=staffing, tail=tail)
    return dict(upgrade_skipped=any(p["invest"] for p in plans) and not any(r["investment"] for r in rows),
                **growth.summarise(rows, limits), **valuation.score(deal, limits, rows, tail),
                staff_cost=sum(r["team"] for r in rows)*market.monthly_fee)


def controls(deal, limits, market, *, include=None):
    from . import growth, valuation
    results = []
    for channel, share in list(growth.STRATEGIES.items())+[("adaptive", None)]:
        for q in (None, 1):
            for staffing in ("none", "seasonal", "booked", "dedicated"):
                name = channel+("_upgrade" if q else "")+"_"+staffing
                if include is not None and name not in include:
                    continue
                tail = []
                def choose(v):
                    if share is not None:
                        return growth.fixed(share)(v)
                    end = v["last_quarter"][-1] if v["last_quarter"] else {}
                    terms = v["terms"]
                    cost = terms["firm_cac"]/(terms["clients_per_firm"]*terms["uptake"])
                    backlog = end.get("waiting_managed", 0)
                    direct = cost+terms["migration_cost"] >= terms["direct_cac"] or backlog > 360
                    return growth.fixed(1 if direct else 0)(v)

                rows, _ = growth.simulate(deal, limits, choose, market=market, staffing=staffing,
                                          buy_quarter=q, tail=tail)
                results.append(dict(strategy=name, **growth.summarise(rows, limits),
                                    **valuation.score(deal, limits, rows, tail)))
    return sorted(results, key=lambda r: -r["value_score"])
