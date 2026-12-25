"""Isolate the effects of price and spending against the same opponents."""
from statistics import mean

from examples.arena import arena
from strategysim.engine import Scenario
from strategysim.learned import trained
from strategysim.quarterly import scripted
from strategysim.tournament import match


def experiment(price, spending):
    def candidate(view):
        plan = trained(view)
        if not price:
            plan["price"] = view["opening_price"]
        if not spending:
            plan.update(rd=view["baseline"]["rd"], marketing=view["baseline"]["marketing"])
        return plan

    scenario = Scenario.from_dict(arena())
    lineup = {"seat1": ("candidate", candidate), "seat2": ("adaptive", scripted),
              "seat3": ("steady", lambda v: scripted(v, False))}
    rows = [match(scenario, lineup, seed, 12)[0][0] for seed in (42, 43, 44)]
    return {key: mean(r[key] for r in rows) for key in ("profit", "mrr_growth", "share", "points")}


if __name__ == "__main__":
    for price in (False, True):
        for spending in (False, True):
            print("Learned price", price, "learned spend", spending, experiment(price, spending))
