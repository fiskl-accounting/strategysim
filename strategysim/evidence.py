"""Estimate customer parameters from dated aggregate observations only."""
from collections import defaultdict
import csv
from datetime import date
from math import isfinite
import re

# Channel, design section, target, units, denominator definition
FIELDS = {
    "activation": ("both", "funnel", "{channel}_activation", "rate", "eligible trials"),
    "payment": ("both", "funnel", "{channel}_payment", "rate", "activated trials"),
    "churn": ("both", "deal", "{channel}_churn", "rate", "opening payers after early and firm losses"),
    "acquisition": ("direct", "deal", "direct_cac", "USD", "eligible direct prospects"),
    "firm_acquisition": ("partner", "deal", "firm_cac", "USD", "new signed firms"),
    "uptake": ("partner", "deal", "uptake", "rate", "eligible practice ledgers"),
    "friction": ("partner", "funnel", "friction", "rate", "attempted ledger migrations"),
    "migration_cost": ("partner", "deal", "migration_cost", "USD", "attempted ledger migrations"),
    "firm_exit": ("partner", "deal", "firm_exit", "rate", "opening firms"),
    "service": ("both", "deal", "{channel}_service", "USD", "paying ledger months"),
    "firm_support": ("partner", "deal", "firm_support", "USD", "active firm months"),
    "price": ("direct", "deal", "monthly_price", "USD", "paying direct ledger months"),
    "discount": ("partner", "deal", "discount", "fraction", "comparable list revenue USD"),
    "commission": ("partner", "deal", "commission", "fraction", "discounted partner revenue USD"),
}
HEADER = ["month", "available_on", "segment", "channel", "metric", "numerator", "exposure", "source"]


def settings(profile):
    cutoff = date.fromisoformat(profile["training_end"])
    end = date.fromisoformat(profile["as_of"])
    if cutoff >= end:
        raise ValueError("Holdout must follow training")
    for unit in ("rate", "fraction", "USD"):
        tolerance = profile["tolerances"][unit]
        if type(tolerance) not in (int, float) or not isfinite(tolerance) or tolerance < 0:
            raise ValueError("Invalid tolerances")
    for key, limit in profile.get("metric_tolerances", {}).items():
        if key not in FIELDS or type(limit) not in (float, int) or not isfinite(limit) or limit < 0:
            raise ValueError("Unknown metric or invalid tolerance")
    if type(profile["min_months"]) is not int or profile["min_months"] < 1:
        raise ValueError("Invalid minimum months")
    minimum = profile.get("min_exposure", 20)
    if type(minimum) is not int or minimum < 1:
        raise ValueError("Invalid minimum exposure")
    return cutoff, end


def read_observations(path, profile):
    cutoff, end = settings(profile)
    seen = set()
    groups = defaultdict(lambda: {"train": [], "holdout": [], "late": []})
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != HEADER:
            raise ValueError("Use the aggregate CSV header exactly")
        for i, r in enumerate(reader, 2):
            if r.get("metric") in {"seat_expansion", "usage_revenue", "seat_contraction"}:
                raise ValueError(f"Unsupported billing metric on row {i}. Only flat subscriptions are modelled.")
            try:
                if None in r or any(not x for x in r.values()):
                    raise ValueError
                month = date.fromisoformat(r["month"]+"-01")
                available = date.fromisoformat(r["available_on"])
                if not month <= available <= end or month.strftime("%Y-%m") != r["month"]:
                    raise ValueError
                key = r["segment"], r["channel"], r["metric"]
                channel, _, _, unit, _ = FIELDS[r["metric"]]
                if r["channel"] not in ("direct", "partner") or channel not in ("both", r["channel"]):
                    raise ValueError
                if not all(re.fullmatch("[a-z][a-z0-9_-]{0,47}", r[k]) for k in ("source","segment")):
                    raise ValueError
                n, x = float(r["numerator"]), float(r["exposure"])
                if not (isfinite(n) and isfinite(x) and n >= 0 and x > 0 and isfinite(n/x)):
                    raise ValueError
                if unit != "USD" and n > x or unit == "rate" and not n.is_integer():
                    raise ValueError
                if unit != "fraction" and not x.is_integer() or (month, key) in seen:
                    raise ValueError
                seen.add((month, key))
            except (TypeError, ValueError, KeyError, OverflowError):
                raise ValueError(f"Invalid or duplicate aggregate on row {i}") from None
            phase = "train" if available <= cutoff else ("late" if month <= cutoff else "holdout")
            groups[key][phase].append((n, x, r["month"], r["source"], r["available_on"]))
    return groups


def assess(profile, path):
    groups = read_observations(path, profile)
    results = []
    for (segment, channel, metric), parts in sorted(groups.items()):
        _, section, name, unit, denominator = FIELDS[metric]
        train, test = parts["train"], parts["holdout"]
        tol = profile.get("metric_tolerances", {}).get(metric, profile["tolerances"][unit])
        total = sum(x for _, x, *_ in train)
        value = sum(n for n, *_ in train)/total if train else None
        error = None
        if train and test:
            error = sum(abs(n-x*value) for n, x, *_ in test)/sum(x for _, x, *_ in test)
        status = "insufficient"
        held = sum(x for _, x, *_ in test)
        if (min(len(train), len(test)) >= profile["min_months"]
                and min(total, held) >= profile.get("min_exposure", 20)):
            status = "pass" if error <= tol else "review"
        results.append(dict(segment=segment, channel=channel, metric=metric, unit=unit,
                            target=section+"."+name.format(channel=channel), denominator=denominator,
                            estimate=value, train_exposure=total, holdout_exposure=held, holdout_error=error, tolerance=tol,
                            status=status, train_months=len(train), holdout_months=len(test),
                            late_months=len(parts["late"]),
                            train_sources=sorted({r[3] for r in train}),
                            holdout_sources=sorted({r[3] for r in test}),
                            latest_training_evidence=max((r[4] for r in train), default=None),
                            forecasts=[dict(month=m, exposure=x, forecast=value, observed=n/x,
                                            available_on=a) for n,x,m,_,a in test]))
    return results


def apply_results(design, results, segment):
    from copy import deepcopy
    from .customers import validate
    updated = deepcopy(design)
    applied = []
    for row in results:
        if row["segment"] != segment or row["status"] != "pass":
            continue
        section, key = row["target"].split(".")
        updated[section][key] = row["estimate"]
        updated["ranges"].pop(key, None)
        applied.append(row["target"])
    validate(updated, fixed_reach=False)
    return updated, applied
