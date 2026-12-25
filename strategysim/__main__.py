"""Run a competitive subscription market and export the monthly ledgers."""
import argparse
import csv
import json
import subprocess
from hashlib import sha256
from pathlib import Path

from . import __version__
from .quarterly import Quarterly, command_model, scripted
from .engine import Engine, Scenario
from .policies import POLICIES, decide, resolve


def write(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        if fields:
            writer.writeheader()
            writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--months", type=int, default=36)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--policy", action="append", default=[], metavar="COMPANY=POLICY",
                        help="Repeat for multiple firms. Options include " + ", ".join(POLICIES) + ", focus:CAPABILITY")
    parser.add_argument("--intervention", choices=POLICIES, default="baseline")
    parser.add_argument("--company")
    parser.add_argument("--quarterly", action="store_true", help="Use adaptive CEOs by default")
    parser.add_argument("--ceo", action="append", default=[], metavar="COMPANY=adaptive|steady|model")
    parser.add_argument("--model-command", help="Trusted executable reading a prompt on stdin")
    parser.add_argument("--replay", type=Path, help="Replay quarterly plans from decisions.json")
    args = parser.parse_args()
    if args.months < 1:
        parser.error("--months must be positive")
    try:
        source = args.scenario.read_bytes()
        data = json.loads(source)
        configured = data.pop("policies", {})
        engine = Engine(Scenario.from_dict(data), args.seed)
        if not isinstance(configured, dict):
            raise ValueError("policies must map company ids to policy names")
        quarterly = None
        if args.quarterly or args.ceo or args.replay or args.model_command:
            if configured or args.policy or args.company or args.intervention != "baseline":
                raise ValueError("Monthly policies cannot be combined with quarterly CEOs")
            if args.replay and (args.ceo or args.model_command):
                raise ValueError("Replay cannot be combined with live CEOs")
            names = dict.fromkeys(engine.companies, "replay" if args.replay else "adaptive")
            choices = {"adaptive": scripted, "steady": lambda v: scripted(v, adaptive=False)}
            if args.model_command:
                choices["model"] = command_model(args.model_command)
            for pair in args.ceo:
                company, name = pair.split("=", 1)
                if company not in names or name not in choices:
                    raise ValueError("Unknown CEO or company. Model CEOs require --model-command")
                names[company] = name
            if args.model_command and "model" not in names.values():
                raise ValueError("Assign at least one --ceo COMPANY=model with --model-command")
            replay = None
            if args.replay:
                replay = json.loads(args.replay.read_text(encoding="utf-8"))
                if not isinstance(replay, list) or len(replay) != (args.months + 2) // 3:
                    raise ValueError("Expected one decision record per quarter")
            ceos = {i: choices[n] for i, n in names.items()} if replay is None else {}
            quarterly = Quarterly(engine, ceos, replay)
        else:
            names = dict.fromkeys(engine.companies, "baseline")
            names.update(configured)
            if args.company:
                names[args.company] = args.intervention
            elif args.intervention != "baseline":
                parser.error("--intervention requires --company")
            for pair in args.policy:
                company, name = pair.split("=", 1)
                names[company] = name
            if set(names) != set(engine.companies):
                raise ValueError(f"Unknown companies: {sorted(set(names)-set(engine.companies))}")
            assignments = {key: resolve(name, engine.scenario.capability_names) for key, name in names.items()}
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(f"Invalid scenario or policy assignment: {exc}")

    companies = engine.opening_rows()
    markets, flows = [], []
    products, segments = engine.product_rows()
    for _ in range(args.months):
        try:
            decisions = quarterly.decide() if quarterly else decide(engine, assignments)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            parser.error(f"Month {engine.month + 1} decision failed: {exc}")
        rows, market, movements = engine.step(decisions)
        product, segment = engine.product_rows(decisions)
        products.extend(product)
        segments.extend(segment)
        companies.extend(rows)
        markets.extend(market)
        flows.extend(movements)

    args.output.mkdir(parents=True, exist_ok=True)
    write(args.output / "company_months.csv", companies)
    write(args.output / "market_months.csv", markets)
    write(args.output / "customer_flows.csv", flows)
    if products:
        write(args.output / "capability_months.csv", products)
        write(args.output / "segment_months.csv", segments)
    manifest = dict(scenario=engine.scenario.name, scenario_sha256=sha256(source).hexdigest(),
                    months=args.months, seed=args.seed, policies=names,
                    mode="expected_value", version=__version__)
    if quarterly:
        manifest["cadence"] = "quarterly"
        (args.output / "decisions.json").write_text(json.dumps(quarterly.log, indent=2), encoding="utf-8")
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for row in engine.opening_rows():
        print(f'{row["name"]:24s} cash={row["cash"]:12,.0f} MRR={row["mrr"]:12,.0f} '
              f'customers={row["customers"]:12,.1f} active={row["active"]}')


if __name__ == "__main__":
    main()
