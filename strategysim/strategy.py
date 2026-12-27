"""Configurable monthly project schedules on the direct account lifecycle."""
from random import Random
import re

from .engine import finite
from . import lifecycle

ADDON = {"adoption", "fee_per_unit", "cost_per_unit"}
EFFECTS = ADDON | {"churn_reduction", "extra_upgrade", "extra_downgrade", "paid_accounts_per_rep"}


def bounds(value):
    if isinstance(value,list):
        lo, hi = value
    else:
        lo = hi = value
    finite(lo, "low")
    finite(hi, "high", minimum=lo)
    return lo, hi


def annual(project):
    return project["staff"]*project["annual_pay_each"]+project["other_annual_cost"]


def validate(profile, design, spec):
    prices = lifecycle.validate(profile, design)
    if set(spec)-{"baseline_monthly_payers"} != {"annual_budget","funded_months","projects","plans"}:
        raise ValueError("Unknown or missing strategy settings")
    finite(spec.get("baseline_monthly_payers",0), "baseline_monthly_payers")
    finite(spec["annual_budget"], "annual_budget", minimum=.01)
    if type(spec["funded_months"]) is not int or not 1 <= spec["funded_months"] <= design["months"]:
        raise ValueError("Funding must fit within the follow-up horizon")
    projects, plans = spec["projects"], spec["plans"]
    for items in (projects, plans):
        if not isinstance(items,dict) or not items or any(
                k == "hold" or not re.fullmatch("[a-z][a-z0-9_]{0,39}",k) for k in items):
            raise ValueError("Use nonempty project and plan maps with unique IDs. Hold is reserved.")
    for name, p in projects.items():
        if set(p) != {"label","staff","annual_pay_each","other_annual_cost","launch","ramp",
                      "success","requires","effects"}:
            raise ValueError(f"Invalid project fields for {name}")
        if not isinstance(p["label"],str) or not p["label"].strip() or not p["label"].isprintable() or any(
                c in p["label"] for c in "|<>"):
            raise ValueError("Use a short text label")
        for k in ("staff","launch","ramp"):
            if type(p[k]) is not int or p[k] < (0 if k=="staff" else 1):
                raise ValueError(f"Invalid {k}")
        if p["launch"] > spec["funded_months"]:
            raise ValueError(f"{name} cannot launch within funding")
        for k in ("annual_pay_each","other_annual_cost"):
            finite(p[k],k)
        finite(p["success"],"success",maximum=1)
        req = p["requires"]
        if not isinstance(req,list) or len(req)!=len(set(req)) or any(
                dep not in projects or projects[dep]["launch"]>=p["launch"] for dep in req):
            raise ValueError(f"Prerequisites must launch earlier than {name}")
        effects = p["effects"]
        if not isinstance(effects,dict) or not effects or set(effects)-EFFECTS:
            raise ValueError("Invalid project effects")
        if ADDON.intersection(effects) and not ADDON.issubset(effects):
            raise ValueError("Specify adoption, fee and delivery cost together")
        if "paid_accounts_per_rep" in effects and not p["staff"]:
            raise ValueError("Sales output needs staff")
        for k,v in effects.items():
            _, hi = bounds(v)
            if k in ("adoption","churn_reduction","extra_upgrade","extra_downgrade") and hi>1:
                raise ValueError(f"Invalid rate {k}")
    for name, ids in plans.items():
        if not isinstance(ids,list) or not ids or len(ids)!=len(set(ids)) or set(ids)-projects.keys():
            raise ValueError(f"Invalid project list in {name}")
        if any(set(projects[k]["requires"])-set(ids) for k in ids):
            raise ValueError(f"Missing dependency in {name}")
        if sum(annual(projects[k]) for k in ids)>spec["annual_budget"]+1e-7:
            raise ValueError(f"Annual budget exceeded in {name}")
        maximum = sum(max(design[k],design["ranges"].get(k,[0,0])[1]) for k in ("upgrade","downgrade"))
        maximum += sum(bounds(projects[i]["effects"].get(k,0))[1]
                       for i in ids for k in ("extra_upgrade","extra_downgrade"))
        if maximum > 1:
            raise ValueError("Combined seat movement probabilities exceed one")
    return prices


def draw(spec, seed):
    """Stable independent project draws shared by all portfolios using them."""
    result = {}
    for key, p in spec["projects"].items():
        prefix = f"initiative/{seed}/{key}/"
        result[key] = {k: Random(prefix+k).uniform(*bounds(v)) for k,v in p["effects"].items()}
        result[key]["success"] = Random(prefix+"success").random() < p["success"]
    return result


def schedule(spec, ids, sample, months):
    projects = spec["projects"]
    ordered = sorted(ids,key=lambda k: (projects[k]["launch"],k))
    live = set()
    rows = []
    for m in range(1,months+1):
        r = dict(new_accounts=0., spend=0., payroll=0., churn_reduction=0.,
                 extra_upgrade=0., extra_downgrade=0., unit_fee=0., unit_expense=0., active="")
        if m <= spec["funded_months"]:
            for k in ordered:
                p,e = projects[k],sample[k]
                r["spend"] += annual(p)/12
                r["payroll"] += p["staff"]*p["annual_pay_each"]/12
                if m < p["launch"] or not e["success"] or not set(p["requires"]) <= live:
                    continue
                live.add(k)
                ramp = min(1,(m-p["launch"]+1)/p["ramp"])
                r["new_accounts"] += ramp*p["staff"]*e.get("paid_accounts_per_rep",0)
                r["churn_reduction"] = 1-(1-r["churn_reduction"])*(1-ramp*e.get("churn_reduction",0))
                for effect in ("extra_upgrade","extra_downgrade"):
                    r[effect] += ramp*e.get(effect,0)
                share = ramp*e.get("adoption",0)
                r["unit_fee"] += share*e.get("fee_per_unit",0)
                r["unit_expense"] += share*e.get("cost_per_unit",0)
            r["active"] = ",".join(sorted(live))
        r["baseline_accounts"] = spec.get("baseline_monthly_payers",0)
        rows.append(r)
    return rows


def market(profile, design, spec, prices, index):
    seed = design["seed"]+index
    params = lifecycle.draw(design,index)
    sample = draw(spec,seed)
    paths = {}
    for name, ids in {"hold":[], **spec["plans"]}.items():
        actions = schedule(spec,ids,sample,design["months"])
        rows = lifecycle.simulate(profile,design | params,"hold",prices,schedule=actions)
        for r in rows:
            r.update(plan=name,seed=seed)
        paths[name] = rows
    inputs = dict(seed=seed, **params)
    inputs.update({f"{k}__{field}":value for k, values in sample.items() for field,value in values.items()})
    return inputs, paths
