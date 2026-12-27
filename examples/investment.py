"""Run matched engineering investments with the customer funnel."""
import argparse
from dataclasses import replace
from itertools import combinations
import json
from pathlib import Path
from statistics import mean, quantiles
from zipfile import ZipFile, ZIP_DEFLATED

from examples.integrity import paired_interval
from strategysim import __version__, customers
from strategysim.__main__ import write
from strategysim.investment import PLANS, PROJECTS, draw, simulate, validate


def summarise(rows, horizon):
    window = rows[:horizon]
    result = {key: sum(r[key] for r in window) for key in
              ("net", "direct", "partner", "direct_added", "partner_added", "payroll",
               "build_cost", "running_cost", "rival_cost", "migration_spend", "acquisition")}
    for p in PROJECTS:
        result[p+"_launch"] = next((r["month"] for r in window if r[p+"_live"]), None)
    return dict(**result, paying=window[-1]["paying"], debt=window[-1]["debt"])


def check(spec, design):
    validate(spec)
    d, _ = customers.validate(design, fixed_reach=False)
    if d.months <= 12 or design["markets"] < 2:
        raise ValueError("Use a follow-up horizon over 12 months and at least two markets")


def study(spec, design, out):
    check(spec, design)
    count, start = design["markets"], design["seed"]
    horizons = (12, design["deal"]["months"])
    samples = {h: [] for h in horizons}
    records, ledger, stress = [], [], []
    for i in range(count):
        d, f, lives, params = customers.market(design, i)
        seed = start+i
        sample = draw(spec, seed)
        markets = {h: {} for h in horizons}
        for plan in PLANS:
            rows = list(simulate(d, f, lives, spec, sample, plan))
            if i == 0:
                ledger.extend(dict(seed=seed, plan=plan, **r) for r in rows)
            for h in horizons:
                result = summarise(rows, h)
                markets[h][plan] = result
                result["gain"] = result["net"]-markets[h]["hold"]["net"]
                records.append(dict(seed=seed, plan=plan, horizon=h, **params, **sample, **result))
        for h in horizons:
            samples[h].append(markets[h])
        # Change one arm at a time, retaining its proof outcome and effort shock.
        target = spec["projects"]["activation"]
        equal = spec["projects"]["migration"] | {k: target[k] for k in ("proof", "build")}
        equal_spec = spec | {"projects": spec["projects"] | {"migration": equal}}
        half = sample | {"activation_lift": sample["activation_lift"]/2}
        short = replace(d, months=12)
        migration = sum(r["net"] for r in simulate(short, f, lives, equal_spec, sample, "migration"))
        activation = sum(r["net"] for r in simulate(short, f, lives, spec, half, "activation"))
        stress.append(dict(seed=seed, equal_effort=markets[12]["activation"]["net"]-migration,
                           half_lift=activation-markets[12]["migration"]["net"]))
    findings = dict(version=__version__, synthetic=True, markets=count, horizons={})
    pairs = []
    lines = ["# Engineering investment decision", "",
             f"{count:,} matched synthetic markets, {design['deal']['businesses']:,} direct prospects and "
             f"{design['deal']['firms']} practices. Each route receives four quarterly intakes in year one.",
             "Gains are cumulative USD contribution relative to keeping the same team with no new releases. "
             "The later horizon follows those same cohorts without new prospects.", ""]
    for h, markets in samples.items():
        summary = []
        for plan in PLANS:
            gains = [r[plan]["gain"] for r in markets]
            summary.append(dict(plan=plan, mean_gain=mean(gains),
                                p10=quantiles(gains, n=10, method="inclusive")[0],
                                ahead=sum(x > 1e-7 for x in gains),
                                extra_payers=mean(r[plan]["paying"]-r["hold"]["paying"] for r in markets),
                                **{p+"_live": sum(r[plan][p+"_launch"] is not None for r in markets)
                                   for p in PROJECTS}))
        summary.sort(key=lambda x: -x["mean_gain"])
        for a, b in combinations(PLANS, 2):
            gains = [r[a]["gain"]-r[b]["gain"] for r in markets]
            pairs.append(dict(horizon=h, plan=a, comparator=b, mean_delta=mean(gains),
                              wins=sum(x>1e-7 for x in gains), ties=sum(abs(x)<=1e-7 for x in gains),
                              **paired_interval(gains, spec["materiality"], False)))
        head = next(p for p in pairs if p["horizon"] == h and p["plan"] == "activation"
                    and p["comparator"] == "migration")
        gross = mean(r["activation"]["direct"]-r["hold"]["direct"] for r in markets)
        # Direct arrivals scale linearly. Neither the practice queue nor delivery changes.
        threshold = (d.businesses*(gross-head["mean_delta"])/gross if gross > 1e-7 else None)
        findings["horizons"][h] = dict(summary=summary, head_to_head=head,
                                       approximate_direct_volume_to_match=threshold)
        lines.extend([f"## Month {h}", "",
                      "| Plan | Mean gain | P10 | Ahead of hold | Extra retained |",
                      "|---|---:|---:|---:|---:|"])
        for r in summary:
            lines.append(f"| {r['plan']} | {r['mean_gain']:+,.0f} | {r['p10']:+,.0f} | "
                         f"{r['ahead']:,} | {r['extra_payers']:+.1f} |")
        lines.extend(["", f"Activation minus migration averaged USD {head['mean_delta']:+,.0f}. "
                      f"The paired 95% interval was {head['ci_low']:+,.0f} to {head['ci_high']:+,.0f}. "
                      f"Activation won {head['wins']:,} comparisons with {head['ties']:,} ties.", ""])
        if threshold is not None and threshold >= 0:
            lines.extend([f"At fixed practice volume, approximately {threshold:,.0f} direct prospects "
                          "would equalise average gains under these assumptions.", ""])
    findings["stress"] = {}
    lines.extend(["## Year-one sensitivity", "",
                  "Mean activation minus migration, changing one assumption at a time.", ""])
    for key, label in (("equal_effort", "Give migration the same proof and build estimates as activation"),
                       ("half_lift", "Halve the estimated direct activation improvement")):
        diff = [r[key] for r in stress]
        findings["stress"][key] = dict(mean_delta=mean(diff), wins=sum(x>1e-7 for x in diff),
                                       **paired_interval(diff, spec["materiality"], False))
        lines.append(f"- {label}. The difference becomes USD {mean(diff):+,.0f}.")
    lines.extend(["", "## Decision limits", "",
                  "Activation improves the fraction of direct trials that activate. Migration reduces friction, "
                  "raises partner activation and saves migration labour, with faster ramps for newly signed firms. "
                  "Neither route bypasses practice blackouts. Failed proofs block rollout. "
                  "A completed build starts affecting trials the next month.",
                  "The two sequential plans build the named project first and the other second. "
                  "Parallel splits available engineering capacity. Hold ships neither project.", "",
                  f"Materiality is USD {spec['materiality']:,.0f}. Intervals measure simulation noise, "
                  "not confidence in the assumptions. P10 is the tenth percentile of incremental gain.",
                  "The control retains the same team. Do not count existing payroll twice. "
                  "New hires and the value of displaced work need separate justification. "
                  "There is no terminal value, reinvestment or new acquisition after month 12.",
                  "Validate actual delivery effort, trial conversion, migration labour, eligible ledgers "
                  "and partner uptake before funding either project."])
    out.mkdir(parents=True, exist_ok=False)
    write(out/"markets.csv", records)
    write(out/"stress.csv", stress)
    write(out/"pairs.csv", pairs)
    write(out/"first_market.csv", ledger)
    for name, data in (("investment", spec), ("customers", design), ("findings", findings)):
        (out/f"{name}.json").write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    report = "\n".join(lines)+"\n"
    (out/"report.md").write_text(report, encoding="utf-8")
    with ZipFile(out/"research.zip", "x", ZIP_DEFLATED) as z:
        for path in sorted(out.iterdir()):
            if path.suffix in {".md", ".json", ".csv"}:
                z.write(path, path.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("investment", type=Path)
    parser.add_argument("customers", type=Path)
    parser.add_argument("--markets", type=int)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        spec, design = [json.loads(p.read_text(encoding="utf-8")) for p in
                        (args.investment, args.customers)]
        if args.markets is not None:
            design["markets"] = args.markets
        check(spec, design)
        if args.check:
            print("Valid investment study")
        elif args.output:
            print(study(spec, design, args.output))
        else:
            parser.error("Supply --output or --check")
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
