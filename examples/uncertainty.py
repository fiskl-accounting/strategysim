"""Run an offline, paired sensitivity study from one self-contained JSON file."""
import argparse
import csv
import json
import sys
from contextlib import nullcontext
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from examples import boardroom, integrity
from strategysim.__main__ import write
from strategysim.uncertainty import simulate, validate


def run(design, out, workers=1, *, machine=False):
    if not 1 <= workers <= 64:
        raise ValueError("Choose 1–64 workers")
    validate(design)
    out.mkdir(parents=True, exist_ok=False)
    boardroom.dump(out/"design.json", design)
    indices = range(design["markets"])
    job = partial(simulate, design, include_years=True)
    data = []
    executor = ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    with executor as pool, (out/"yearly.csv").open("w", newline="", encoding="utf-8") as stream:
        batch = pool.map(job, indices, chunksize=5) if pool else map(job, indices)
        writer = None
        for params, rows, years in batch:
            if writer is None:
                writer = csv.DictWriter(stream, fieldnames=list(years[0]))
                writer.writeheader()
            writer.writerows(years)
            data.append((params, rows))
    write(out/"draws.csv", [d for d, _ in data])
    results = []
    for _, rows in data:
        control = next(r for r in rows if r["plan"] == design["baseline"])
        candidates = [r for r in rows if r is not control]
        integrity.rank(candidates)
        for r in rows:
            r["increment"] = r["value"]-control["value"]
            r["control_survived"] = control["survived"]
            r["rank"] = r.get("rank", 0)
            r["joint"] = r.get("joint", False)
        results.extend(rows)
    write(out/"results.csv", results)
    report(out, design, data, machine)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true", help="Validate and preview without running markets")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--markets", type=int)
    parser.add_argument("--legacy-stream", action="store_true")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable validation or results")
    args = parser.parse_args()
    try:
        design = boardroom.read(args.design)
        if args.markets is not None:
            design["markets"] = args.markets
        if args.legacy_stream:
            design["legacy_stream"] = True
        if args.check:
            validate(design)
            count = len(design["model"]["plans"])
            if args.json:
                print(json.dumps(dict(valid=True, markets=design["markets"], plans=count,
                                      simulations=count*design["markets"])))
                return
            print(f"{design['markets']} markets × {count} plans = {count*design['markets']} simulations")
            print(f"Control {design['baseline']}, {len(design['inputs'])} inputs, "
                  f"legacy stream {design['legacy_stream']}")
            return
        if args.output is None:
            parser.error("Supply --output or --check")
        run(design, args.output, args.workers, machine=args.json)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        if args.json:
            print(json.dumps(dict(error=str(exc), valid=False)), file=sys.stderr)
            raise SystemExit(2) from exc
        parser.error(str(exc))


def report(out, design, data, machine):
    from examples.sensitivity_report import summarise
    summarise(out, design, data)
    files = ["design.json", "draws.csv", "results.csv", "summary.csv", "sensitivity.csv", "report.md"]
    files.extend(["yearly.csv", "pairs.csv", "findings.json"])
    boardroom.dump(out/"manifest.json", integrity.manifest(boardroom.ROOT, out, files))
    with ZipFile(out/"research.zip", "x", ZIP_DEFLATED) as z:
        for name in files + ["manifest.json"]:
            z.write(out/name, name)
    print((out/("findings.json" if machine else "report.md")).read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
