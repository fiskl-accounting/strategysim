"""Local evidence workspace for customer and engineering investment studies."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path

from examples.investment import check, study
from strategysim.business import PROJECT, active_ranges, prepare, routes, setup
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


def initialise(folder, name, training_end, as_of, *, preset=None):
    if preset is not None and not isinstance(preset, dict):
        raise ValueError("Business preset must be a JSON object")
    raw = dict(preset or {})
    changes = {k: raw.pop(k, {}) for k in ("deal", "funnel", "ranges")}
    raw.setdefault("channels", ["direct", "partner"])
    if name:
        raw["name"] = name
    if not raw.get("name"):
        raise ValueError("Supply --name or a named business preset")
    business = setup(**raw)
    if business["pricing"] != "flat" and {"monthly_price", "partner_list_price"} & changes["deal"].keys():
        raise ValueError("Set list rates inside pricing for non-flat models")
    design = load(ROOT/"scenarios/customers.json")
    prepare(design, business)
    for section, overrides in changes.items():
        for key, value in overrides.items():
            if key not in design[section] and section != "ranges":
                raise ValueError(f"Unknown {section} field {key}")
            design[section][key] = value
            if section != "ranges" and key not in changes["ranges"]:
                design["ranges"].pop(key, None)
    if set(routes(design)) != set(business["channels"]):
        raise ValueError("Volume overrides conflict with enabled channels")
    design["ranges"] = active_ranges(design)
    design["business"] = business.copy()
    del design["business"]["channels"]
    spec = load(ROOT/"scenarios/investment.json")
    check(spec, design)
    folder = private_path(folder)
    profile = dict(name=business["name"], terms=business["terms"], pricing=business["pricing"],
                   min_exposure=20, training_end=training_end, as_of=as_of,
                   min_months=2, metric_tolerances={}, tolerances={"rate": .05, "fraction": .05, "USD": 5},
                   tolerance_status="proposed", assumption_status="unverified")
    settings(profile)
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    dump(folder/"profile.json", profile)
    dump(folder/"investment.json", spec)
    dump(folder/"customers.json", design)
    dump(folder/"engineering.json", {"estimates": []})
    with (folder/"observations.csv").open("x", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(HEADER)
    with (folder/"requirements.csv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["channel","metric","target","unit","exposure"])
        for c in routes(design):
            for metric, (scope, section, key, unit, denom) in FIELDS.items():
                if metric == "price" and business["pricing"] != "flat":
                    continue
                if scope in ("both",c):
                    terms = business["terms"]
                    text = denom.replace("ledgers", terms["customers"]).replace("ledger", "customer")
                    text = text.replace("firms", terms["partner"]).replace("firm months", "partner months")
                    text = text.replace("practice ", "").replace("attempted customer migrations", "onboarding attempts")
                    writer.writerow([c,metric,section+"."+key.format(channel=c),unit,text])


def review(folder, segment, output):
    folder, output = private_path(folder), private_path(output)
    profile = load(folder/"profile.json")
    results = assess(profile, folder/"observations.csv")
    if profile.get("pricing", "flat") != "flat" and any(r["metric"] == "price" for r in results):
        raise ValueError("Aggregate price cannot calibrate a rate card. Set unit rates and mix in profile.json")
    approved = profile["tolerance_status"] == "approved"
    design, applied = apply_results(load(folder/"customers.json"), results if approved else [], segment)
    business = setup(profile["name"], routes(design), profile.get("terms"), profile.get("pricing", "flat"))
    channels = business["channels"]
    if any(r["channel"] not in channels for r in results):
        raise ValueError("Observations include a disabled channel")
    design["ranges"] = active_ranges(design)
    spec = load(folder/"investment.json")
    estimates = load(folder/"engineering.json")["estimates"]
    seen = set()
    for item in estimates:
        if set(item) != {"project", "source", "as_of", "proof", "build"}:
            raise ValueError("Unexpected engineering estimate fields")
        name = item["project"]
        if (name not in {PROJECT[c] for c in channels} or name in seen or not item["source"].strip()
                or date.fromisoformat(item["as_of"]) > date.fromisoformat(profile["as_of"])):
            raise ValueError("Invalid engineering estimate")
        seen.add(name)
        spec["projects"][name].update(proof=item["proof"], build=item["build"])
    check(spec, design)
    targets = {section+"."+key.format(channel=c) for scope,section,key,_,_ in FIELDS.values()
               for c in channels if scope in ("both",c)}
    if business["pricing"] != "flat":
        targets.discard("deal.monthly_price")
    if results and not any(r["segment"] == segment for r in results):
        raise ValueError("Unknown segment")
    if profile["tolerance_status"] not in ("proposed", "approved"):
        raise ValueError("Expected proposed or approved tolerances")
    state = "partial" if applied else "unverified"
    summary = dict(engineering_estimates=estimates, segment=segment, status=state, profile=profile, applied=applied,
                   unchanged_targets=sorted(targets-set(applied)), results=results)
    design["business"] = dict(name=business["name"], terms=business["terms"], pricing=business["pricing"],
                              applied=len(applied), targets=len(targets))
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    dump(output/"audit.json", summary)
    dump(output/"customers.json", design)
    dump(output/"investment.json", spec)
    report = [f"# {business['name']} calibration review", "",
              f"{len(applied)} of {len(targets)} customer inputs applied for {segment}.",
              f"Tolerance status is {profile['tolerance_status']}. Proposed limits are diagnostic only.",
              f"{len(estimates)} project estimates supplied separately from customer observations.",
              "Other inputs remain assumptions. Holdout checks evaluate individual rates and unit costs.",
              "These checks do not validate project effects or overall business forecasts.", "",
              "| Segment | Channel | Metric | Unit | Estimate | Holdout error | Status |",
              "|---|---|---|---|---:|---:|---|"]
    for row in results:
        values = ["—" if row[k] is None else f"{row[k]:.4f}" for k in ("estimate","holdout_error")]
        report.append("| "+" | ".join([business["terms"][row[k]] if k=="channel" else row[k] for k in ("segment","channel","metric","unit")]
                                      +values+[row["status"]])+" |")
    (output/"review.md").write_text("\n".join(report)+"\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("init")
    create.add_argument("folder", type=Path)
    create.add_argument("--name")
    create.add_argument("--business", type=Path)
    create.add_argument("--channels", nargs="+", choices=("direct", "partner"))
    create.add_argument("--training-end", required=True)
    create.add_argument("--as-of", default=date.today().isoformat())
    run = actions.add_parser("review")
    run.add_argument("folder", type=Path)
    run.add_argument("--segment", required=True)
    run.add_argument("--output", type=Path, required=True)
    simulate = actions.add_parser("run")
    simulate.add_argument("folder", type=Path)
    simulate.add_argument("--segment", required=True)
    simulate.add_argument("--output", type=Path, required=True)
    simulate.add_argument("--markets", type=int)
    args = parser.parse_args()
    try:
        if args.action == "init":
            preset = load(args.business) if args.business else {}
            if args.channels:
                preset["channels"] = args.channels
            initialise(args.folder, args.name, args.training_end, args.as_of, preset=preset)
            print("Created unverified private assumptions and aggregate templates")
        else:
            if args.action == "run":
                if args.markets is not None and args.markets < 2:
                    raise ValueError("Use at least two markets")
                output = private_path(args.output)
                output.mkdir(parents=True, exist_ok=False, mode=0o700)
                inputs = output/"review"
                review(args.folder, args.segment, inputs)
                design = load(inputs/"customers.json")
                if args.markets is not None:
                    design["markets"] = args.markets
                print(study(load(inputs/"investment.json"), design, output/"study"))
                return
            result = review(args.folder, args.segment, args.output)
            print(f"{len(result['applied'])} inputs applied. Review audit.json before simulation.")
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
