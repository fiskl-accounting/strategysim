"""Offline paired staffing experiments using a v0.11 series archive."""
import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import mean
from zipfile import ZipFile
from examples.ceo_lab import ROOT, Deal, Limits, write
from strategysim.season import Market, replay


def study(archive, output, seeds):
    if seeds < 1:
        raise ValueError("Supply positive seeds")
    d = Deal(**json.loads((ROOT/"scenarios/distribution.json").read_text()))
    l = Limits(**json.loads((ROOT/"scenarios/growth.json").read_text()))
    rows = []
    output.mkdir(parents=True, exist_ok=False)
    with ZipFile(archive) as z:
        for path in sorted(n for n in z.namelist() if n.endswith("/decisions.json")):
            decisions = json.loads(z.read(path))
            for name in ("luna", "haiku55"):
                plans = decisions[name]
                if len(plans) != 12:
                    raise ValueError("Expected 12 decisions per entrant")
                for seed in range(1, seeds+1):
                    market = Market(seed)
                    base = replay(d, l, market, plans, "none")
                    for fraction in (0, .5, 1):
                        for staffing in ("seasonal", "booked", "dedicated"):
                            r = replay(d, l, replace(market, delegation=fraction), plans, staffing)
                            rows.append(dict(trial=path.split("/")[0], strategy=name, seed=seed,
                                             delegation=fraction, staffing=staffing, **r,
                                             baseline=base["value_score"], delta=r["value_score"]-base["value_score"],
                                             mrr_delta=r["mrr"]-base["mrr"]))
    if not rows:
        raise ValueError("No trial decisions found")
    write(output/"paired.csv", rows)
    summary = []
    for f in (0,.5,1):
        for staffing in ("seasonal","booked","dedicated"):
            group = [r for r in rows if r["delegation"]==f and r["staffing"]==staffing]
            gains = sorted(r["delta"] for r in group)
            summary.append(dict(delegation=f, staffing=staffing, n=len(group), mean_delta=mean(gains),
                                mean_cost=mean(r["staff_cost"] for r in group),
                                p10=gains[len(gains)//10], win_rate=mean(g>0 for g in gains),
                                mean_mrr_delta=mean(r["mrr_delta"] for r in group),
                                insolvent=sum(not r["solvent"] for r in group)))
    write(output/"summary.csv", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=100)
    a = parser.parse_args()
    study(a.archive, a.output, a.seeds)
