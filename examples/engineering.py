"""Five-year, matched, offline engineering tournaments."""
import argparse
import json
from itertools import combinations
from pathlib import Path
from statistics import mean, median, quantiles
from zipfile import ZIP_DEFLATED, ZipFile

from examples import boardroom as b, integrity, decision
from strategysim import __version__, engineering as eng
from strategysim.__main__ import write


def study(out, config, markets=100, start=19001):
    eng.validate(config)
    if type(markets) is not int or not 2 <= markets <= 2000 or type(start) is not int or start < 1:
        raise ValueError("Use 2–2000 markets and a positive starting seed")
    raw = b.read(b.ROOT/"scenarios/accounting.json")
    raw["companies"] = [c for c in raw["companies"] if c["id"] in b.SEATS]
    raw.update(economics={}, market_shock=.35)
    out.mkdir(parents=True, exist_ok=False)
    b.dump(out/"design.json", dict(version=__version__, start=start, markets=markets, scenario=raw,
                                   projects=eng.PROJECTS, rivals=eng.RIVALS))
    b.dump(out/"config.json", config)
    opening_mrr = eng.Engine(eng.Scenario.from_dict(raw), start).mrr("fiskl")
    results, yearly, paired = [], [], []
    matched = []
    for seed in range(start, start+markets):
        own = {}
        for name in eng.PLANS:
            rows, years = eng.match(raw, config, name, seed)
            yearly.extend(years)
            integrity.rank(list(rows.values()))
            results.extend(rows.values())
            own[name] = rows["fiskl"]
        matched.append({k: dict(r) for k, r in own.items()})
        integrity.rank(list(matched[-1].values()))
        top = max(map(integrity.score, own.values()))
        ties = sum(integrity.score(r) == top for r in own.values())
        baseline = integrity.score(own["balanced"])
        for name, row in own.items():
            score = integrity.score(row)
            paired.append(dict(seed=seed, plan=name,
                               first=int(row["rank"] == 1 and not row["joint"] and row["survived"]),
                               best=bool(score == top and ties == 1 and score[0]),
                               joint_best=bool(score == top and ties > 1 and score[0]),
                               vs_balanced=int(score > baseline)-int(score < baseline),
                               failure_pair=not (baseline[0] and score[0]),
                               regret=max(r["value"] for r in own.values())-row["value"],
                               **{k: row[k]-own["balanced"][k] for k in
                                  ("year1", "profit", "cash_pv", "terminal_pv", "value", "mrr60")}))
    minimum = config.get("minimum_gain", 0)
    summary = []
    for name in eng.PLANS:
        group = [r for r in paired if r["plan"] == name]
        own = [r for r in results if r["company"] == "fiskl" and r["plan"] == name]
        gains = [r["value"] for r in group]
        cuts = quantiles(gains, n=10, method="inclusive")
        summary.append(dict(plan=name, n=markets, mean_gain=mean(gains), median_gain=median(gains),
                            p10=cuts[0], p90=cuts[-1],
                            **integrity.comparison(group, minimum),
                            **integrity.diagnostics(own, opening_mrr),
                            market_first=sum(r["first"] for r in group),
                            both_live_y1=sum(r["released12"] >= 2 for r in own),
                            **{k+"_delta": mean(r[k] for r in group) for k in
                               ("year1", "profit", "cash_pv", "terminal_pv", "mrr60")},
                            **{k: mean(r[k] for r in own) for k in ("value", "year1", "profit", "terminal", "mrr60")}))
    summary.sort(key=lambda r: (r["failures"], -r["mean_gain"]))
    for key, data in dict(tournaments=results, yearly=yearly, paired=paired, summary=summary).items():
        write(out/(key+".csv"), data)
    report = ["# Fiskl engineering priorities", "",
              f"{markets} matched synthetic markets, seeds {start}–{start+markets-1}. "
              "The four vendor seats use rules and the same five buyer segments. No live model calls.",
              "", "All changes below use the balanced plan as the comparator. Figures are USD.",
              "", *integrity.render(summary, minimum), "", "## Outright wins", "", "| Plan | Mean present value change | Year 1 profit change | 10th percentile | Best plan | Joint best | Vendor wins |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for r in summary:
        report.append(f"| {r['plan']} | {r['mean_gain']:+,.0f} | {r['year1_delta']:+,.0f} | "
                      f"{r['p10']:+,.0f} | {r['best_plan']} | {r['joint_best']} | {r['market_first']} |")
    report.extend(["", "## What the team starts in year one", ""])
    for name, projects in config["plans"].items():
        report.append(f"- **{name}** — " + " then ".join(k.replace("_", " ") for k in projects))
    report.extend(["", f"Each team runs one project at a time. Fiskl has {config['seniors']} senior and "
                   f"{config['juniors']} junior developers plus {config['designers']} designer(s). "
                   "Projects use separate implementation, senior review and design capacity. "
                   "Started work carries over. Unstarted items expire after month 12. All plans then follow the same backlog.",
                   "", f"Present value combines 60 monthly net cash flows and {config['tail_months']} months of "
                   f"continued operations discounted at {config['monthly_discount']:.2%} per month. "
                   "This is a comparison of simulated cash flows, not a sale valuation. "
                   "Best plan compares Fiskl with its other choices. Vendor wins compare Fiskl with rivals. "
                   "Survival through month 60 takes priority. Joint best is separate from outright wins. Values tie at rounded cents. Review the assumed feature impacts and referral rates before deciding."])
    # The standard study ranks all five plans, including the balanced reference.
    counts = decision.outcomes(matched, list(eng.PLANS))
    order = [r["plan"] for r in summary]
    pairs = [decision.contrast(matched, a, b, minimum) for a, b in combinations(order, 2)]
    write(out/"pairs.csv", pairs)
    report += ["", f"Markets with one winner {counts['outright']}, joint first {counts['joint']}, "
               f"no survivor {counts['all_failed']}."]
    if counts["all_failed"] < markets:
        report += ["", decision.describe(pairs[0])]
    report += ["", "## Limits", ""] + ["- "+warning for warning in decision.WARNINGS]
    b.dump(out/"findings.json", dict(schema=1, outcomes=counts, markets=markets,
                                    comparison=pairs[0] if counts["all_failed"] < markets else None,
                                    alternatives=summary, warnings=decision.WARNINGS,
                                    provenance={"model": "synthetic"}, minimum_gain=minimum))
    (out/"report.md").write_text("\n".join(report)+"\n", encoding="utf-8")
    files = ["design.json", "config.json", "tournaments.csv", "yearly.csv", "paired.csv", "summary.csv", "report.md"]
    files.extend(["pairs.csv", "findings.json"])
    b.dump(out/"manifest.json", integrity.manifest(b.ROOT, out, files))
    with ZipFile(out/"research.zip", "x", ZIP_DEFLATED) as z:
        for f in files + ["manifest.json"]:
            z.write(out/f, f)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("template")
    run = sub.add_parser("run")
    run.add_argument("--config", type=Path)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--markets", type=int, default=100)
    run.add_argument("--start", type=int, default=19001)
    args = parser.parse_args()
    try:
        data = (eng.DEFAULT if args.action == "template" else
                study(args.output, b.read(args.config) if args.config else eng.DEFAULT, args.markets, args.start))
        print(json.dumps(data, indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
