"""Check a matched study against an independent wide-format reference CSV."""
import argparse
import csv
import json
from math import isfinite
from pathlib import Path


def indexed(path, keys):
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"Empty or duplicate headers in {path}")
        for row in reader:
            key = tuple(row[k] for k in keys)
            if key in rows:
                raise ValueError(f"Duplicate row {key}")
            rows[key] = row
    return rows


def compare(out, reference):
    design = json.loads((out/"design.json").read_text(encoding="utf-8"))
    draws = indexed(out/"draws.csv", ["seed"])
    results = indexed(out/"results.csv", ["seed", "plan"])
    expected = indexed(reference, ["seed"])
    baseline = design["baseline"]
    plans = design["model"]["plans"]
    if len(expected) != design["markets"] or expected.keys() != draws.keys():
        raise ValueError("Expected identical market seeds")
    if len(results) != len(expected)*len(plans):
        raise ValueError("Missing or unexpected results")
    count = 0
    worst = 0
    for (seed,), row in expected.items():
        for item in design["inputs"]:
            name = item["name"]
            if abs(float(draws[seed,][name])-float(row[name])) <= 1e-12:
                continue
            raise ValueError(f"Input mismatch at {seed} {name}")
        for plan in plans:
            result = results[seed, plan]
            if plan == baseline:
                actual, target = result["value"], row[baseline+"_value"]
            else:
                actual, target = result["increment"], row[plan]
                if result["released12"] != row["rel12_"+plan]:
                    raise ValueError(f"Release mismatch at {seed} {plan}")
            delta = abs(float(actual)-float(target))
            if not isfinite(delta) or delta > .005:
                raise ValueError(f"Value mismatch at {seed} {plan} ({actual} vs {target})")
            worst = max(worst, delta)
            count += 1
    return dict(markets=len(expected), inputs=len(design["inputs"])*len(expected),
                values=count, release_counts=count-len(expected), maximum_error_usd=worst)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("study", type=Path)
    cli.add_argument("reference", type=Path)
    args = cli.parse_args()
    try:
        print(json.dumps(compare(args.study, args.reference), indent=2))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
