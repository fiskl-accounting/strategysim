"""Matched sensitivity cases for the SupportDesk sales pilot."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from examples.profile import load
from examples.pilot import study


def run(output, markets=None):
    business = load(ROOT/"benchmarks/saas/helpdesk.json")
    design = load(ROOT/"scenarios/lifecycle.json")
    base = load(ROOT/"scenarios/strategy.json")
    policy = load(ROOT/"scenarios/pilot.json")
    if markets is not None:
        design["markets"] = markets
    output.mkdir(parents=True, exist_ok=False)
    for name in ("base", "slow", "six_months", "one_year", "higher_failure", "no_failure", "independent"):
        spec, rule = deepcopy(base), policy.copy()
        sales = spec["projects"]["sales"]
        if name == "slow":
            sales["effects"]["paid_accounts_per_rep"] = [4, 12]
        elif name == "six_months":
            rule["pilot_months"] = 6
        elif name == "one_year":
            spec["funded_months"] = 12
        elif name == "higher_failure":
            sales["success"] = .7
        elif name == "no_failure":
            sales["success"] = 1
        elif name == "independent":
            rule["independent_failure"] = True
        study(business, design, spec, rule, output/name)
        result = load(output/name/"findings.json")
        print(name, result["scaled"], [round(x["pilot_minus_immediate"]["mean"])
                                       for x in result["horizons"].values()], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markets", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output, args.markets)
