"""Compare acquiring new paying accounts with expanding an existing book."""
import argparse
import json
from pathlib import Path
from statistics import mean, quantiles
from zipfile import ZipFile, ZIP_DEFLATED

from examples.integrity import paired_interval
from strategysim import __version__
from strategysim.__main__ import write
from strategysim.lifecycle import PLANS, draw, simulate, validate


def evaluate(profile, design, prices, horizons):
    runs = {p: simulate(profile, design, p, prices) for p in PLANS}
    for plan, rows in runs.items():
        cumulative = 0.
        for r, hold in zip(rows, runs["hold"]):
            cumulative += r["net"]-hold["net"]
            r["gain"] = cumulative
            r["incremental_accounts"] = r["accounts"]-hold["accounts"]
            r["incremental_units"] = r["units"]-hold["units"]
    summary = {}
    for h in horizons:
        data = {}
        for p, rows in runs.items():
            last = rows[h-1]
            data[p] = {k: last[k] for k in ("accounts","units","closing_mrr","original_mrr",
                                            "original_nrr","original_grr","incremental_accounts","incremental_units","contribution","gain")}
            for k in ("spend","new_accounts","new_units","eligible_offers","acceptances","campaign_units"):
                data[p][k] = sum(r[k] for r in rows[:h])
        summary[h] = data
    return runs, summary


def comparison(rows, materiality):
    differences = [r["expand"]["gain"]-r["acquire"]["gain"] for r in rows]
    stats = paired_interval(differences, materiality, False)
    stats.update(mean_delta=mean(differences), expand_wins=sum(x>1e-6 for x in differences),
                 acquire_wins=sum(x < -1e-6 for x in differences),
                 ties=sum(abs(x)<=1e-6 for x in differences))
    return stats


def hurdle(case, design):
    # A single offer per original account makes the increment linear in take-up.
    gross = case["expand"]["gain"]+case["expand"]["spend"]
    target = case["acquire"]["gain"]+case["acquire"]["spend"]
    if gross <= 0:
        return None, None
    return design["take_up"]*target/gross, design["opening_accounts"]*target/gross


