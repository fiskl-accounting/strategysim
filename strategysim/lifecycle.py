"""Monthly cohort transitions for paying accounts. No acquisition enters opening NRR."""
from collections import defaultdict
from math import isclose
from random import Random

from .engine import finite
from .pricing import quote

RATES = {"churn", "early_loss", "upgrade", "downgrade", "take_up"}
PLANS = ("hold", "acquire", "expand")


def validate(profile, design):
    counts = {"markets", "months", "campaign_months", "opening_accounts", "new_payers"}
    costs = {"paid_cac", "service_per_account", "materiality"}
    if set(design) != counts | costs | RATES | {"levels", "seed", "ranges"}:
        raise ValueError("Missing or unexpected lifecycle settings")
    for key in counts:
        if type(design[key]) is not int or design[key] < 1:
            raise ValueError(f"Expected positive integer for {key}")
    if type(design["seed"]) is not int or design["markets"] < 2:
        raise ValueError("Use an integer seed and at least two markets")
    if design["months"] < max(12, design["campaign_months"]):
        raise ValueError("Include the full campaign and at least 12 months")
    for key in costs:
        finite(design[key], key)
    for key in RATES:
        finite(design[key], key, maximum=1)
    bounds = design["ranges"]
    if not isinstance(bounds, dict) or set(bounds)-RATES:
        raise ValueError("Unknown lifecycle range")
    for key, (lo, hi) in bounds.items():
        finite(lo, key, maximum=1)
        finite(hi, key, minimum=lo, maximum=1)
    if sum(max(design[k], bounds.get(k, [0,0])[1]) for k in ("upgrade","downgrade")) > 1:
        raise ValueError("Upgrade and downgrade probabilities must sum to at most one")
    if profile.get("channels") != ["direct"] or not isinstance(profile.get("pricing"), dict):
        raise ValueError("Use a direct-only rate-card preset with monthly account quantities")
    rule = profile["pricing"]["direct"]
    quote(rule)
    levels = design["levels"]
    if not isinstance(levels, list) or len(levels) < 2:
        raise ValueError("Supply at least two quantity levels")
    for i, n in enumerate(levels):
        finite(n, "level")
        if i and n <= levels[i-1]:
            raise ValueError("Levels must strictly increase")
    if any(n not in levels for n, _ in rule["mix"]):
        raise ValueError("Levels must include each starting quantity")
    prices = [quote(rule | {"mix": [[n, 1]]})["list_price"] for n in levels]
    if not any(prices[levels.index(n)] > 0 for n, _ in rule["mix"]):
        raise ValueError("Opening revenue must be positive")
    return prices


def draw(design, index):
    return {k: Random(f"{design['seed']+index}/{k}").uniform(*v)
            for k, v in sorted(design["ranges"].items())}


def ratio(n, d):
    return n/d if d else None


