"""Estimate market rates from aggregate exposures, pooling repeated observations."""
import csv
from collections import defaultdict
from copy import deepcopy
from math import isfinite

from .engine import Engine, Scenario

RATES = {"search_rate", "review_rate", "involuntary_churn", "strict_fraction",
         "monthly_growth", "referrals", "price_multiplier"}


def calibrate(raw, path):
    data = deepcopy(raw)
    segments = {s["id"]: s for s in data["segments"]}
    totals = defaultdict(lambda: [0., 0.])
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != ["segment", "metric", "source", "numerator", "exposure"]:
            raise ValueError("Expected segment,metric,source,numerator,exposure")
        for line, row in enumerate(rows, 2):
            sid, metric, source = row["segment"], row["metric"], row["source"]
            if sid not in segments or metric not in RATES or bool(source) != (metric == "referrals"):
                raise ValueError(f"Invalid calibration key at line {line}")
            n, d = float(row["numerator"]), float(row["exposure"])
            if not (isfinite(n) and isfinite(d) and n >= 0 and d > 0):
                raise ValueError(f"Invalid counts at line {line}")
            if metric not in ("referrals", "price_multiplier") and n > d:
                raise ValueError(f"Rate above one at line {line}")
            pair = totals[sid, metric, source]
            pair[0] += n
            pair[1] += d
    if not totals:
        raise ValueError("Missing calibration rows")
    for (sid, metric, source), (n, d) in totals.items():
        s = segments[sid]
        if metric != "referrals":
            s[metric] = n / d
        elif source == s.get("referral_source"):
            s["referrals_per_account"] = n / d
        elif source in s.get("extra_referrals", {}):
            s["extra_referrals"][source] = n / d
        else:
            raise ValueError(f"Unknown referral route {source} to {sid}")
    Engine(Scenario.from_dict(data))
    return data
