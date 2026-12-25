"""Run paired market experiments or export the expanded scenario as JSON."""
import argparse
import json
from pathlib import Path

from examples.compare_accounting import SCENARIO, run
from strategysim.engine import Scenario

# Synthetic assumptions keyed by the target buyer group.
COSTS = dict(freelancers=60, international_smes=480, accounting_firms=960,
             domestic_smes=360, startups=240)
FLOORS = dict(international_smes={"multicurrency": .75},
              accounting_firms={"collaboration": .75},
              domestic_smes={"tax": .65})
RATES = dict(freelancers=.005, international_smes=.01, domestic_smes=.02, startups=.01)


def scenario_data(*, referrals=True, barriers=True, eligibility=True):
    data = json.loads(SCENARIO.read_text(encoding="utf-8"))
    data["name"] = "Accounting software — synthetic channel experiment"
    for segment in data["segments"]:
        sid = segment["id"]
        if referrals and sid in RATES:
            segment.update(referral_source="accounting_firms",
                           referral_capability="collaboration", referrals_per_account=RATES[sid])
        if barriers:
            segment["switching_cost"] = COSTS[sid]
        if eligibility and sid in FLOORS:
            segment["minimum_capabilities"] = FLOORS[sid].copy()
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Write full scenario for the CLI")
    args = parser.parse_args()
    if args.export:
        args.export.parent.mkdir(parents=True, exist_ok=True)
        args.export.write_text(json.dumps(scenario_data(), indent=2) + "\n", encoding="utf-8")
    print("Synthetic Fiskl accounts at month 36 | seed 42")
    print(f"{'Rules':22} {'Balanced':>10} {'Collab':>10} {'Tax':>10} {'50/50':>10}")
    for label, options in [
        ("Original", dict(referrals=False, barriers=False, eligibility=False)),
        ("All", {}),
        ("Without referrals", dict(referrals=False)),
        ("Without migration cost", dict(barriers=False)),
        ("Without minimums", dict(eligibility=False)),
    ]:
        scenario = Scenario.from_dict(scenario_data(**options))
        policies = ["baseline", "focus:collaboration", "focus:tax", {"collaboration": .5, "tax": .5}]
        print(f"{label:22}", *(f"{run(scenario, 42, p)['total']:10.1f}" for p in policies))


if __name__ == "__main__":
    main()
