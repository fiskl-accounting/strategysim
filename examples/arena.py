"""Create identical synthetic accounting companies for the tournament CLI."""
import argparse
import json
from pathlib import Path

from copy import deepcopy
from examples.compare_channels import scenario_data


def arena(size=3):
    raw = scenario_data()
    raw["name"] = "Synthetic accounting tournament"
    template = raw["companies"][0]
    raw["companies"] = [dict(deepcopy(template), id=f"seat{i}", name=f"Seat {i}")
                        for i in range(1, size + 1)]
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seats", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seats < 2:
        parser.error("At least two seats required")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(arena(args.seats), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