def simulate(profile, design, plan, prices=None, *, schedule=None):
    if plan not in PLANS:
        raise ValueError("Unknown lifecycle plan")
    if schedule is not None and (plan != "hold" or len(schedule) != design["months"]):
        raise ValueError("A strategy schedule must cover the full hold baseline")
    if prices is None:
        prices = validate(profile, design)
    rule = profile["pricing"]["direct"]
    levels = design["levels"]
    months = design["campaign_months"]
    mix = [(levels.index(n), share) for n, share in rule["mix"]]
    # Group by original membership, quantity, lowest retained price and offer eligibility.
    accounts = defaultdict(float)
    for i, share in mix:
        accounts[True, i, prices[i], True] += design["opening_accounts"]*share
    initial = sum(prices[i]*count for (_,i,_,_), count in accounts.items())
    opening = initial
    previous_prices = prices
    balance = 0.
    rows = []
    for m in range(1, design["months"]+1):
        action = schedule[m-1] if schedule is not None else {}
        fee = action.get("unit_fee", 0.)
        current = [price+fee*q for price,q in zip(prices,levels)] if fee else prices
        churn = design["churn"]*(1-action.get("churn_reduction",0.))
        upgrade = design["upgrade"]+action.get("extra_upgrade",0.)
        downgrade = design["downgrade"]+action.get("extra_downgrade",0.)
        after = defaultdict(float)
        churned = lost = expansion = contraction = unit_add = unit_drop = 0.
        lost_units = offered = accepted = campaign_units = 0.
        for (original,i,floor,eligible), count in accounts.items():
            # A distinct negative marker identifies last month's new payers.
            early = design["early_loss"] if floor == -1 else 0.
            survivors = count*(1-early)*(1-churn)
            lost += (count-survivors)*previous_prices[i]
            lost_units += (count-survivors)*levels[i]
            churned += count-survivors
            # Randomly partition the original book into equal monthly waves.
            wave = eligible and plan == "expand" and m <= months
            contacted = survivors/(months-m+1) if wave else 0.
            up = upgrade if i+1 < len(levels) else 0.
            down = downgrade if i else 0.
            # Only otherwise stationary accounts with headroom can be induced to move.
            qualified = contacted*(1-up-down) if i+1 < len(levels) else 0.
            extra = qualified*design["take_up"]
            offered += qualified
            accepted += extra
            if extra:
                campaign_units += extra*(levels[i+1]-levels[i])
            for j, prob in ((i,1-up-down),(i+1,up),(i-1,down)):
                if prob <= 0 and not (j == i+1 and extra):
                    continue
                induced = extra if j == i+1 else (-extra if j == i else 0.)
                moved = survivors*prob+induced
                if moved <= 0:
                    continue
                low = min(floor, current[j]) if original else 0
                pending = (survivors-contacted)*prob if eligible and plan == "expand" else 0.
                if pending:
                    after[original,j,low,True] += pending
                if moved > pending:
                    after[original,j,low,False] += moved-pending
                change = current[j]-previous_prices[i]
                expansion += moved*max(0,change)
                contraction += moved*max(0,-change)
                unit_add += moved*max(0,levels[j]-levels[i])
                unit_drop += moved*max(0,levels[i]-levels[j])

        new = spend = new_mrr = new_units = 0.
        if m <= months and plan != "hold":
            total = design["new_payers"]
            batch = m*total//months-(m-1)*total//months
            spend = batch*design["paid_cac"]
            if plan == "acquire":
                new = batch
        if schedule is not None:
            new = action["new_accounts"]+action.get("baseline_accounts",0.)
            spend = action["spend"]
        if new:
            for i, share in mix:
                after[False,i,-1,False] += new*share
                new_mrr += new*share*current[i]
                new_units += new*share*levels[i]
        accounts = after
        units = retained = gross = closing = 0.
        for (original,i,floor,_), count in accounts.items():
            units += count*levels[i]
            closing += count*current[i]
            if original:
                retained += count*current[i]
                gross += count*floor
        if not isclose(opening+new_mrr+expansion-contraction-lost, closing, abs_tol=1e-6):
            raise ArithmeticError("Revenue bridge failed")
        paying = sum(accounts.values())
        service = paying*design["service_per_account"]
        delivery = units*rule["unit_cost"]
        extra_cost = units*action.get("unit_expense",0.)
        baseline_cac = action.get("baseline_accounts",0.)*design["paid_cac"]
        net = closing-service-delivery-spend-extra_cost-baseline_cac
        balance += net
        rows.append(dict(plan=plan, month=m, opening_mrr=opening, expansion_mrr=expansion,
                         contraction_mrr=contraction, churn_mrr=lost, new_mrr=new_mrr,
                         closing_mrr=closing, monthly_nrr=ratio(closing-new_mrr,opening),
                         monthly_grr=ratio(opening-contraction-lost,opening),
                         original_mrr=retained, original_nrr=retained/initial, original_grr=gross/initial,
                         new_accounts=new, churned_accounts=churned, accounts=paying,
                         new_units=new_units, churned_units=lost_units, added_units=unit_add,
                         dropped_units=unit_drop, units=units, eligible_offers=offered,
                         acceptances=accepted, campaign_units=campaign_units, revenue=closing,
                         delivery=delivery, service=service, spend=spend, net=net, contribution=balance))
        if schedule is not None:
            rows[-1].update(baseline_cac=baseline_cac, addon_revenue=units*fee, addon_cost=extra_cost, churn_rate=churn,
                            active=action["active"], payroll=action["payroll"])
        opening = closing
        previous_prices = current
    return rows
