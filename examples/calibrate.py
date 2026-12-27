"""Private, portable calibration workspace for StrategySim Studio."""
import argparse
import csv
import io
import json
import re
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from examples import studio
from strategysim import __version__

FIELDS = ["field", "value", "status", "source"]
MONTHS = ["month", "direct_mrr", "paying_direct", "opening_direct", "lost_direct",
          "ready_files", "authorised_files"]
QUESTIONS = {
    "budget": "How much starting cash is available in USD?",
    "monthly_sales_limit": "What is the monthly acquisition spending cap?",
    "monthly_price": "What is monthly revenue per paying direct client?",
    "direct_churn": "What share of opening direct accounts leave each month?",
    "delegation": "What fraction of ready files can firms authorise?",
    "blackout": "Which months have no practice onboarding capacity?",
    "monthly_fee": "What does a staffed month cost?",
    "assisted_slots": "How many migrations can a team handle per month?",
    "clients_per_firm": "How large is the typical practice?",
    "discount": "What discount applies to managed clients?",
    "onboarding_slots": "How many clients can the platform activate each month?",
    "firm_slots": "How many clients can practices migrate in a normal month?",
}


def dump(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


def entries(root):
    path = root / "journal.jsonl"
    if not path.is_file():
        raise ValueError("Initialise a workspace first")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def append(root, kind, **data):
    item = dict(time=datetime.now(timezone.utc).isoformat(), version=__version__, kind=kind, **data)
    with (root/"journal.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, allow_nan=False)+"\n")
    return item


def init(root, business):
    studio.label(business)
    root.mkdir(parents=True, exist_ok=False)
    p = studio.profile()
    p["business"] = business
    dump(root/"experiment.json", studio.EXAMPLE)
    dump(root/"ranges.json", {"delegation": [.25, .5, 1], "monthly_fee": [4000, 8000]})
    for name, fields in (("answers", FIELDS), ("monthly", MONTHS)):
        with (root/f"{name}.csv").open("x", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(fields)
    evidence = {k: dict(status="unknown", source="illustrative default") for k in p if k != "business"}
    append(root, "init", profile=p, evidence=evidence)
    return guide(root)


def current(root):
    last = next(r for r in reversed(entries(root)) if "profile" in r)
    return last["profile"], last["evidence"]


def guide(root):
    p, evidence = current(root)
    unknown = [k for k, v in evidence.items() if v["status"] == "unknown"]
    return dict(business=p["business"], question=studio.load(root/"experiment.json")["title"],
                questions=[text for key, text in QUESTIONS.items() if key in unknown][:3],
                import_warnings=[w for event in entries(root) for w in event.get("warnings", [])],
                unknown=unknown, profile=p, evidence=evidence)


def monthly(rows):
    seen = set()
    for r in rows:
        m = r["month"]
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", m) or m in seen:
            raise ValueError("Expected distinct YYYY-MM periods")
        seen.add(m)
        for key in MONTHS[1:]:
            v = float(r[key]) if key == "direct_mrr" else int(r[key])
            studio.number(v, 0, 10**12)
            r[key] = v
        if (r["lost_direct"] > r["opening_direct"] or r["authorised_files"] > r["ready_files"]
                or (not r["paying_direct"] and r["direct_mrr"])):
            raise ValueError("Inconsistent monthly counts")
    changes = {}
    for k, num, den in (("monthly_price", "direct_mrr", "paying_direct"),
                        ("direct_churn", "lost_direct", "opening_direct"),
                        ("delegation", "authorised_files", "ready_files")):
        total = sum(r[den] for r in rows)
        if total:
            value = sum(r[num] for r in rows)/total
            changes[k] = (value, "observed", f"{num}/{den} over {len(rows)} months, n={total}")
    return changes


def ingest(root, path, replace=False):
    p, evidence = current(root)
    warnings = []
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    rows = list(reader)
    if not rows or any(None in r or None in r.values() for r in rows):
        raise ValueError("Empty or malformed CSV")
    changes = {}
    if reader.fieldnames == MONTHS:
        changes = monthly(rows)
        ordered = sorted(rows, key=lambda r: r["month"])
        for first, second in zip(ordered, ordered[1:]):
            y, m = map(int, first["month"].split("-"))
            following = f"{y + m//12:04d}-{m%12+1:02d}"
            if second["month"] == following and first["paying_direct"] != second["opening_direct"]:
                warnings.append(f"Check {following} opening direct accounts against prior closing count")
    elif reader.fieldnames == FIELDS:
        for row in rows:
            k, value, status, source = (row[f].strip() for f in FIELDS)
            if k not in evidence or k in changes or status not in ("estimated", "observed", "unknown"):
                raise ValueError("Unsupported or repeated field or invalid status")
            studio.label(source)
            changes[k] = (json.loads(value), status, source)
    else:
        raise ValueError("Use exactly the answers.csv or monthly.csv header. No identifiers.")
    if not changes:
        raise ValueError("No usable measurements")
    for k, (value, status, source) in changes.items():
        if "digest" in evidence[k] and not replace:
            raise ValueError(f"Existing evidence for {k}. Review before using --replace")
        p[k] = value
        evidence[k] = dict(status=status, source=source, digest=sha256(raw).hexdigest())
    studio.validate(p, studio.load(root/"experiment.json"))
    append(root, "import", profile=p, evidence=evidence, fields=list(changes), warnings=warnings)
    return guide(root)


def analyse(root, name, metric="score"):
    if metric not in ("cash", "score"):
        raise ValueError("Choose score or cash")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}", name):
        raise ValueError("Use a short study name with letters, digits, underscores or hyphens")
    dest = root/"studies"/name
    if dest.exists():
        raise FileExistsError("Choose a fresh study name")
    p, evidence = current(root)
    e = studio.load(root/"experiment.json")
    studio.validate(p, e)
    ranges = studio.load(root/"ranges.json")
    if not isinstance(ranges, dict) or not ranges:
        raise ValueError("Supply one or more sensitivity fields")
    cases = []
    for k, values in ranges.items():
        if k not in evidence or not isinstance(values, list):
            raise ValueError("Use profile fields and arrays of trial values")
        distinct = []
        for v in values:
            studio.validate(p | {k: v}, e)
            if v != p[k] and v not in distinct:
                distinct.append(v)
                cases.append((k, v))
        if not distinct:
            raise ValueError(f"Supply a different value for {k}")
    dest.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/"study"
        base = studio.run(p, e, folder/"base", metric=metric)["comparisons"]
        dump(folder/"evidence.json", evidence)
        dump(folder/"ranges.json", ranges)
        rows = []
        for i, (k, v) in enumerate(cases, 1):
            result = studio.run(p | {k: v}, e, folder/f"case-{i}", metric=metric)["comparisons"]
            for before, after in zip(base, result):
                rows.append(dict(field=k, value=json.dumps(v), baseline_status=evidence[k]["status"],
                                 candidate=after["candidate"], case=i, original=before["mean_delta"],
                                 tested=after["mean_delta"], change=after["mean_delta"]-before["mean_delta"],
                                 original_cash=before["contribution_delta"], cash=after["contribution_delta"],
                                 cash_change=after["contribution_delta"]-before["contribution_delta"],
                                 cash_reversal=after["contribution_delta"]*before["contribution_delta"] < 0,
                                 conflicting=after["contribution_delta"]*after["mean_delta"] < 0,
                                 wins=after["wins"], cash_wins=after["cash_wins"],
                                 reversal=after["mean_delta"]*before["mean_delta"] < 0))
        change = "cash_change" if metric == "cash" else "change"
        flip = "cash_reversal" if metric == "cash" else "reversal"
        rows.sort(key=lambda r: -abs(r[change]))
        studio.write(folder/"sensitivity.csv", rows)
        ranking = []
        for k in ranges:
            subset = [r for r in rows if r["field"] == k]
            ranking.append(dict(field=k, metric=metric, max_change=abs(subset[0][change]),
                                reversal=any(r[flip] for r in subset)))
        ranking.sort(key=lambda r: -r["max_change"])
        dump(folder/"ranking.json", ranking)
        folder.rename(dest)
    return append(root, "study", name=name, question=e["title"], markets=e["markets"],
                  metric=metric, start=e["start"], comparisons=base, ranking=ranking,
                  unknown=[k for k, v in evidence.items() if v["status"] == "unknown"])


def export(root, output):
    entries(root)
    paths = [root/f for f in ("journal.jsonl", "ranges.json", "experiment.json")]
    if (root/"portfolio.json").is_file():
        paths.append(root/"portfolio.json")
    for folder in (root/"studies").glob("*"):
        if not (folder/"ranking.json").is_file():
            continue
        paths.extend(folder/f for f in ("ranking.json", "evidence.json", "ranges.json", "sensitivity.csv"))
        for case in [folder/"base", *folder.glob("case-*")]:
            paths.extend(case/f for f in studio.FILES)
    for folder in (root/"portfolios").glob("*"):
        if (folder/"summary.json").is_file():
            paths.extend(folder/f for f in (*studio.FILES, "segments.csv", "evidence.json"))
    if any(not p.resolve().is_relative_to(root.resolve()) or not p.is_file() for p in paths):
        raise ValueError("Incomplete workspace or external file")
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, path.relative_to(root))
    return dict(archive=str(output), files=len(paths))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    cmds = {}
    for key in ("init", "guide", "import", "study", "note", "journal", "export"):
        cmds[key] = sub.add_parser(key)
        cmds[key].add_argument("root", type=Path)
    cmds["init"].add_argument("--business", required=True)
    cmds["import"].add_argument("file", type=Path)
    cmds["import"].add_argument("--replace", action="store_true")
    cmds["study"].add_argument("name")
    cmds["study"].add_argument("--metric", choices=["score", "cash"], default="score")
    cmds["note"].add_argument("text")
    cmds["note"].add_argument("--follow-up", default="")
    cmds["export"].add_argument("output", type=Path)
    a = parser.parse_args()
    root = a.root
    try:
        if a.action == "init":
            result = init(root, a.business)
        elif a.action == "guide":
            result = guide(root)
        elif a.action == "import":
            result = ingest(root, a.file, a.replace)
        elif a.action == "study":
            result = analyse(root, a.name, a.metric)
        elif a.action == "note":
            entries(root)
            result = append(root, "note", text=a.text, follow_up=a.follow_up)
        elif a.action == "journal":
            result = entries(root)
        else:
            result = export(root, a.output)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
