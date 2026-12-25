"""Paired Fiskl go-to-market experiments. All example inputs are synthetic."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from statistics import mean, median

from examples.compare_channels import scenario_data
from strategysim import __version__
from strategysim.__main__ import write
from strategysim.product import validate_vector
from strategysim.engine import Engine, Scenario, OUTSIDE
from strategysim.quarterly import Quarterly, scripted

# template, initial accounts per vendor, outside, relative price, search, review, price sensitivity
GROUPS = {
    "solo": ("freelancers", 650, 16000, .5, .055, .10, 1.9),
    "micro_2_9": ("domestic_smes", 590, 12000, 1, .045, .08, 1.4),
    "small_10_49": ("domestic_smes", 330, 6000, 1.8, .035, .06, 1.1),
    "medium_50_249": ("international_smes", 90, 1500, 3, .02, .035, .8),
    "independent": ("accounting_firms", 240, 3000, 1, .04, .07, 1.2),
    "firms": ("accounting_firms", 100, 1400, 2, .03, .045, .8),
}
DIRECT = tuple(GROUPS)[:4]
PARTNERS = tuple(GROUPS)[4:]


def strategies():
    result = {"broad": {g: 1/6 for g in GROUPS}}
    for name, selected in [("partners", PARTNERS), ("direct", DIRECT)] + [(g, (g,)) for g in GROUPS]:
        result[name] = {g: .8/len(selected) if g in selected else .2/(6-len(selected)) for g in GROUPS}
    return result


def market():
    data = scenario_data()
    data.update(name="Fiskl synthetic buyer groups", economics={"brand_update": .12})
    templates = {s["id"]: s for s in data["segments"]}
    data["segments"] = []
    for sid, (template, _, outside, mult, search, review, price) in GROUPS.items():
        s = deepcopy(templates[template])
        s.update(id=sid, outside=outside, price_multiplier=mult, price_reference=40*mult,
                 price_sensitivity=price, search_rate=search, review_rate=review, strict_fraction=.5)
        if sid in DIRECT:
            rate = dict(zip(DIRECT, (.025, .05, .025, .005)))[sid]
            s.update(referral_source="firms", referrals_per_account=rate,
                     extra_referrals={"independent": rate*.3})
        data["segments"].append(s)
    for c in data["companies"]:
        c["customers"] = {g: params[1] for g, params in GROUPS.items()}
        c["awareness"] = {g: .1 for g in GROUPS}
    return data


def draw(seed):
    rng = Random(seed)
    return dict(seed=seed, referral_factor=10**rng.uniform(-1, 1),
                strict=rng.uniform(.05, .95), elasticity=rng.uniform(.35, 1.15),
                brand=rng.uniform(.02, .22), price_pressure=rng.uniform(.8, 1.25),
                practice_pool=rng.uniform(.5, 2), larger_pool=rng.uniform(.5, 2),
                slowdown=rng.choice([False, True]), price_war=rng.choice([False, True]))


def vary(base, params):
    raw = deepcopy(base)
    raw["marketing_elasticity"] = params["elasticity"]
    raw["economics"]["brand_update"] = params["brand"]
    for s in raw["segments"]:
        s["strict_fraction"] = min(1, 2 * s["strict_fraction"] * params["strict"])
        s["price_sensitivity"] *= params["price_pressure"]
        if s["id"] in PARTNERS:
            s["outside"] *= params["practice_pool"]
        else:
            s["referrals_per_account"] *= params["referral_factor"]
            s["extra_referrals"]["independent"] *= params["referral_factor"]
            if s["id"] in DIRECT[2:]:
                s["outside"] *= params["larger_pool"]
    return Scenario.from_dict(raw)


def simulate(scenario, params, target, months=36):
    def fiskl(view):
        return scripted(view, False) | dict(targeting=target, roadmap={"collaboration": .5, "tax": .5},
                                            rationale="Hold price and roadmap fixed across audiences.")

    def challenger(view):
        plan = scripted(view)
        if params["price_war"] and 5 <= view["quarter"] <= 6:
            plan["price"] = view["price_range"][0]
        return plan

    e = Engine(scenario, params["seed"])
    game = Quarterly(e, {"fiskl": fiskl, "xero": challenger})
    starting = e.state["fiskl"].cash
    referrals = search = switches = marketing = 0
    for month in range(1, months+1):
        if params["slowdown"] and month in (13, 19):
            e.segments = {s.id: replace(s, search_rate=.6*s.search_rate, monthly_growth=0)
                          if month == 13 else s for s in sorted(scenario.segments, key=lambda v: v.id)}
        rows, _, flows = e.step(game.decide())
        marketing += sum(r["marketing"] for r in rows if r["company"] == "fiskl")
        for f in flows:
            if f["to"] != "fiskl" or f["from"] == "fiskl":
                continue
            if f["reason"] == "referral":
                referrals += f["customers"]
            elif f["from"] == OUTSIDE:
                search += f["customers"]
            else:
                switches += f["customers"]
    st = e.state["fiskl"]
    return dict(profit=st.cash-starting, mrr=e.mrr("fiskl"), survived=st.active,
                marketing=marketing, referrals=referrals, direct_search=search, switches=switches,
                **{g: e.holdings[g]["fiskl"] for g in GROUPS})


def paired(job):
    base, params, targets = job
    scenario = vary(base, params)
    rows = [dict(**params, strategy=name, **simulate(scenario, params, weights))
            for name, weights in targets.items()]
    best = max(r["profit"] for r in rows)
    baseline = next(r["profit"] for r in rows if r["strategy"] == "broad")
    for row in rows:
        row.update(profit_delta=row["profit"]-baseline, best=row["profit"] == best)
    return rows


def summarise(rows):
    summary = []
    for name in sorted({r["strategy"] for r in rows}):
        subset = [r for r in rows if r["strategy"] == name]
        deltas = sorted(r["profit_delta"] for r in subset)
        summary.append(dict(strategy=name, markets=len(subset), wins=sum(r["best"] for r in subset),
                            beat_broad=sum(d > 0 for d in deltas), median_delta=median(deltas),
                            p10_delta=deltas[len(deltas)//10], p90_delta=deltas[-1-len(deltas)//10],
                            **{k: mean(r[k] for r in subset) for k in
                               ("profit", "mrr", "referrals", "direct_search", "switches", "survived")}))
    return sorted(summary, key=lambda r: -r["profit"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--markets", type=int, default=256)
    p.add_argument("--seed", type=int, default=6000)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--targets", type=Path)
    p.add_argument("--calibration", type=Path)
    args = p.parse_args()
    if min(args.markets, args.workers) < 1:
        p.error("Positive markets and workers required")
    base = market()
    if args.calibration:
        from strategysim.calibration import calibrate
        base = calibrate(base, args.calibration)
    targets = json.loads(args.targets.read_text()) if args.targets else strategies()
    if not isinstance(targets, dict) or "broad" not in targets:
        p.error("Include a broad control")
    for name, shares in targets.items():
        if not name.isidentifier() or not isinstance(shares, dict) or not set(shares) <= set(GROUPS):
            p.error("Use identifier strategy labels and known buyer groups")
        validate_vector(shares, shares, name, shares=True)
    if targets["broad"] != strategies()["broad"]:
        p.error("Use the equal-share broad control")
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = dict(version=__version__, first_seed=args.seed, markets=args.markets, months=36,
                    calibrated=bool(args.calibration))
    for name, data in [("base", base), ("targets", targets), ("manifest", manifest)]:
        (args.output / f"{name}.json").write_text(json.dumps(data, indent=2))
    jobs = [(base, draw(args.seed+i), targets) for i in range(args.markets)]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for group in pool.map(paired, jobs) for r in group]
    summary = summarise(rows)
    write(args.output / "results.csv", rows)
    write(args.output / "summary.csv", summary)
    for row in summary:
        print(row["strategy"], row["wins"], round(row["profit"]), round(row["median_delta"]))


if __name__ == "__main__":
    main()
