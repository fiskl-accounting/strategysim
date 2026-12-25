"""Run with python -m examples.compare_accounting from the repository root."""
import json
from dataclasses import replace
from pathlib import Path
from statistics import mean

from strategysim.engine import Engine, Scenario
from strategysim.policies import decide, resolve

SCENARIO = Path(__file__).resolve().parents[1] / "scenarios/accounting.json"


def run(scenario, seed, policy):
    engine = Engine(scenario, seed)
    assignments = {"fiskl": resolve(policy, scenario.capability_names)}
    for _ in range(36):
        engine.step(decide(engine, assignments))
    row = next(r for r in engine.opening_rows() if r["company"] == "fiskl")
    return {**{s: h["fiskl"] for s, h in engine.holdings.items()},
            "total": row["customers"], "mrr": row["mrr"], "cash": row["cash"]}


def main():
    scenario = Scenario.from_dict(json.loads(SCENARIO.read_text(encoding="utf-8")))
    strategies = {
        "balanced": "baseline",
        "collaboration": "focus:collaboration",
        "automation": "focus:automation",
        "multicurrency": "focus:multicurrency",
        "split": {"collaboration": .5, "automation": .5},
    }
    print("Synthetic market | Fiskl | month 36 | paired seeds 0–19")
    results = {name: [run(scenario, seed, policy) for seed in range(20)]
               for name, policy in strategies.items()}
    for name, rows in results.items():
        print(name, {k: round(mean(r[k] for r in rows), 1) for k in rows[0]})
        if name != "balanced":
            for metric in ("accounting_firms", "total"):
                changes = [100 * (r[metric] / b[metric] - 1)
                           for r, b in zip(rows, results["balanced"])]
                print(f"  {metric} change vs balanced: {min(changes):+.2f}% to {max(changes):+.2f}%")


    print("Sensitivity to accounting firms' collaboration weight | seed 42")
    firms = next(s for s in scenario.segments if s.id == "accounting_firms")
    for weight in (.1, .2, .4, .6):
        scale = (1 - weight) / (1 - firms.preferences["collaboration"])
        preferences = {k: weight if k == "collaboration" else v * scale
                       for k, v in firms.preferences.items()}
        segments = tuple(replace(s, preferences=preferences) if s == firms else s
                         for s in scenario.segments)
        adjusted = replace(scenario, segments=segments)
        control = run(adjusted, 42, "baseline")
        split = run(adjusted, 42, strategies["split"])
        print(f"{weight:.0%} weight: {split['total'] - control['total']:+.1f} total accounts vs balanced")


if __name__ == "__main__":
    main()
