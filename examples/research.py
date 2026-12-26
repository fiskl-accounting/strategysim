"""Offline paired business experiments from a StrategySim checkout."""
import argparse
import json
import platform
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from statistics import mean
from zipfile import ZipFile, ZIP_DEFLATED

from examples.holdout import compare, ROOT
from strategysim import __version__
from strategysim.__main__ import write
from strategysim.distribution import Deal
from strategysim.growth import Limits
from strategysim.season import Market, controls

# Change one decision at a time. Both sides have the same Q1 upgrade.
TEMPLATES = {
    "acquisition": ("adaptive_upgrade_booked", "hybrid_upgrade_booked",
                    "Switch channels quarterly versus a fixed 50/50 split"),
    "direct": ("adaptive_upgrade_booked", "direct_upgrade_booked",
               "Switch channels quarterly versus direct only"),
    "firms": ("adaptive_upgrade_booked", "accountant_upgrade_booked",
              "Switch channels quarterly versus accounting firms only"),
    "onboarding": ("adaptive_upgrade_booked", "adaptive_upgrade_none",
                   "Book migration help versus no help, both switching channels"),
    "seasonal": ("adaptive_upgrade_booked", "adaptive_upgrade_seasonal",
                 "Book migration help versus covering every blackout month"),
}
DEFAULTS = dict(markets=100, start=20001, delegation=1.0, assisted_slots=60,
                monthly_fee=6000, budget=200000)
BOUNDS = dict(markets=(2, 5000), start=(1, 10**9), delegation=(0, 1),
              assisted_slots=(1, 10000), monthly_fee=(0, 10**8), budget=(30000, 10**10))


def validate(config):
    if not isinstance(config, dict) or set(config) != set(DEFAULTS) | {"template"}:
        raise ValueError("Expected exactly template and " + ", ".join(DEFAULTS))
    if config["template"] not in tuple(TEMPLATES):
        raise ValueError("Unknown template. Run capabilities for choices.")
    for key, (low, high) in BOUNDS.items():
        value = config[key]
        types = (float, int) if key == "delegation" else (int,)
        if type(value) not in types or not low <= value <= high:
            raise ValueError(f"{key} must be {'numeric' if key == 'delegation' else 'an integer'} in [{low}, {high}]")


def report(config, summary, outcomes):
    a, b, label = TEMPLATES[config["template"]]
    n = config["markets"]
    delta = summary["mean_delta"]
    slots = config["assisted_slots"]
    rows = []
    for name, result in outcomes.items():
        rows.append(f"| {name} | ${result['value_score']:,.0f} | ${result['contribution']:,.0f} "
                    f"| ${result['mrr']:,.0f} | {result['insolvent']} |")
    direction = "higher" if delta > 0 else "lower"
    finding = (f"The first strategy scored ${abs(delta):,.0f} {direction} on average."
               if abs(delta) >= .5 else "The mean scores were within one dollar.")
    return f"""# {label}

{finding} It won {summary['wins']} of {n} matched markets, lost {summary['losses']}
and tied {summary['ties']}. These are illustrative simulations in USD.

| Strategy | Mean score | Mean cash contribution | Mean final monthly revenue | Insolvent runs |
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

## How much did outcomes vary?

First strategy minus second, paired within each market. Median score change
{summary['median_delta']:+,.0f} USD. The 10th and 90th percentiles were
{summary['p10']:+,.0f} and {summary['p90']:+,.0f} USD. These describe market variation.
Mean contribution changed by {summary['contribution_delta']:+,.0f} USD and discounted
future income by {summary['terminal_value_delta']:+,.0f} USD. Insolvencies retain
their early-stop scores. Differences below half a cent count as ties.

## What was assumed?

Both plans start with ${config['budget']:,}, spend up to $12,000/month on acquisition
and buy the same $30,000 platform upgrade in Q1. Score combines 36 months of net
cash contribution with 12 more months of runoff discounted at 1% monthly.
Switching chooses direct sales if more than 360 managed clients wait or expected
cost per managed client including migration meets or exceeds direct cost.
Quarterly prices, uptake and delays vary. The rule sees current terms exactly.

Firms pause migrations in December and January. Booked cover costs
${config['monthly_fee']:,} in each of those months opening with at least {slots}
managed clients waiting. Delegation of {config['delegation']:.1%} allows up to
{slots * config['delegation']:g} assisted migrations per staffed month.
Queue size stands in for actual bookings. Verify authorisations and acquisition
costs before committing funds. This exercise does not predict real company revenue.

StrategySim {__version__} · seeds {config['start']}–{config['start']+n-1} ·
{a} vs {b}. See experiment.json, manifest.json, summary.json and markets.csv.
"""


def run(config, output):
    validate(config)
    a, b, _ = TEMPLATES[config["template"]]
    deal = Deal(**json.loads((ROOT / "scenarios/distribution.json").read_text()))
    limits = Limits(**(json.loads((ROOT / "scenarios/growth.json").read_text()) |
                       {"budget": config["budget"]}))
    settings = {k: config[k] for k in ("delegation", "assisted_slots", "monthly_fee")}
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for seed in range(config["start"], config["start"] + config["markets"]):
        results = controls(deal, limits, Market(seed, **settings), include=(a, b))
        rows.append({r["strategy"]: dict(seed=seed, **r) for r in results})
    summary = compare(rows, a, b)
    outcomes = {}
    for name in (a, b):
        outcomes[name] = dict(insolvent=sum(not row[name]["solvent"] for row in rows),
                              **{k: mean(row[name][k] for row in rows)
                                 for k in ("value_score", "contribution", "mrr")})
    files = [*sorted((ROOT / "strategysim").glob("*.py")), Path(__file__).resolve(),
             ROOT / "examples/holdout.py"]
    manifest = dict(version=__version__, python=platform.python_version(), deal=asdict(deal),
                    limits=asdict(limits), first_market=asdict(Market(config["start"], **settings)),
                    source_sha256={str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest()
                                   for p in files})
    for name, data in (("experiment", config), ("manifest", manifest),
                       ("summary", dict(paired=summary, outcomes=outcomes))):
        (output / f"{name}.json").write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
    write(output / "markets.csv", [row[k] for row in rows for k in (a, b)])
    (output / "report.md").write_text(report(config, summary, outcomes), encoding="utf-8")
    with ZipFile(output / "research.zip", "x", ZIP_DEFLATED) as archive:
        for filename in ("report.md", "experiment.json", "manifest.json", "markets.csv", "summary.json"):
            archive.write(output / filename, filename)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("capabilities")
    sub.add_parser("template").add_argument("name", choices=TEMPLATES)
    sub.add_parser("validate").add_argument("file", type=Path)
    execute = sub.add_parser("run")
    execute.add_argument("file", type=Path)
    execute.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "capabilities":
            data = dict(version=__version__, templates=TEMPLATES, defaults=DEFAULTS,
                        bounds=BOUNDS, credentials=False, units="USD", months=36)
        elif args.action == "template":
            data = dict(template=args.name, **DEFAULTS)
        else:
            config = json.loads(args.file.read_text(encoding="utf-8"))
            validate(config)
            data = {"valid": True}
            if args.action == "run":
                data = dict(paired=run(config, args.output), report=str(args.output/"report.md"),
                            package=str(args.output/"research.zip"))
        print(json.dumps(data, indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
