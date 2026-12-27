"""Compare fixed customer pools and paired distribution policies offline."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
from statistics import mean, quantiles
from itertools import combinations
from zipfile import ZipFile, ZIP_DEFLATED

from strategysim import __version__
from strategysim.__main__ import write
from strategysim.customers import PLANS, market, simulate, validate
from strategysim.distribution import cohort, summary
from examples.integrity import paired_interval


def metrics(rows):
    last = rows[-1]["month"]
    retained = sum(r["paying"] for r in rows if r["month"] == last)
    cash = [0.]*last
    for r in rows:
        cash[r["month"]-1] += r["net"]
    net = sum(cash)
    payback = next((m for m in range(1, last+1) if sum(cash[:m]) >= 0), None)
    totals = {k: sum(r[k] for r in rows) for k in
              ("reach", "trials", "activated", "added", "early_loss", "exits", "lost_with_firm",
               "acquisition", "revenue", "commission", "service", "migration", "support", "team", "project")}
    return dict(**totals, paying=retained, contribution=net, payback=payback,
                per_retained=net/retained if retained else None,
                team_months=len({r["month"] for r in rows if r["staffed"]}))


def study(design, out):
    d, f = validate(design)
    baseline = [summary(cohort(d, c)) for c in ("direct", "partner")]
    ledger, base = [], {}
    for name in PLANS:
        rows = simulate(d, f, name)
        base[name] = metrics(rows)
        ledger.extend(dict(plan=name, **r) for r in rows)
    # Preserve historical acquisition cost per new payer as a separate counterfactual.
    paid = replace(d, direct_cac=d.direct_cac*f.direct_activation*f.direct_payment)
    base["direct_paid_cac"] = metrics(simulate(paid, f, "direct"))
    base["partner_no_blackout"] = metrics(simulate(d, replace(f, blackout=[]), "accountant"))
    base["direct_signed"] = metrics(simulate(d, replace(f, direct_activation=1,
                                                direct_payment=1, trial_months=0), "direct"))
    records, draws, repriced = [], [], []
    for i in range(design["markets"]):
        deal, funnel, lives, params = market(design, i)
        results = {p: metrics(simulate(deal, funnel, p, lives)) for p in PLANS}
        values = {p: r["contribution"] for p, r in results.items()}
        draws.append(values)
        # Reprice only the direct arm. This changes no acquisition decisions.
        delta = values["direct"] + deal.direct_cac*(deal.businesses-results["direct"]["added"])
        repriced.append(delta-values["accountant"])
        for p, r in results.items():
            records.append(dict(seed=design["seed"]+i, plan=p,
                                **{"input_"+k:v for k,v in params.items()},
                                paid_cac_delta=repriced[-1] if p == "direct" else None, **r))
    pairs = []
    for a, b in combinations(PLANS, 2):
        diff = [v[a]-v[b] for v in draws]
        pairs.append(dict(plan=a, comparator=b, mean_delta=mean(diff),
                          wins=sum(x > 1e-7 for x in diff), ties=sum(abs(x) <= 1e-7 for x in diff),
                          **(paired_interval(diff, 0, False) if len(diff)>1 else {})))
    ranking = []
    for p in PLANS:
        values = [v[p] for v in draws]
        ranking.append(dict(plan=p, mean=mean(values),
                            p10=quantiles(values, n=10, method="inclusive")[0] if len(values)>1 else None,
                            outright=sum(v[p] > max(x for k, x in v.items() if k != p)+1e-7 for v in draws)))
    ranking.sort(key=lambda x: -x["mean"])
    direct, partner, team = (base[k]["contribution"] for k in ("direct","accountant","assisted"))
    months = base["assisted"]["team_months"]
    # Direct contribution is linear in activation with fixed reach and pre-paid spend.
    gross = direct+base["direct"]["acquisition"]
    threshold = (partner+base["direct"]["acquisition"])*f.direct_activation/gross if gross else None
    capacity_groups = {}
    for label, low in (("below", True), ("at_or_above", False)):
        deltas = [v["assisted"]-v["accountant"] for r, v in zip(records[::len(PLANS)], draws)
                  if (r.get("input_slots", f.slots) < f.slots) == low]
        if deltas:
            capacity_groups[label] = dict(n=len(deltas), mean_delta=mean(deltas))
    results = dict(assistance_by_capacity=capacity_groups, version=__version__, synthetic=True, markets=len(draws), historical=baseline,
                   base=base, ranking=ranking, comparisons=pairs,
                   direct_activation_to_match=threshold,
                   paid_cac_vs_accountant=dict(mean_delta=mean(repriced),
                        wins=sum(x>1e-7 for x in repriced), ties=sum(abs(x)<=1e-7 for x in repriced)),
                   break_even_team_fee=f.team_fee+(team-partner)/months if months else None)
    lines = ["# Distribution study", "", "Synthetic USD contribution after acquisition and operating costs.",
             f"Fixed reach of {d.businesses:,} over {d.months} months. Acquisition and project ceiling "
             f"of ${design['budget']:,.0f}. No reinvestment. See design.json for assumptions.", "",
             "## Historical signed cohorts", ""]
    for r in baseline:
        lines.append(f"- {r['channel']} earned ${r['contribution']:,.0f}.")
    lines.extend(["", "## Base funnel with expected practice losses", "",
                  "| Plan | New payers | Retained | Contribution | Payback month |",
                  "|---|---:|---:|---:|---:|"])
    for p, r in base.items():
        lines.append(f"| {p} | {r['added']:.1f} | {r['paying']:.1f} | ${r['contribution']:,.0f} | {r['payback'] or 'never'} |")
    lines.extend(["", "Direct spend is per prospect. direct_paid_cac holds cost per paying signup constant. "
                  "direct_signed starts with paying customers and retains early loss. "
                  "partner_no_blackout keeps the normal monthly capacity year-round.", "",
                  f"## {len(draws):,} matched markets with whole practice exits", "",
                  "| Plan | Mean | P10 | Outright wins |", "|---|---:|---:|---:|"])
    for r in ranking:
        downside = f"${r['p10']:,.0f}" if r['p10'] is not None else "—"
        lines.append(f"| {r['plan']} | ${r['mean']:,.0f} | {downside} | {r['outright']} |")
    lines.extend(["", "See pairs.csv for paired differences. Intervals reflect simulation precision "
                  "under the chosen ranges. They do not measure real-world forecast accuracy."])
    lines.extend(["", "## Sensitivities", "",
                  f"Direct beat the accountant plan in {pairs[0]['wins']} markets. "
                  f"Charging direct acquisition per paying signup instead gives "
                  f"{results['paid_cac_vs_accountant']['wins']} direct wins and "
                  f"a mean direct advantage of USD {mean(repriced):+,.0f}."])
    if threshold is not None:
        lines.append(f"Base direct activation needed to match firms is {threshold:.2%} "
                     "(values over 100% are infeasible).")
    if months:
        lines.append(f"Base break-even fee per staffed month is USD {results['break_even_team_fee']:,.0f}.")
    lines.extend(["", "## Seasonal assistance", "",
                  "Exploratory split at the design’s normal capacity. Figures include staffing fees."])
    for k, group in capacity_groups.items():
        lines.append(f"- {k.replace('_',' ').capitalize()} {f.slots} ordinary slots per month, "
                     f"assistance changed mean contribution by USD {group['mean_delta']:+,.0f} "
                     f"across {group['n']} markets.")
    lines.extend(["", "## Interpretation", "",
                  "A firm signs a portfolio. Only participating clients enter the migration queue. "
                  "Individual trials can fail to activate or pay. Practice exits remove their clients. "
                  "Earlier billing can increase cumulative earnings even when more clients have churned by the end.",
                  "", "Hybrid splits reach across channels. Tooling improves activation and reduces migration "
                  "friction and ramp time at the configured cost. Assisted buys blackout capacity. "
                  "Adaptive compares six months of equal pilot cash flows before allocating the rest. "
                  "Unused funds stay idle. Ongoing service and migration costs reduce contribution. "
                  "No replacement customers, financing limit or terminal valuation are modelled.",
                  "", "Before deciding, measure cost per prospect and payer separately, practice uptake, "
                  "time to first bill, staffed migration costs and retained ledgers by cohort."])
    out.mkdir(parents=True, exist_ok=False)
    write(out/"months.csv", ledger)
    write(out/"markets.csv", records)
    write(out/"pairs.csv", pairs)
    for name, obj in (("design", design), ("findings", results)):
        (out/f"{name}.json").write_text(json.dumps(obj, indent=2, allow_nan=False), encoding="utf-8")
    report = "\n".join(lines)+"\n"
    (out/"report.md").write_text(report, encoding="utf-8")
    with ZipFile(out/"research.zip", "x", ZIP_DEFLATED) as z:
        for file in sorted(out.iterdir()):
            if file.suffix in {".json", ".md", ".csv"}:
                z.write(file, file.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("--markets", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        design = json.loads(args.design.read_text(encoding="utf-8"))
        if args.markets is not None:
            design["markets"] = args.markets
        validate(design)
        if args.check:
            print("Valid customer study")
        elif args.output:
            print(study(design, args.output))
        else:
            parser.error("Supply --output or --check")
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
