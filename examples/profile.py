"""Local evidence workspace for customer and engineering investment studies."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path

from examples.investment import check
from strategysim.evidence import FIELDS, HEADER, apply_results, assess, settings

ROOT = Path(__file__).resolve().parents[1]


def dump(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def private_path(folder):
    path = folder.resolve()
    for parent in (path, *path.parents):
        if (parent/".git").exists():
            if not path.is_relative_to(parent/"private"):
                raise ValueError("Use private/ inside a checkout or a location outside Git")
            break
    return path


def initialise(folder, name, training_end, as_of):
    folder = private_path(folder)
    profile = dict(name=name, training_end=training_end, as_of=as_of,
                   min_months=2, metric_tolerances={}, tolerances={"rate": .05, "fraction": .05, "USD": 5},
                   tolerance_status="proposed", assumption_status="unverified")
    settings(profile)
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    dump(folder/"profile.json", profile)
    for stem in ("investment", "customers"):
        dump(folder/(stem+".json"), load(ROOT/"scenarios"/(stem+".json")))
    dump(folder/"engineering.json", {"estimates": []})
    with (folder/"observations.csv").open("x", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(HEADER)
    with (folder/"requirements.csv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["channel","metric","target","unit","exposure"])
        for c in ("direct", "partner"):
            for metric, (scope, section, key, unit, denom) in FIELDS.items():
                if scope in ("both",c):
                    writer.writerow([c,metric,section+"."+key.format(channel=c),unit,denom])


def review(folder, segment, output):
    folder, output = private_path(folder), private_path(output)
    profile = load(folder/"profile.json")
    results = assess(profile, folder/"observations.csv")
    approved = profile["tolerance_status"] == "approved"
    design, applied = apply_results(load(folder/"customers.json"), results if approved else [], segment)
    spec = load(folder/"investment.json")
    estimates = load(folder/"engineering.json")["estimates"]
    seen = set()
    for item in estimates:
        if set(item) != {"project", "source", "as_of", "proof", "build"}:
            raise ValueError("Unexpected engineering estimate fields")
        name = item["project"]
        if (name not in spec["projects"] or name in seen or not item["source"].strip()
                or date.fromisoformat(item["as_of"]) > date.fromisoformat(profile["as_of"])):
            raise ValueError("Invalid engineering estimate")
        seen.add(name)
        spec["projects"][name].update(proof=item["proof"], build=item["build"])
    check(spec, design)
    targets = {section+"."+key.format(channel=c) for scope,section,key,_,_ in FIELDS.values()
               for c in ("direct","partner") if scope in ("both",c)}
    if results and not any(r["segment"] == segment for r in results):
        raise ValueError("Unknown segment")
    if profile["tolerance_status"] not in ("proposed", "approved"):
        raise ValueError("Expected proposed or approved tolerances")
    state = "partial" if applied else "unverified"
    summary = dict(engineering_estimates=estimates, segment=segment, status=state, profile=profile, applied=applied,
                   unchanged_targets=sorted(targets-set(applied)), results=results)
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    dump(output/"audit.json", summary)
    dump(output/"customers.json", design)
    dump(output/"investment.json", spec)
    report = ["# Calibration review", "",
              f"{len(applied)} of {len(targets)} customer inputs applied for {segment}.",
              f"Tolerance status is {profile['tolerance_status']}. Proposed limits are diagnostic only.",
              f"{len(estimates)} project estimates supplied separately from customer observations.",
              "Other inputs remain assumptions. Holdout checks evaluate individual rates and unit costs.",
              "These checks do not validate project effects or overall business forecasts.", "",
              "| Segment | Channel | Metric | Unit | Estimate | Holdout error | Status |",
              "|---|---|---|---|---:|---:|---|"]
    for row in results:
        values = ["—" if row[k] is None else f"{row[k]:.4f}" for k in ("estimate","holdout_error")]
        report.append("| "+" | ".join([row[k] for k in ("segment","channel","metric","unit")]
                                      +values+[row["status"]])+" |")
    (output/"review.md").write_text("\n".join(report)+"\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("init")
    create.add_argument("folder", type=Path)
    create.add_argument("--name", required=True)
    create.add_argument("--training-end", required=True)
    create.add_argument("--as-of", default=date.today().isoformat())
    run = actions.add_parser("review")
    run.add_argument("folder", type=Path)
    run.add_argument("--segment", required=True)
    run.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "init":
            initialise(args.folder, args.name, args.training_end, args.as_of)
            print("Created unverified private assumptions and aggregate templates")
        else:
            result = review(args.folder, args.segment, args.output)
            print(f"{len(result['applied'])} inputs applied. Review audit.json before simulation.")
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
