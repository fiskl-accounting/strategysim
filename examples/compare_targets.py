"""Join two paired targeting experiments, recomputing wins across the union."""
import argparse
import csv
from pathlib import Path

from examples.targeting import summarise
from strategysim.__main__ import write


def combine(paths):
    by_seed = {}
    expected = None
    for path in paths:
        with (path / "results.csv").open(newline="", encoding="utf-8") as f:
            data = list(csv.DictReader(f))
        seen = set()
        for r in data:
            for key, value in r.items():
                if key in ("survived", "best", "slowdown", "price_war"):
                    r[key] = value == "True"
                elif key == "seed":
                    r[key] = int(value)
                elif key != "strategy":
                    r[key] = float(value)
            seed, label = r["seed"], r["strategy"]
            r.pop("best")
            bucket = by_seed.setdefault(seed, {})
            if label in bucket and bucket[label] != r:
                raise ValueError("Mismatched control or repeated strategy")
            bucket[label] = r
            if label == "broad":
                seen.add(seed)
        if not seen or (expected is not None and seen != expected):
            raise ValueError("Seed sets differ")
        expected = seen
    labels = set(next(iter(by_seed.values())))
    for bucket in by_seed.values():
        if set(bucket) != labels or "broad" not in bucket:
            raise ValueError("Incomplete pairing")
        best = max(r["profit"] for r in bucket.values())
        for r in bucket.values():
            yield dict(r, best=r["profit"] == best)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="+", type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    rows = list(combine(args.folders))
    args.output.mkdir(parents=True, exist_ok=False)
    write(args.output / "summary.csv", summarise(rows))
    write(args.output / "results.csv", rows)
