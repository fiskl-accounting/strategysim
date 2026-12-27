"""Compare immediate hiring with a precommitted sales pilot."""
import argparse
import json
from pathlib import Path
from statistics import mean, quantiles
from zipfile import ZipFile, ZIP_DEFLATED

from examples.integrity import paired_interval
from examples.strategy import summarise
from strategysim import __version__, pilot
from strategysim.__main__ import write


def contrast(values, minimum):
    return dict(mean=mean(values), wins=sum(x>1e-6 for x in values),
                ties=sum(abs(x)<=1e-6 for x in values),
                p10=quantiles(values, n=10, method="inclusive")[0],
                **paired_interval(values, minimum, False))


def study(profile, design, spec, rule, out):
    prices = pilot.validate(profile, design, spec, rule)
    n = design["markets"]
    horizons = sorted({12, design["months"]})
    results = dict(version=__version__, synthetic=True, markets=n, horizons={})
    records, observations, monthly = [], [], []
    values = {h:[] for h in horizons}
    intervals = {}
    for i in range(n):
        data, paths = pilot.simulate(profile, design, spec, rule, prices, i)
        k = data["observed"]
        if k not in intervals:
            intervals[k] = pilot.rate_interval(k, data["exposure"])
        data["rate_low"], data["rate_high"] = intervals[k]
        observations.append(data)
        if not i:
            monthly.extend(r for rows in paths.values() for r in rows)
        for h in horizons:
            case = {}
            for name, rows in paths.items():
                summary = summarise(rows, paths["hold"], h)
                records.append(dict(seed=data["seed"], horizon=h, plan=name, **summary))
                case[name] = summary["gain"]
            values[h].append(case)
    results["scaled"] = sum(d["scale"] for d in observations)
    results["exposure"] = observations[0]["exposure"]
    lines = [f"# {profile['name']} hiring pilot", "",
             f"{n:,} matched synthetic markets. Scale in {results['scaled']:,} after "
             f"{rule['pilot_months']} months at {rule['minimum_monthly_payers']} or more "
             f"paid signups per full rep-month ({results['exposure']:.3f} exposure).",
             f"Research costs USD {rule['research_cost']:,}. Exit costs USD {rule['exit_cost']:,}. "
             f"Funding ends after {spec['funded_months']} months.", ""]
    for h, cases in values.items():
        minimum = design["materiality"]
        def compare(a, b, adjustment=0):
            return contrast([r[a]-r[b]+adjustment for r in cases], minimum)
        arms = {a:compare(a, "hold") for a in cases[0]}
        blind = max(("delayed", "stop"), key=lambda a:arms[a]["mean"])
        fee = rule["research_cost"]
        results["horizons"][h] = result = dict(
            arms=arms, pilot_minus_immediate=compare("pilot", "immediate"),
            blind=blind, gross_signal=compare("pilot", blind, fee),
            net_signal=compare("pilot", blind), staging=compare("delayed", "immediate"),
            acting=compare("pilot", "delayed", fee))
        lines.extend([f"## Month {h}", "", "| Plan | Mean gain vs hold USD | P10 USD |",
                      "|---|---:|---:|"])
        for name, arm in arms.items():
            lines.append(f"| {name} | {arm['mean']:+,.0f} | {arm['p10']:+,.0f} |")
        delta = result["pilot_minus_immediate"]
        lines.extend(["", f"Pilot minus immediate USD {delta['mean']:+,.0f}, approximate paired 95% "
                      f"interval [{delta['ci_low']:+,.0f}, {delta['ci_high']:+,.0f}]. "
                      f"{delta['verdict']}. Pilot wins {delta['wins']:,}, ties {delta['ties']:,}.",
                      f"Delay alone USD {result['staging']['mean']:+,.0f}, acting on evidence vs "
                      f"always expanding USD {result['acting']['mean']:+,.0f}, less research fees.",
                      f"Against the stronger average fixed staged policy ({blind}), the rule adds "
                      f"USD {result['gross_signal']['mean']:+,.0f} before research and "
                      f"USD {result['net_signal']['mean']:+,.0f} after research.", ""])
    lines.extend(["Gains are cumulative contribution. P10 is the tenth percentile. Hold adds no hires. "
                  "Delayed always hires the second rep after the pilot. Stop always releases the first. "
                  "Only the pilot pays for measurement. Both reps share one persistent market productivity.",
                  "Intervals for mean differences measure simulation noise. Observations include exact "
                  "Poisson rate intervals and hidden rates for audit only. The rule uses the point estimate. "
                  "Signal value is specific to this rule and the selected fixed comparator is exploratory."])
    if rule.get("independent_failure"):
        lines.append("Execution failure is independent across reps in this run.")
    report = "\n".join(lines)+"\n"
    out.mkdir(parents=True, exist_ok=False)
    for name, obj in (("business",profile), ("lifecycle",design), ("strategy",spec),
                      ("pilot",rule), ("findings",results)):
        (out/f"{name}.json").write_text(json.dumps(obj, indent=2, allow_nan=False), encoding="utf-8")
    for name, rows in (("markets",records), ("observations",observations), ("first_market",monthly)):
        write(out/f"{name}.csv", rows)
    (out/"report.md").write_text(report, encoding="utf-8")
    with ZipFile(out/"research.zip", "x", ZIP_DEFLATED) as archive:
        for f in sorted(out.iterdir()):
            if f.suffix in (".json", ".csv", ".md"):
                archive.write(f, f.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("business", "lifecycle", "strategy", "pilot"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--markets", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        inputs = [json.loads(f.read_text(encoding="utf-8")) for f in
                  (args.business, args.lifecycle, args.strategy, args.pilot)]
        if args.markets is not None:
            inputs[1]["markets"] = args.markets
        if args.check:
            pilot.validate(*inputs)
            print("Valid pilot")
        elif args.output:
            print(study(*inputs, args.output))
        else:
            parser.error("Supply --check or --output")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
