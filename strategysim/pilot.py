"""A precommitted sales pilot with noisy, matched monthly signups."""
from math import exp, lgamma, log
from random import Random

from . import lifecycle, strategy
from .engine import finite


def validate(profile, design, spec, rule):
    prices = strategy.validate(profile, design, spec)
    if type(rule.get("independent_failure", False)) is not bool:
        raise ValueError("Use a boolean for independent_failure")
    if set(rule)-{"independent_failure"} != {"project", "pilot_months", "minimum_monthly_payers", "research_cost", "exit_cost"}:
        raise ValueError("Invalid pilot fields")
    p = spec["projects"][rule["project"]]
    if p["staff"] != 2 or p["requires"] or set(p["effects"]) != {"paid_accounts_per_rep"}:
        raise ValueError("Use an independent two-person sales project")
    if strategy.annual(p) > spec["annual_budget"]:
        raise ValueError("Sales exceeds budget")
    if strategy.bounds(p["effects"]["paid_accounts_per_rep"])[1] > 500:
        raise ValueError("Use at most 500 monthly signups per salesperson")
    t = rule["pilot_months"]
    if type(t) is not int or t < p["launch"] or t+p["launch"] > spec["funded_months"]:
        raise ValueError("Both hires need time to sell before funding ends")
    for k in ("minimum_monthly_payers", "research_cost", "exit_cost"):
        finite(rule[k], k)
    saved = strategy.annual(p)*min(t, 12)/24
    if rule["research_cost"]+rule["exit_cost"] > saved:
        raise ValueError("Pilot costs exceed savings from delaying the second hire")
    return prices


def ramp(p, age):
    return max(0, min(1, (age-p["launch"]+1)/p["ramp"]))


def poisson(rng, rate):
    if rate == 0:
        return 0
    limit, product, n = exp(-rate), rng.random(), 0
    while product > limit:
        product *= rng.random()
        n += 1
    return n


def decide(counts, exposure, threshold):
    """Only the observed prefix, known ramp and frozen hurdle enter the decision."""
    if exposure <= 0:
        raise ValueError("No sales exposure")
    return sum(counts)/exposure >= threshold


def rate_interval(count, exposure):
    """Central 95% exact Poisson interval by inversion of the count CDF."""
    def invert(k, target):
        lo, hi = 0., 2*k+50.
        for _ in range(48):
            x = (lo+hi)/2
            term = total = exp(k*log(x)-x-lgamma(k+1))
            for j in range(k, 0, -1):
                term *= j/x
                total += term
                if total > target:
                    break
            if total > target:
                lo = x
            else:
                hi = x
        return hi/exposure
    return (invert(count-1, .975) if count else 0., invert(count, .025))


def simulate(profile, design, spec, rule, prices, index):
    seed = design["seed"]+index
    params = lifecycle.draw(design, index)
    key = rule["project"]
    p = spec["projects"][key]
    sample = strategy.draw(spec, seed)[key]
    rate = sample["paid_accounts_per_rep"] if sample["success"] else 0.
    t = rule["pilot_months"]
    funded = spec["funded_months"]
    cost = strategy.annual(p)/24
    exposure = sum(ramp(p, age) for age in range(1, t+1))

    def stream(rep, start, end, productivity):
        # Match rep shocks by tenure, including a fresh ramp for a delayed hire.
        return [poisson(Random(f"pilot/{seed}/{rep}/{age}"), productivity*ramp(p, age))
                for age in range(start, end+1)]

    first = stream(1, 1, t, rate)
    scale = decide(first, exposure, rule["minimum_monthly_payers"])
    observed = sum(first)
    first += stream(1, t+1, funded, rate)
    second_rate = rate
    if rule.get("independent_failure"):
        success = Random(f"pilot/{seed}/second_success").random() < p["success"]
        second_rate = sample["paid_accounts_per_rep"] if success else 0.
    second = stream(2, 1, funded, second_rate)
    paths = {}
    for plan in ("hold", "immediate", "delayed", "stop"):
        actions = strategy.schedule(spec, [], {}, design["months"])
        for m, a in enumerate(actions[:funded], 1):
            if plan == "hold" or (plan == "stop" and m > t):
                continue
            age = m if plan == "immediate" else m-t
            reps = 1 + int(age > 0)
            a.update(new_accounts=first[m-1]+(second[age-1] if age > 0 else 0),
                     spend=cost*reps, payroll=p["annual_pay_each"]*reps/12, active=str(reps))
        if plan == "stop":
            actions[t]["spend"] += rule["exit_cost"]
        paths[plan] = lifecycle.simulate(profile, design | params, "hold", prices, schedule=actions)
    # The realised path follows one of the two blind controls plus the study fee.
    fee = rule["research_cost"]
    paths["pilot"] = [row.copy() for row in paths["delayed" if scale else "stop"]]
    paths["pilot"][0]["spend"] += fee
    paths["pilot"][0]["net"] -= fee
    for name, rows in paths.items():
        for row in rows:
            row["plan"] = name
            if name == "pilot":
                row["contribution"] -= fee
    data = dict(seed=seed, observed=observed, exposure=exposure, estimate=observed/exposure,
                scale=scale, simulated_rate=rate, **params)
    return data, paths
