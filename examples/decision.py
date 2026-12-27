"""Reconciled market outcomes and paired roadmap comparisons."""
from itertools import combinations
from statistics import mean, quantiles

from examples.integrity import paired_interval

WARNINGS = [
    "Payroll is an explicit expense. Adding staff does not automatically change payroll.",
    "The maintenance time reserve does not create debt when reduced. Financial upkeep is separate.",
    "Activation changes awareness. Referred buyers and competitor imitation exclude this effect.",
    "Named effects are non-negative. There is no sampled commercial failure or feature synergy.",
    "Base churn is exogenous. Portfolio retention follows a different model.",
    "Migration projects do not lower switching costs. Capability scores cap at one.",
    "Marketing per gross addition excludes sales labour and includes referrals and switches.",
    "Synthetic or estimated inputs require validation before investment decisions.",
]


def outcomes(markets, plans):
    counts = dict(outright=0, joint=0, all_failed=0)
    for market in markets:
        winners = [market[p] for p in plans if market[p]["survived"] and market[p]["rank"] == 1]
        key = "all_failed" if not winners else "joint" if len(winners) > 1 else "outright"
        counts[key] += 1
    return counts


def contrast(markets, a, b, minimum):
    gains = [m[a]["value"]-m[b]["value"] for m in markets]
    failure = any(not (m[a]["survived"] and m[b]["survived"]) for m in markets)
    stats = paired_interval(gains, minimum, failure)
    return dict(plan=a, comparator=b, n=len(markets), mean_gain=mean(gains),
                p10=quantiles(gains, n=10, method="inclusive")[0],
                ci_low=stats["ci_low"], ci_high=stats["ci_high"], verdict=stats["verdict"],
                survived_only_plan=sum(m[a]["survived"] and not m[b]["survived"] for m in markets),
                survived_only_comparator=sum(m[b]["survived"] and not m[a]["survived"] for m in markets),
                both_failed=sum(not m[a]["survived"] and not m[b]["survived"] for m in markets))


def describe(best):
    return (f"**{best['verdict']}** — {best['plan']} minus {best['comparator']} "
            f"averaged USD {best['mean_gain']:+,.0f} "
            f"(approximate 95% interval {best['ci_low']:+,.0f} to {best['ci_high']:+,.0f}). "
            "These two plans were selected by fewest failures then mean gain. "
            "The interval is exploratory and unadjusted for selection.")


def findings(design, markets, summary, lines, minimum):
    ordered = sorted(summary, key=lambda r: (r["failures"], -r["mean_gain"]))
    plans = [r["plan"] for r in ordered]
    counts = outcomes(markets, plans)
    contrasts = [contrast(markets, a, b, minimum)
                 for a, b in combinations(plans + [design["baseline"]], 2)]
    best = contrasts[0] if len(plans) > 1 and counts["all_failed"] < len(markets) else None
    lines += ["", "## Decision check", "",
              f"Across alternatives, {counts['outright']} markets had one winner, "
              f"{counts['joint']} had joint winners and {counts['all_failed']} had no survivor. "
              "Each tied market counts once here. See pairs.csv for direct comparisons."]
    if best:
        lines += ["", describe(best)]
    elif len(plans) > 1 or counts["all_failed"] == len(markets):
        lines += ["", "**No alternative survived.**"]
    lines += ["", "## Delivery", "",
              "| Plan | Dropped items (markets) | Unreleased at M12 | At M60 | At end |",
              "|---|---|---:|---:|---:|"]
    delivery = {}
    for p in plans + [design["baseline"]]:
        rows = [m[p] for m in markets]
        dropped = {}
        for row in rows:
            for item in filter(None, row["dropped"].split(", ")):
                dropped[item] = dropped.get(item, 0)+1
        pending = {k: sum(bool(r["unreleased"+k]) for r in rows) for k in ("12", "60", "end")}
        delivery[p] = dict(dropped=dropped, markets_with_unreleased=pending)
        detail = ", ".join(f"{k} ({v})" for k, v in dropped.items()) or "none"
        lines.append(f"| {p} | {detail} | {pending['12']} | {pending['60']} | {pending['end']} |")
    provenance = {key: design.get("provenance", {}).get(key, "synthetic")
                  for key in ["model", "preferences"] + [i["name"] for i in design["inputs"]]}
    lines += ["", "Unreleased counts include markets with any unshipped named item, including dropped work.",
              "", "## Limits and assumptions", "",
              *["- "+warning for warning in WARNINGS],
              "", "See findings.json for input provenance. Unlabelled assumptions default to synthetic."]
    return dict(schema=1, markets=len(markets), outcomes=counts, minimum_gain=minimum,
                control=design["baseline"], control_failures=sum(not m[design["baseline"]]["survived"] for m in markets),
                comparison=best, alternatives=summary, delivery=delivery, warnings=WARNINGS,
                provenance=provenance), contrasts
