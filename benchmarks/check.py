"""Public synthetic benchmarks. Print current results or check the committed reference."""
from dataclasses import replace
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from strategysim import distribution as dist, engineering as eng, growth, uncertainty


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def compute():
    metrics = {}
    scenarios = ROOT.parent/"scenarios"
    case = read(ROOT/"engineering/markets.json")
    d = read(scenarios/case["scenario"])
    for index in case["market_indices"]:
        params, rows = uncertainty.simulate(d, index)
        by_plan = {r["plan"]: r for r in rows}
        for plan in case["plans"]:
            r = by_plan[plan]
            name = f"seed-{params['seed']}/{plan}"
            metrics[name+"/gain"] = r["value"]-by_plan[case["control"]]["value"]
            metrics[name+"/delivered"] = r["released12"]
    c = read(ROOT/"distribution/channels.json")
    deal = dist.Deal(**(read(scenarios/c["scenario"]) | {k: c[k] for k in ("businesses","firms","clients_per_firm")}))
    for channel in ("direct", "partner"):
        metrics[channel+"/contribution"] = dist.summary(dist.cohort(deal, channel))["contribution"]
    limits = growth.Limits(**read(scenarios/c["limits"]))
    for slots in c["onboarding_slots"]:
        budget = replace(limits, onboarding_slots=slots)
        rows, _ = growth.simulate(deal, budget, growth.fixed(c["direct_share"]))
        metrics[f"slots-{slots}/contribution"] = growth.summarise(rows, budget)["contribution"]
    probe = read(ROOT/"economic_integrity/probes.json")
    raw = d["model"]["scenario"]
    for reserve in probe["maintenance"]:
        for imitation in probe["imitation"]:
            rules = dict(imitation=imitation, imitation_lag=probe["imitation_lag"])
            result, _ = eng.match(raw, eng.DEFAULT | dict(maintenance=reserve),
                                  probe["plan"], probe["seed"], experiment=rules)
            focal = result["fiskl"]
            for key in ("value", "max_debt", "exits"):
                metrics[f"maintenance-{reserve}/copy-{imitation}/{key}"] = focal[key]
    return metrics


if __name__ == "__main__":
    actual = compute()
    if sys.argv[1:] == ["--print"]:
        print(json.dumps(actual, indent=2, sort_keys=True))
    else:
        expected = read(ROOT/"expected.json")
        if expected.keys() != actual.keys():
            raise SystemExit("Benchmark keys changed")
        for key, value in actual.items():
            tolerance = 1e-6 if key.endswith(("/delivered", "/exits")) else .005
            if not abs(expected[key]-value) <= tolerance:
                raise SystemExit(f"{key} expected {expected[key]}, observed {value}")
        print(f"{len(actual)} benchmark values verified")
