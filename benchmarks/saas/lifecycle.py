"""Replay the four public SupportDesk lifecycle cases."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from examples.lifecycle import study
from examples.profile import load


def run(output, markets):
    profile = load(ROOT/"benchmarks/saas/helpdesk.json")
    design = load(ROOT/"scenarios/lifecycle.json")
    if markets is not None:
        design["markets"] = markets
    output.mkdir(parents=True, exist_ok=False)
    for name in ("main", "smaller", "static", "small_static"):
        case = design.copy()
        if name in ("smaller", "small_static"):
            case["levels"] = [3,5,8,10,20,22,32]
        if name in ("static", "small_static"):
            case.update(upgrade=0, downgrade=0,
                        ranges={k:v for k,v in design["ranges"].items() if k not in ("upgrade","downgrade")})
        study(profile, case, output/name)
        results = load(output/name/"findings.json")
        for month, row in results["horizons"].items():
            c = row["comparison"]
            print(f"{name:14} month {month} expansion minus acquisition USD {c['mean_delta']:+,.0f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markets", type=int)
    args = parser.parse_args()
    run(args.output, args.markets)