def study(profile, design, out):
    prices = validate(profile, design)
    horizons = sorted({12, design["months"]})
    runs, base = evaluate(profile, design, prices, horizons)
    records, paired = [], {h: [] for h in horizons}
    for i in range(design["markets"]):
        params = draw(design,i)
        _, results = evaluate(profile, design | params, prices, horizons)
        for h, case in results.items():
            paired[h].append(case)
            for plan, row in case.items():
                records.append(dict(seed=design["seed"]+i, horizon=h, plan=plan, **params, **row))
    budget = design["paid_cac"]*design["new_payers"]
    findings = dict(version=__version__, name=profile["name"], synthetic=True,
                    markets=design["markets"], budget=budget, base=base, horizons={})
    lines = [f"# {profile['name']} | Acquire or expand?", "",
             f"{design['markets']:,} matched synthetic markets. Start with {design['opening_accounts']:,} "
             f"paying accounts. Spend USD {budget:,.0f} over {design['campaign_months']} months "
             f"to acquire {design['new_payers']:,} paying accounts or to offer existing accounts an upgrade.",
             "Hold spends nothing. Gains are cumulative revenue less delivery, service and campaign "
             "costs relative to hold. No overhead, terminal value or reinvestment is included.", "",
             f"Quantity levels are {design['levels']}. An offer moves an accepting account up one level. "
             f"The fixed case uses {design['churn']:.1%} monthly churn, {design['upgrade']:.1%} organic "
             f"upgrades and {design['downgrade']:.1%} downgrades among survivors. "
             f"New accounts face {design['early_loss']:.1%} extra loss before their second bill. "
             "Tables show means across random draws, except P10 which shows the tenth percentile.", ""]
    for h, markets in paired.items():
        comparison_stats = comparison(markets, design["materiality"])
        threshold, size = hurdle(base[h], design)
        summary = {}
        for p in PLANS:
            summary[p] = {key: mean(r[p][key] for r in markets) for key in markets[0][p]}
            summary[p]["p10_gain"] = quantiles([r[p]["gain"] for r in markets],n=10,method="inclusive")[0]
        findings["horizons"][h] = dict(comparison=comparison_stats, means=summary,
                                       base_take_up_to_match=threshold, base_accounts_to_match=size)
        lines.extend([f"## Month {h}", "",
                      "| Plan | Gain USD | P10 gain | Accounts | Units | Closing MRR | NRR | GRR |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|"])
        for p, r in summary.items():
            lines.append(f"| {p} | {r['gain']:+,.0f} | {r['p10_gain']:+,.0f} | {r['accounts']:,.0f} | "
                         f"{r['units']:,.0f} | {r['closing_mrr']:,.0f} | {r['original_nrr']:.1%} | "
                         f"{r['original_grr']:.1%} |")
        c = comparison_stats
        lines.extend(["", f"Expansion minus acquisition averaged USD {c['mean_delta']:+,.0f} "
                      f"(approximate 95% interval {c['ci_low']:+,.0f} to {c['ci_high']:+,.0f}). "
                      f"Expansion won {c['expand_wins']:,} markets and acquisition won {c['acquire_wins']:,}, "
                      f"with {c['ties']} ties.", ""])
        lines.extend([f"Relative to hold, acquisition leaves {summary['acquire']['incremental_accounts']:,.0f} "
                      f"additional paying accounts and {summary['acquire']['incremental_units']:,.0f} additional units. "
                      f"Expansion leaves {summary['expand']['incremental_units']:,.0f} additional units "
                      "on the existing book.", ""])
        if threshold is not None and threshold >= 0:
            lines.extend([f"In the fixed base case, expansion matches acquisition at {threshold:.2%} "
                          f"incremental take-up among eligible accounts. At {design['take_up']:.0%} take-up, "
                          f"the equivalent opening book is about {size:,.0f} accounts at unchanged spend. "
                          "Take-up above 100% is infeasible.", ""])
    base_expansion = base[horizons[-1]]["expand"]
    if base_expansion["acceptances"] > 0:
        average = base_expansion["campaign_units"]/base_expansion["acceptances"]
        lines.extend(["## Fixed campaign assumptions", "",
                      f"The base case assumes {base_expansion['acceptances']:,.0f} accepted upgrades "
                      f"from {base_expansion['eligible_offers']:,.0f} eligible opportunities, "
                      f"averaging {average:.2f} additional units per acceptance before later losses.", ""])
    lines.extend(["## Interpretation", "",
                  "MRR includes all paying accounts. NRR and GRR follow the original book only since "
                  "month one, excluding every new sale. GRR tracks the lowest retained recurring charge "
                  "per original account. A higher NRR alone cannot establish a better investment.",
                  "One-time outreach is spread across the campaign. Only surviving accounts with room "
                  "to grow that would otherwise stay at their level can take the offer. Upgrades continue "
                  "to face churn and downsizing. Acquisition assumes paid signups can be bought at the "
                  "specified cost. Break-even values change one input at a time and assume unchanged reach efficiency.",
                  "Intervals reflect Monte Carlo sampling only. Monthly rows describe the fixed base case. "
                  "Check real paid acquisition cost, account mix, incremental seat adoption and durability "
                  "against a control before investing."])
    out.mkdir(parents=True, exist_ok=False)
    write(out/"months.csv", [r for rows in runs.values() for r in rows])
    write(out/"markets.csv", records)
    for name, data in (("business",profile), ("lifecycle",design), ("findings",findings)):
        (out/f"{name}.json").write_text(json.dumps(data, indent=2, allow_nan=False),encoding="utf-8")
    report = "\n".join(lines)+"\n"
    (out/"report.md").write_text(report,encoding="utf-8")
    with ZipFile(out/"research.zip","x", ZIP_DEFLATED) as z:
        for file in sorted(out.iterdir()):
            if file.suffix in (".json",".csv",".md"):
                z.write(file,file.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile",type=Path)
    parser.add_argument("design",type=Path)
    parser.add_argument("--markets",type=int)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    try:
        profile, design = (json.loads(p.read_text(encoding="utf-8")) for p in (args.profile,args.design))
        if args.markets is not None:
            design["markets"] = args.markets
        if args.check:
            validate(profile,design)
            print("Valid lifecycle study")
        elif args.output:
            print(study(profile,design,args.output))
        else:
            parser.error("Supply --output or --check")
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
