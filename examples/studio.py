"""Offline research with reusable business profiles and matched strategies."""
import argparse
import json
import re
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from zipfile import ZipFile, ZIP_DEFLATED

from examples.holdout import ROOT, compare
from examples.studio_html import render
from strategysim import __version__, growth, valuation
from strategysim.__main__ import write
from strategysim.season import Market

DEAL = ("monthly_price", "clients_per_firm", "discount", "direct_churn", "partner_churn",
        "firm_exit", "direct_service", "partner_service", "migration_cost", "firm_support",
        "commission", "migration_months")
LIMITS = ("budget", "monthly_sales_limit", "reinvest", "onboarding_slots", "direct_delay")
MARKET = ("assisted_slots", "monthly_fee", "delegation", "firm_slots", "blackout", "upgrade_monthly")
BASE = dict(direct_share="adaptive", staffing="none", upgrade=True, spend_fraction=1, queue_limit=360)
EXAMPLE = dict(title="Should we book migration support?", start=30001, markets=100,
               baseline="Unassisted", strategies={"Unassisted": BASE, "Booked": BASE | {"staffing": "booked"}})
FILES = ("profile.json", "experiment.json", "summary.json", "markets.csv", "report.html")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def profile():
    deal = load(ROOT / "scenarios/distribution.json")
    limits = load(ROOT / "scenarios/growth.json")
    market = asdict(Market(1))
    market["blackout"] = list(market["blackout"])
    return {"business": "Example SaaS", **{k: deal[k] for k in DEAL},
            **{k: limits[k] for k in LIMITS}, **{k: market[k] for k in MARKET}}


def keys(data, expected):
    if not isinstance(data, dict) or set(data) != set(expected):
        raise ValueError("Expected exactly " + ", ".join(expected))


def number(value, low, high, integer=False):
    if type(value) not in ((int,) if integer else (float, int)) or not low <= value <= high:
        raise ValueError(f"Expected {'integer' if integer else 'number'} in [{low}, {high}], got {value!r}")


def label(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 150:
        raise ValueError("Use a printable label of 1–150 characters")


def validate_profile(p):
    keys(p, profile())
    label(p["business"])
    for k in DEAL + LIMITS + MARKET:
        if k == "blackout":
            if not isinstance(p[k], list):
                raise ValueError("Expected blackout month numbers")
            for m in p[k]:
                number(m, 1, 12, True)
            if len(set(p[k])) != len(p[k]):
                raise ValueError("Duplicate blackout month")
        elif k in ("commission", "discount", "direct_churn", "partner_churn", "firm_exit",
                   "reinvest", "delegation"):
            number(p[k], 0, 1)
        elif k in ("clients_per_firm", "assisted_slots", "onboarding_slots", "firm_slots"):
            number(p[k], 1, 10**6, True)
        elif k in ("migration_months", "direct_delay"):
            number(p[k], 1, 48, True)
        else:
            number(p[k], 0.01 if k in ("budget", "monthly_price") else 0, 10**10)


def validate(p, e):
    validate_profile(p)
    keys(e, EXAMPLE)
    label(e["title"])
    number(e["markets"], 2, 5000, True)
    number(e["start"], 1, 10**9, True)
    plans = e["strategies"]
    if not isinstance(plans, dict) or not 2 <= len(plans) <= 12:
        raise ValueError("Supply 2–12 named strategies")
    label(e["baseline"])
    if e["baseline"] not in plans:
        raise ValueError("Missing baseline")
    for name, plan in plans.items():
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,59}", name):
            raise ValueError("Use short alphanumeric strategy names")
        keys(plan, BASE)
        if plan["direct_share"] != "adaptive":
            number(plan["direct_share"], 0, 1)
        number(plan["spend_fraction"], 0, 1)
        number(plan["queue_limit"], 0, 10**7)
        if plan["staffing"] not in ("none", "booked", "seasonal", "dedicated"):
            raise ValueError("Invalid staffing")
        if type(plan["upgrade"]) is not bool or (plan["upgrade"] and p["budget"] < valuation.COST):
            raise ValueError("Use a boolean upgrade and fund Q1 upgrades")


def simulate(deal, limits, market, plan):
    def decide(view):
        share = plan["direct_share"]
        if share == "adaptive":
            t = view["terms"]
            cost = t["firm_cac"] / (t["clients_per_firm"] * t["uptake"]) + t["migration_cost"]
            backlog = view["last_quarter"][-1]["waiting_managed"] if view["last_quarter"] else 0
            share = int(cost >= t["direct_cac"] or backlog > plan["queue_limit"])
        return dict(direct_share=share, spend_fraction=plan["spend_fraction"], rationale="Studio rule")

    tail = []
    rows, _ = growth.simulate(deal, limits, decide, market=market, staffing=plan["staffing"],
                              buy_quarter=1 if plan["upgrade"] else None, tail=tail)
    return {**growth.summarise(rows, limits), **valuation.score(deal, limits, rows, tail),
            "staffed_months": sum(row["team"] for row in rows)}


