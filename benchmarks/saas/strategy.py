"""Matched SupportDesk stress tests. All other inputs stay the same."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from examples.profile import load
from examples.strategy import study


def run(output, markets=None):
    business = load(ROOT/"benchmarks/saas/helpdesk.json")
    design = load(ROOT/"scenarios/lifecycle.json")
    base = load(ROOT/"scenarios/strategy.json")
    if markets is not None:
        design["markets"] = markets
    output.mkdir(parents=True, exist_ok=False)
    for name in ("annual","one_year","free_ai","slow_sales","steady_intake"):
        spec = deepcopy(base)
        if name == "one_year":
            spec["funded_months"] = 12
        if name == "steady_intake":
            spec["baseline_monthly_payers"] = 60
        if name == "free_ai":
            spec["projects"]["assistant"]["effects"]["fee_per_unit"] = 0
        if name == "slow_sales":
            spec["projects"]["sales"]["effects"]["paid_accounts_per_rep"] = [4,12]
        study(business, design, spec, output/name)
        result = load(output/name/"findings.json")
        for h, data in result["horizons"].items():
            print(name,h,{k:round(v["gain"]) for k,v in data["summary"].items()},flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markets",type=int)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    run(args.output,args.markets)
