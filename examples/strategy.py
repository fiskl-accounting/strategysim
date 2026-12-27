"""Compare configurable strategic investments over matched customer lifecycles."""
import argparse
from itertools import combinations
import json
from pathlib import Path
from statistics import mean, quantiles
from zipfile import ZipFile, ZIP_DEFLATED

from examples.integrity import paired_interval
from strategysim import __version__
from strategysim.__main__ import write
from strategysim.strategy import market, validate


def summarise(rows, baseline, h):
    last = rows[h-1]
    result = {k:last[k] for k in ("accounts","units","closing_mrr","original_nrr","original_grr","contribution")}
    for k in ("new_accounts","churned_accounts","payroll","spend","addon_revenue","addon_cost","revenue",
              "delivery","service","baseline_cac"):
        result[k] = sum(r[k] for r in rows[:h])
    result["gain"] = result["contribution"]-baseline[h-1]["contribution"]
    return result


def study(profile, design, spec, out):
    prices = validate(profile,design,spec)
    n = design["markets"]
    horizons = sorted({12,design["months"]})
    cases = {h:[] for h in horizons}
    records, monthly, pairs = [], [], []
    for i in range(n):
        params, paths = market(profile,design,spec,prices,i)
        if not i:
            monthly.extend(r for rows in paths.values() for r in rows)
        for h in horizons:
            case = {name:summarise(path,paths["hold"],h) for name,path in paths.items()}
            cases[h].append(case)
            for name, result in case.items():
                records.append(dict(**params, horizon=h, plan=name, **result))
    labels = {name:" + ".join(spec["projects"][k]["label"] for k in ids)
              for name,ids in spec["plans"].items()}
    labels["hold"] = "No new investment"
    results = dict(version=__version__,synthetic=True,markets=n,labels=labels,horizons={})
    lines = [f"# {profile['name']} | Strategic investments","",
             f"{n:,} matched synthetic markets with {design['opening_accounts']:,} opening accounts. "
             f"Annual fixed budget ceiling USD {spec['annual_budget']:,.0f}, funded for {spec['funded_months']} months.",
             f"All arms receive {spec.get('baseline_monthly_payers',0):,} baseline paid signups per month, "
             "separate from any incremental sales. ",
             "Gains compare cumulative contribution with no new investment after delivery, service, "
             "add-on costs and committed spending. P10 is the tenth percentile of that gain.",""]
    for h, markets in cases.items():
        summary = {}
        ties = 0
        for case in markets:
            best = max(r["gain"] for r in case.values())
            winners = [k for k,r in case.items() if best-r["gain"]<=1e-6]
            ties += len(winners)>1
            for k in case:
                case[k]["outright"] = winners==[k]
        for name in labels:
            gains = [case[name]["gain"] for case in markets]
            row = {k:mean(case[name][k] for case in markets) for k in markets[0][name] if k!="outright"}
            row.update(wins=sum(case[name]["outright"] for case in markets),
                       ahead=sum(g>1e-6 for g in gains), p10=quantiles(gains,n=10,method="inclusive")[0])
            summary[name]=row
        order = sorted(summary,key=lambda k:-summary[k]["gain"])
        for a,b in combinations(order,2):
            delta = [case[a]["gain"]-case[b]["gain"] for case in markets]
            pairs.append(dict(horizon=h,plan=a,comparator=b,mean_delta=mean(delta),
                              wins=sum(x>1e-6 for x in delta),ties=sum(abs(x)<=1e-6 for x in delta),
                              **paired_interval(delta,design["materiality"],False)))
        head = next(r for r in pairs if r["horizon"]==h)
        results["horizons"][h] = dict(summary=summary,order=order,ties=ties,head_to_head=head)
        lines.extend([f"## Month {h}","",
                      "| Investment | Mean gain USD | P10 USD | Ahead of hold | Outright wins | MRR USD | NRR |",
                      "|---|---:|---:|---:|---:|---:|---:|"])
        for name in order:
            r = summary[name]
            lines.append(f"| {labels[name]} | {r['gain']:+,.0f} | {r['p10']:+,.0f} | "
                         f"{r['ahead']:,} | {r['wins']:,} | {r['closing_mrr']:,.0f} | {r['original_nrr']:.1%} |")
        lines.extend(["", "| Plan | Fixed spend | Add-on revenue | Add-on cost | New accounts |",
                      "|---|---:|---:|---:|---:|"])
        for name in order:
            r = summary[name]
            lines.append(f"| {labels[name]} | {r['spend']:,.0f} | {r['addon_revenue']:,.0f} | "
                         f"{r['addon_cost']:,.0f} | {r['new_accounts']:,.0f} |")
        lines.extend(["",f"{ties} tied markets. {labels[order[0]]} minus {labels[order[1]]} averaged "
                      f"USD {head['mean_delta']:+,.0f} (approximate 95% paired interval "
                      f"{head['ci_low']:+,.0f} to {head['ci_high']:+,.0f}). {head['verdict']}.",""])
    lines.extend(["## Interpretation","",
                  "Project outcomes and uniform effect draws are synthetic. A failed project consumes its full "
                  "commitment. Launch and ramp delay benefits. Funding expiry ends all ongoing effects. "
                  "Acquired and retained accounts remain exposed to normal churn.",
                  "The opening cohort determines NRR. New sales are excluded. Paid add-ons contribute to NRR "
                  "and incur variable costs outside the fixed investment budget. No terminal value is included.",
                  f"The materiality threshold is USD {design['materiality']:,.0f}. Intervals quantify simulation "
                  "noise under the assumptions. Comparisons between selected leaders are exploratory.",
                  "See strategy.json for project inputs, markets.csv for matched outcomes, pairs.csv for "
                  "each contrast and first_market.csv for the first seed's monthly ledger."])
    out.mkdir(parents=True, exist_ok=False)
    for name,data in (("business",profile),("lifecycle",design),("strategy",spec),("findings",results)):
        (out/f"{name}.json").write_text(json.dumps(data,indent=2,allow_nan=False),encoding="utf-8")
    write(out/"markets.csv",records)
    write(out/"pairs.csv",pairs)
    write(out/"first_market.csv",monthly)
    report = "\n".join(lines)+"\n"
    (out/"report.md").write_text(report,encoding="utf-8")
    with ZipFile(out/"research.zip","x",ZIP_DEFLATED) as z:
        for f in sorted(out.iterdir()):
            if f.suffix in (".json",".csv",".md"):
                z.write(f,f.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("business","lifecycle","strategy"):
        parser.add_argument(k,type=Path)
    parser.add_argument("--markets",type=int)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--check",action="store_true")
    args = parser.parse_args()
    try:
        profile,design,spec = (json.loads(p.read_text(encoding="utf-8")) for p in
                               (args.business,args.lifecycle,args.strategy))
        if args.markets is not None:
            design["markets"] = args.markets
        if args.check:
            validate(profile,design,spec)
            print("Valid strategic investment study")
        elif args.output:
            print(study(profile,design,spec,args.output))
        else:
            parser.error("Supply --check or --output")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
