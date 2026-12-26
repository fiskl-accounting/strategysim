"""Matched fixed policies, consistency checks and cross-trial summaries."""
import re
from statistics import mean, median, stdev

from . import growth, valuation


def benchmarks(deal, limits):
    rows = []
    for channel, share in growth.STRATEGIES.items():
        for q in (None, 1):
            tail = []
            ledger, _ = growth.simulate(deal, limits, growth.fixed(share), buy_quarter=q, tail=tail)
            rows.append(dict(strategy=channel+("_upgrade" if q else ""),
                             **growth.summarise(ledger, limits), **valuation.score(deal, limits, ledger, tail)))
    return sorted(rows, key=lambda r: -r["value_score"])


def audit(name, history):
    """Flag narrow contradictions for review. Do not infer intent from silence."""
    for h in history:
        p, a = h["decision"], h["actual"]
        share = p["direct_share"]
        priority = ("pause" if not p["spend_fraction"] else "equal" if share == .5
                    else "direct" if share > .5 else "firms")
        issues = []
        if priority != p["priority"]:
            issues.append("priority_vs_allocation")
        if abs(p["forecast"]["spend"]-a["spend"]) > 1:
            issues.append("forecast_vs_spend")
        reason = p["rationale"].lower()
        if a["spend"] and re.search(r"\b(no (?:new |further )?acquisition(?:s| spend(?:ing)?)?|"
                                    r"pause (?:all )?acquisition|zero acquisition spend)\b", reason):
            issues.append("possible_pause_vs_spend")
        if p["invest"] and re.search(r"\b(skip (?:the )?upgrade|no upgrade|do not invest)\b", reason):
            issues.append("possible_upgrade_conflict")
        if re.search(r"\bdirect (?:has |offers |channel has )?(?:a )?lower cac\b", reason):
            cost = h["board"]["managed_cac_before_migration"]
            if cost is not None and cost < h["board"]["direct_cac"]:
                issues.append("possible_cac_reversal")
        yield dict(strategy=name, quarter=h["board"]["quarter"], flags="|".join(issues),
                   forecast_spend=p["forecast"]["spend"], actual_spend=a["spend"],
                   invest=p["invest"], priority=p["priority"], allocation=priority)


def aggregate(trials, controls, previous):
    best = max(r["value_score"] for r in controls)
    output = []
    for name in trials[0]:
        scores = [t[name]["value_score"] for t in trials]
        output.append(dict(strategy=name, trials=len(scores), mean_score=mean(scores),
                           median_score=median(scores), sample_sd=stdev(scores) if len(scores)>1 else None,
                           worst=min(scores), best=max(scores),
                           ai_top_including_ties=sum(s == max(r["value_score"] for r in t.values())
                                                     for s,t in zip(scores,trials)),
                           benchmark_wins=sum(s>best for s in scores), mean_vs_best_control=mean(scores)-best,
                           mean_vs_v010=mean(scores)-previous[name] if name in previous else None,
                           upgrades=sum(bool(t[name]["onboarding_investment"]) for t in trials)))
    return sorted(output, key=lambda r: -r["mean_score"])
