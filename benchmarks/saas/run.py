"""Run the public synthetic suite from a checkout or an installed package."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
if __package__ is None and (ROOT.parents[1]/"strategysim").is_dir():
    sys.path.insert(0, str(ROOT.parents[1]))

from examples.profile import initialise, load, review
from examples.investment import study


def run(output, count):
    pinned = load(ROOT/"expected.json")
    if count < 2:
        raise ValueError("Use at least two markets")
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for case, reference in pinned.items():
        folder = output/case
        initialise(folder, None, "2026-06-30", "2026-12-27", preset=load(ROOT/(case+".json")))
        review(folder, "small", folder/"review")
        inputs = load(folder/"review/customers.json") | dict(markets=count)
        study(load(folder/"review/investment.json"), inputs, folder/"study")
        result = load(folder/"study/findings.json")
        first = result["horizons"]["12"]
        gains = {r["plan"]: r["mean_gain"] for r in first["summary"]}
        if count == 12 and (gains.keys() != reference.keys() or
                            any(abs(gains[k]-v) > .005 for k, v in reference.items())):
            raise ValueError(f"Reference mismatch for {case}")
        results[case] = result
        h = first["head_to_head"]
        print(f"{case:12} {h['plan']} minus {h['comparator']} USD {h['mean_delta']:+,.0f}", flush=True)
    (output/"suite.json").write_text(json.dumps(results, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--markets", type=int, default=12)
    args = parser.parse_args()
    run(args.output, args.markets)
