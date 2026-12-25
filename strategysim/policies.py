"""Each policy sees a detached snapshot of its own business and market."""
from dataclasses import replace
from .engine import Decision
from .product import allocation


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


def focus(capability):
    """Direct the available development budget to one named capability."""
    def policy(view):
        return replace(view["budget"], rd_allocation={capability: 1.0})
    return policy


def resolve(name, keys):
    if isinstance(name, dict):
        shares = allocation(keys, name)
        return lambda view: replace(view["budget"], rd_allocation=dict(shares))
    if isinstance(name, str) and name.startswith("focus:"):
        key = name.removeprefix("focus:")
        if key not in keys:
            raise ValueError(f"Unknown capability {key!r}")
        return focus(key)
    return POLICIES[name]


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
