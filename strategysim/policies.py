"""Each policy sees a detached snapshot of its own business and market."""
from dataclasses import replace
from .engine import Decision


def baseline(view):
    return view["budget"]


def price_cut(view):
    return replace(view["budget"], price=view["opening_price"] * 0.8)


def rd_shift(view):
    budget = view["budget"]
    transfer = budget.marketing / 2
    return replace(budget, marketing=transfer, rd=budget.rd + transfer)


def preserve_cash(view):
    """Scale planned spend down as cash drops below three months of fixed costs."""
    budget = view["budget"]
    reserve = 3 * view["own_fixed_cost"]
    ratio = min(1, view["own"]["cash"] / reserve) if reserve else 1
    return replace(budget, marketing=budget.marketing * ratio, rd=budget.rd * ratio)


POLICIES = {
    "baseline": baseline,
    "price-cut": price_cut,
    "rd-shift": rd_shift,
    "preserve-cash": preserve_cash,
}


def decide(engine, assignments):
    """Collect all actions before the caller advances the market."""
    unknown = set(assignments) - set(engine.companies)
    if unknown:
        raise ValueError(f"Unknown companies: {sorted(unknown)}")
    decisions = {}
    for company, budget in engine.baseline_decisions().items():
        view = engine.observe(company)
        view["budget"] = budget
        view["opening_price"] = engine.companies[company].price
        decisions[company] = assignments.get(company, baseline)(view)
    return decisions
