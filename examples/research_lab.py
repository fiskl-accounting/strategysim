"""Repeat independent v0.11 CEO tournaments and compare matched controls."""
import argparse
import csv
import json
import os
from pathlib import Path
from dataclasses import asdict
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED

from examples import ceo_lab as lab
from strategysim import growth, research, valuation
from strategysim.__main__ import write

MODELS = {"nova": lab.EU["nova"], "haiku55": lab.EU["haiku55"], "luna": lab.LUNA}


def policy(account):
    doc = lab.policy(account, {k: MODELS[k] for k in ("nova", "haiku55")})
    profile = f"arn:aws:bedrock:{lab.REGION}:{account}:inference-profile/{lab.LUNA}"
    model = lab.LUNA.removeprefix("global.")
    doc["Statement"].extend([
        dict(Effect="Allow", Action=["bedrock:GetInferenceProfile", "bedrock:InvokeModel"], Resource=profile),
        dict(Effect="Allow", Action="bedrock:InvokeModel",
             Resource=[f"arn:aws:bedrock:{region}::foundation-model/{model}" for region in (lab.REGION, "")],
             Condition={"StringEquals": {"bedrock:InferenceProfileArn": profile}})])
    return doc


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def table(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def baseline(folder, deal, limits, output):
    plans = read(folder/"decisions.json")
    ledger = table(folder/"months.csv")
    scores, checks = {}, []
    for name in ("nova", "haiku55"):
        history, tail = [], []
        rows, log = growth.simulate(deal, limits, lambda v: plans[name][(v["month"]-1)//3],
                                    mode="value", history=history, tail=tail)
        prior = [r for r in ledger if r["strategy"] == name]
        if len(prior) != len(rows) or len(log) != len(plans[name]) or any(
                abs(row[k]-float(old[k])) > 1e-6 for row, old in zip(rows, prior) for k in row):
            raise ValueError(f"v0.10 ledger mismatch for {name}")
        scores[name] = valuation.score(deal, limits, rows, tail)["value_score"]
        checks.extend(research.audit(name, history))
    write(output/"v010_checks.csv", checks)
    write(output/"v010_scores.csv", [dict(strategy=n, value_score=s) for n,s in scores.items()])
    return scores


def report(root, trials, controls, previous):
    write(root/"trials.csv", [dict(trial=i, **row) for i,t in enumerate(trials,1) for row in t.values()])
    summary = research.aggregate(trials, controls, previous)
    write(root/"standings.csv", summary)
    for row in summary:
        print(f"{row['strategy']} mean USD {row['mean_score']:,.0f}, "
              f"beat best control {row['benchmark_wins']}/{len(trials)}")


def execute(args, session=None):
    if args.action == "policy":
        print(json.dumps(policy(args.account), indent=2))
        return
    if args.action != "baseline" and not args.global_luna:
        raise ValueError("Luna routes outside the EU. Specify --global-luna to opt in")
    opts = SimpleNamespace(action=args.action, models=["nova", "haiku55"], information="value",
                           research=True, global_luna=True, account=args.account, max_calls=args.max_calls,
                           retry_invalid=args.retry_invalid, output=args.output, baseline=args.baseline)
    if args.action in ("check", "smoke"):
        if args.action == "smoke":
            opts.haiku55_max_tokens = 16384
        return lab.execute(opts, session)
    if not args.baseline or not args.output or args.repeats < 1:
        raise ValueError("Supply --baseline, --output and a positive repeat count")
    root = args.output
    deal = growth.Deal(**read(lab.ROOT/"scenarios/distribution.json"))
    limits = growth.Limits(**read(lab.ROOT/"scenarios/growth.json"))
    config = dict(models=MODELS, repeats=args.repeats, deal=asdict(deal), limits=asdict(limits),
                  account=args.account, baseline=str(args.baseline.resolve()))
    if args.action == "run" and not args.resume:
        required = len(MODELS)*((deal.months+2)//3)*args.repeats
        if args.max_calls < required:
            raise ValueError(f"Series requires --max-calls {required} or higher")
    if args.resume:
        if read(root/"series.json") != config:
            raise ValueError("Series configuration changed")
    else:
        root.mkdir(parents=True, exist_ok=False)
        (root/"series.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    controls = research.benchmarks(deal, limits)
    write(root/"benchmarks.csv", controls)
    previous = baseline(args.baseline, deal, limits, root)
    print(f"Best fixed control {controls[0]['strategy']} USD {controls[0]['value_score']:,.0f}")
    if args.action == "baseline":
        return
    opts.haiku55_max_tokens = 16384
    remaining = args.max_calls
    completed = []
    trials = []
    full = len(MODELS)*((deal.months+2)//3)
    for i in range(1, args.repeats+1):
        prefix = f"trial-{i:03d}-"
        folders = sorted(p for p in root.glob(prefix+"*") if p.is_dir())
        last = folders[-1] if folders else None
        if not last or not (last/"manifest.json").exists():
            opts.resume = next((p for p in reversed(folders)
                                if (p/"usage.csv").exists() and (p/"decisions.json").exists()), None)
            opts.output = root/f"{prefix}{len(folders)+1:04d}"
            opts.max_calls = remaining - full*(args.repeats-i)
            print(f"Trial {i}/{args.repeats}", flush=True)
            remaining -= lab.execute(opts, session)
            last = opts.output
        packs = read(last/"board_packs.json")
        checks = [r for name in MODELS for r in research.audit(name, packs[name])]
        write(last/"consistency.csv", checks)
        scores = {}
        for r in table(last/"valuation.csv"):
            n = r["strategy"]
            if n in MODELS:
                scores[n] = dict(strategy=n, value_score=float(r["value_score"]),
                                 contribution=float(r["contribution"]), mrr=float(r["mrr"]),
                                 onboarding_investment=float(r["onboarding_investment"]),
                                 buy_quarter=next((j for j,h in enumerate(packs[n],1)
                                                   if h["decision"]["invest"]), None),
                                 flagged_quarters=sum(bool(x["flags"]) for x in checks if x["strategy"]==n))
        if set(scores) != set(MODELS):
            raise ValueError("Incomplete trial")
        completed.append(last)
        trials.append(scores)
        report(root, trials, controls, previous)
    # Exclude series.json (local path and AWS account) and superseded attempts.
    archive = root/"results.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for filename in ("standings.csv", "trials.csv", "benchmarks.csv", "v010_checks.csv", "v010_scores.csv"):
            z.write(root/filename, filename)
        for folder in completed:
            for filename in ("manifest.json", "decisions.json", "board_packs.json", "usage.csv",
                             "consistency.csv", "evaluation.csv", "valuation.csv", "months.csv",
                             "adjustments.jsonl", "deal.json", "limits.json", "valuation.json"):
                path = folder/filename
                if path.is_file():
                    z.write(path, path.relative_to(root))
    print(f"Private results: {archive}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("policy", "baseline", "check", "smoke", "run"))
    p.add_argument("--account", default=os.getenv("SIM_ACCOUNT"))
    p.add_argument("--global-luna", action="store_true")
    p.add_argument("--baseline", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--max-calls", type=int, default=0)
    p.add_argument("--retry-invalid", action="store_true")
    p.add_argument("--resume", action="store_true")
    args = p.parse_args()
    if args.action != "baseline" and not args.account:
        p.error("Set SIM_ACCOUNT")
    try:
        if args.action in ("baseline", "policy"):
            return execute(args)
        import boto3
        from botocore.exceptions import BotoCoreError, ClientError
        try:
            execute(args, boto3.Session(region_name=lab.REGION))
        except (BotoCoreError, ClientError) as exc:
            p.error(lab.aws_error(exc))
    except (ValueError, OSError, KeyError, IndexError, TypeError, ImportError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