def run(p, e, out, *, metric="score"):
    validate(p, e)
    if out.exists():
        raise FileExistsError(f"Choose a new directory instead of {out}")
    deal = growth.Deal(**(load(ROOT / "scenarios/distribution.json") | {k: p[k] for k in DEAL}))
    limits = growth.Limits(**(load(ROOT / "scenarios/growth.json") | {k: p[k] for k in LIMITS}))
    seeds = range(e["start"], e["start"] + e["markets"])
    rows = []
    for seed in seeds:
        market = Market(seed, **{k: p[k] for k in MARKET})
        rows.append({name: dict(seed=seed, strategy=name, **simulate(deal, limits, market, plan))
                     for name, plan in e["strategies"].items()})
    base = e["baseline"]
    means = {name: dict(insolvent=sum(not row[name]["solvent"] for row in rows),
                        **{key: mean(row[name][key] for row in rows)
                           for key in ("value_score", "contribution", "mrr", "waiting", "staffed_months")})
             for name in e["strategies"]}
    paired = [compare(rows, name, base) for name in means if name != base]
    for pair in paired:
        cash = [row[pair["candidate"]]["contribution"] - row[base]["contribution"] for row in rows]
        pair.update(cash_wins=sum(x >= .005 for x in cash), cash_losses=sum(x <= -.005 for x in cash),
                    cash_ties=sum(abs(x) < .005 for x in cash))
    summary = dict(version=__version__, metric=metric, created=datetime.now(timezone.utc).isoformat(),
                   outcomes=means, comparisons=paired)
    html = render(p, e, summary, rows)
    out.mkdir(parents=True, exist_ok=False)
    for name, data in zip(FILES, (p, e, summary)):
        (out/name).write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
    write(out/"markets.csv", [item for row in rows for item in row.values()])
    (out/"report.html").write_text(html, encoding="utf-8")
    with ZipFile(out/"research.zip", "x", ZIP_DEFLATED) as archive:
        for filename in FILES:
            archive.write(out/filename, filename)
    return dict(output=str(out), comparisons=paired)


def read_run(folder):
    p, e, s = (load(folder/file) for file in FILES[:3])
    validate(p, e)
    return p, e, s


def history(root):
    result = []
    for path in root.iterdir():
        if not (path/"profile.json").is_file() or not (path/"report.html").is_file():
            continue
        p, e, s = read_run(path)
        result.append(dict(path=str(path), business=p["business"], title=e["title"],
                           created=s["created"], version=s["version"], markets=e["markets"],
                           comparisons=s["comparisons"]))
    return sorted(result, key=lambda x: x["created"])


def difference(left, right):
    p, e, a = read_run(left)
    q, f, b = read_run(right)
    if any(e[k] != f[k] for k in ("start", "markets", "baseline", "strategies")) or a["version"] != b["version"]:
        raise ValueError("Match seeds, strategies, baseline and version for profile comparisons")
    prior = {item["candidate"]: item for item in a["comparisons"]}
    return dict(changed_inputs={k: [p[k], q[k]] for k in p if p[k] != q[k]},
                baseline=e["baseline"], comparisons=[
                    dict(candidate=item["candidate"], before=prior[item["candidate"]]["mean_delta"],
                         after=item["mean_delta"], change=item["mean_delta"]-prior[item["candidate"]]["mean_delta"])
                    for item in b["comparisons"]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for key in ("profile", "experiment"):
        sub.add_parser(key)
    for key in ("validate", "run"):
        command = sub.add_parser(key)
        command.add_argument("experiment", type=Path)
        command.add_argument("--profile", type=Path, required=True)
        if key == "run":
            command.add_argument("--output", type=Path, required=True)
    sub.add_parser("history").add_argument("root", type=Path)
    sub.add_parser("compare").add_argument("folders", type=Path, nargs=2)
    args = parser.parse_args()
    try:
        if args.action == "profile":
            data = profile()
        elif args.action == "experiment":
            data = EXAMPLE
        elif args.action == "history":
            data = history(args.root)
        elif args.action == "compare":
            data = difference(*args.folders)
        else:
            p, e = load(args.profile), load(args.experiment)
            validate(p, e)
            data = run(p, e, args.output) if args.action == "run" else {"valid": True}
        print(json.dumps(data, indent=2))
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
