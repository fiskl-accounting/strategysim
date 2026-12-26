"""Paired out-of-sample test of frozen v0.12 strategies. No model calls."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median, quantiles

from strategysim import __version__
from strategysim.__main__ import write
from strategysim.distribution import Deal
from strategysim.growth import Limits
from strategysim.season import Market, controls

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = "adaptive_upgrade_booked"
# First comparison is primary. All others isolate decisions or test alternatives.
PAIRS = [
    (PRIMARY, "hybrid_upgrade_booked"),
    (PRIMARY, "direct_upgrade_booked"),
    (PRIMARY, "accountant_upgrade_booked"),
    (PRIMARY, "adaptive_upgrade_none"),
    (PRIMARY, "adaptive_upgrade_seasonal"),
    (PRIMARY, "adaptive_upgrade_dedicated"),
    (PRIMARY, "adaptive_booked"),
    (PRIMARY, "adaptive_none"),
    ("adaptive_none", "hybrid_none"),
    ("adaptive_booked", "adaptive_none"),
    ("adaptive_upgrade_none", "adaptive_none"),
]


def compare(rows, candidate, reference):
    """One vote per market. Ties within half a cent stay in the denominator."""
    pairs = [(r[candidate], r[reference]) for r in rows]
    gains = [a["value_score"] - b["value_score"] for a, b in pairs]
    wins = sum(x >= .005 for x in gains)
    losses = sum(x <= -.005 for x in gains)
    cuts = quantiles(gains, n=10, method="inclusive")
    return dict(candidate=candidate, reference=reference, markets=len(rows),
                wins=wins, losses=losses, ties=len(rows)-wins-losses,
                mean_delta=mean(gains), median_delta=median(gains),
                p10=cuts[0], p90=cuts[-1],
                **{k+"_delta": mean(a[k]-b[k] for a, b in pairs)
                   for k in ("contribution", "terminal_value", "mrr", "waiting")})


def study(output, start=10001, markets=500):
    if start < 10001 or markets < 2:
        raise ValueError("Use start >= 10001 and at least two markets")
    deal = Deal(**json.loads((ROOT / "scenarios/distribution.json").read_text()))
    limits = Limits(**json.loads((ROOT / "scenarios/growth.json").read_text()))
    output.mkdir(parents=True, exist_ok=False)
    levels = (1, .5, 0)
    plan = dict(version=__version__, start=start, markets=markets, primary=PAIRS[0],
                pairs=PAIRS, delegation=levels, deal=asdict(deal), limits=asdict(limits),
                first_market=asdict(Market(start)))
    (output / "design.json").write_text(json.dumps(plan, indent=2))
    paired, summary = [], []
    for level in levels:
        rows = []
        for seed in range(start, start+markets):
            market = Market(seed, delegation=level)
            scores = controls(deal, limits, market)
            rows.append({r["strategy"]: dict(seed=seed, delegation=level, **r) for r in scores})
        write(output / f"markets-{int(level*100)}.csv", [r for row in rows for r in row.values()])
        paired.extend(dict(delegation=level, **compare(rows, a, b)) for a, b in PAIRS)
        for name in sorted(rows[0]):
            group = [r[name] for r in rows]
            summary.append(dict(delegation=level, strategy=name,
                                insolvent=sum(not r["solvent"] for r in group),
                                **{k: mean(item[k] for item in group)
                                   for k in ("value_score", "contribution", "terminal_value",
                                             "mrr", "paying", "waiting", "acquisition")}))
    write(output / "paired.csv", paired)
    write(output / "summary.csv", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start", type=int, default=10001)
    parser.add_argument("--markets", type=int, default=500)
    args = parser.parse_args()
    study(args.output, args.start, args.markets)
