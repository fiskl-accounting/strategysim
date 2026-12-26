"""Bedrock information experiment. Reuse the v0.8 ledger as a paired baseline."""
import argparse
import csv
from dataclasses import asdict
from datetime import datetime
import json
import os
from pathlib import Path

from examples.bedrock_pilot import MODELS, REGION, ROOT, check, policy
from strategysim import evaluation, valuation
from strategysim.__main__ import write
from strategysim.distribution import Deal
from strategysim.growth import STRATEGIES, Limits, run, simulate, summarise, validate
from strategysim.providers import aws_error, bedrock

EU = {**MODELS, "haiku55": "eu.anthropic.claude-haiku-5-5"}
SONNET = "eu.anthropic.claude-sonnet-4-6"
LUNA = "global.openai.gpt-5.6-luna"


def baseline(folder, deal, limits, value=False):
    """Verify every prior balance and action against this engine before paid calls."""
    decisions = json.loads((folder/"decisions.json").read_text(encoding="utf-8"))
    with (folder/"months.csv").open(encoding="utf-8", newline="") as f:
        ledger = list(csv.DictReader(f))
    results = {}
    names = ("direct", "accountant", "hybrid", "nova", "haiku")
    for name in names + (("haiku55",) if value else ()):
        history = []
        plans = decisions[name]
        mode = "forecast" if value and name not in STRATEGIES else "classic"
        tail = []
        rows, log = simulate(deal, limits, lambda v: plans[(v["month"]-1)//3],
                             history=history, mode=mode, tail=tail)
        actual = [r for r in ledger if r["strategy"] == name]
        if len(log) != len(plans) or len(rows) != len(actual) or any(
                abs(row[k]-float(old[k])) > 1e-6 for row, old in zip(rows, actual) for k in row):
            raise ValueError(f"Baseline mismatch for {name}. Use the original 36-month run")
        results[name] = summarise(rows, limits) | evaluation.evaluate(name, history, limits)
        if value:
            results[name].update(valuation.score(deal, limits, rows, tail))
    return results


def sweep(folder, d, limits, original, output):
    plans = json.loads((folder/"decisions.json").read_text(encoding="utf-8"))
    rows = []
    for name, prior in original.items():
        def replay(view):
            p = plans[name][(view["month"]-1)//3]
            return {k: p[k] for k in evaluation.decision_keys("classic")}

        for q in range(1, (d.months+2)//3+1):
            tail = []
            try:
                ledger, _ = simulate(d, limits, replay, buy_quarter=q, tail=tail)
            except ValueError as exc:
                if str(exc) != "Upgrade unavailable":
                    raise
                continue
            result = valuation.score(d, limits, ledger, tail)
            rows.append(dict(strategy=name, quarter=q, **result,
                             delta=result["value_score"]-prior["value_score"]))
        print(f"{name} value USD {prior['value_score']:,.0f}")
    if output:
        output.mkdir(parents=True, exist_ok=False)
        write(output/"baseline.csv", list(original.values()))
        write(output/"upgrade.csv", rows)


def locate(folder):
    if folder:
        return folder
    hits = [p.parent for p in [Path("runs/bedrock-run/decisions.json"), *sorted(Path("runs").glob("tournament-*/decisions.json"))]
            if p.is_file() and (p.parent/"months.csv").is_file()]
    if len(hits) != 1:
        raise ValueError("Specify --baseline runs/tournament-... with the original decisions.json and months.csv")
    return hits[0]


def compare(original, results, output):
    metrics = ("contribution", "acquisition", "mrr", "waiting", "spend_with_quarter_queue",
               "final_quarter_spend", "contribution_per_acquisition_dollar")
    value = "value_score" in original["hybrid"]
    if value:
        metrics += ("retained_value", "pipeline_value", "terminal_value", "value_score", "onboarding_investment")
    with (output/"evaluation.csv").open(encoding="utf-8", newline="") as f:
        scores = {r["strategy"]: r for r in csv.DictReader(f)}
    current = {r["strategy"]: r | scores[r["strategy"]] for r in results}
    rows = []
    for name, values in current.items():
        references = []
        if name in original:
            references.append(("v0.9" if value else "v0.8", name, original[name]))
        if name not in ("direct", "accountant", "hybrid"):
            references.append(("current", "hybrid", current["hybrid"]))
        if name == "haiku55" and "haiku" in current:
            references.append(("current", "haiku", current["haiku"]))
        for version, ref, prior in references:
            row = dict(strategy=name, against=version+" "+ref)
            for key in metrics:
                if values[key] not in ("", None) and prior[key] not in ("", None):
                    row[key+"_delta"] = float(values[key])-float(prior[key])
            rows.append(row)
            print(f"{name} vs {version} {ref}: USD {row['contribution_delta']:+,.0f} contribution")
            if value:
                print(f"  Value delta USD {row['value_score_delta']:+,.0f}")
    write(output/"comparison.csv", rows)


def latest_checkpoint(config, root=Path("runs")):
    for folder in sorted(root.glob("lab-run-*"), reverse=True):
        path = folder/"checkpoint.json"
        if path.is_file() and json.loads(path.read_text(encoding="utf-8")) == config:
            if (folder/"summary.csv").exists():
                raise ValueError(f"Latest matching run already completed in {folder}")
            print(f"Resuming {folder}")
            return folder
    raise ValueError("No matching lab checkpoint found. Supply --resume PATH")


def restore(folder, config):
    log = json.loads((folder/"decisions.json").read_text(encoding="utf-8"))
    with (folder/"usage.csv").open(encoding="utf-8", newline="") as f:
        usage = list(csv.DictReader(f))
    metadata = folder/"checkpoint.json"
    if metadata.exists():
        if json.loads(metadata.read_text(encoding="utf-8")) != config:
            raise ValueError("Resume requires the same models, information and scenario")
    elif not set(STRATEGIES).issubset(log) or not (folder/"board_packs.json").exists():
        raise ValueError("Expected a lab run with completed strategies")
    models = config["models"]
    saved = {k: v for k, v in log.items() if k not in STRATEGIES}
    if (not saved and not config.get("strategic_memory")) or not set(saved).issubset(models):
        raise ValueError("No matching saved model decisions. Check --models")
    for name, plans in saved.items():
        if not isinstance(plans, list) or len(plans) > (config["deal"]["months"]+2)//3:
            raise ValueError("Invalid checkpoint length")
        for plan in plans:
            validate(plan, config["information"], "market" in config)
        if sum(r["model"] == models[name] for r in usage) < len(plans):
            raise ValueError(f"Missing usage records for {name}")
    return saved, usage


def execute(args, session=None):
    research = getattr(args, "research", False)
    resume = getattr(args, "resume", None)
    if resume and args.action != "run":
        raise ValueError("--resume applies only to run")
    market = getattr(args, "market", None)
    models = {name: SONNET if name == "sonnet" else EU[name] for name in args.models}
    cap = getattr(args, "haiku55_max_tokens", None)
    if cap is not None and ("haiku55" not in models or args.action not in ("run", "smoke")
                            or not 1024 <= cap <= 32768):
        raise ValueError("--haiku55-max-tokens requires haiku55, run or smoke, and 1024 to 32768 tokens")
    if len(models) != len(args.models):
        raise ValueError("Duplicate model")
    if args.action == "policy":
        if args.global_luna:
            raise ValueError("EU-only policy. Provision global Luna separately.")
        print(json.dumps(policy(args.account, models), indent=2))
        return
    d = Deal(**json.loads((ROOT/"scenarios/distribution.json").read_text()))
    limits = Limits(**json.loads((ROOT/"scenarios/growth.json").read_text()))
    if args.information == "value" and args.action in ("baseline", "run") and not args.baseline and not research:
        raise ValueError("Supply --baseline with the completed v0.9 lab directory")
    if args.action == "baseline":
        original = baseline(locate(args.baseline), d, limits, args.information == "value")
        if args.information == "value":
            sweep(args.baseline, d, limits, original, args.output)
            return
        for k, r in original.items():
            print(f"{k}: contribution ${r['contribution']:,.0f}, spend with quarter queue ${r['spend_with_quarter_queue']:,.0f}")
        return
    if args.action == "smoke":
        from dataclasses import replace
        d = replace(d, months=3)
    selected = models | ({"luna": LUNA} if args.global_luna else {})
    config = dict(models=selected, information=args.information, deal=asdict(d), limits=asdict(limits))
    if research:
        config["strategic_memory"] = True
    if market:
        config["market"] = json.loads(json.dumps(asdict(market)))
    if resume == Path("latest"):
        resume = latest_checkpoint(config)
    saved, usage = restore(resume, config) if resume else ({}, [])
    previous = len(usage)
    reused = sum(map(len, saved.values()))
    count = len(selected)*((d.months+2)//3) - reused
    retry = getattr(args, "retry_invalid", False)
    maximum = min(args.max_calls, 3*count) if retry else count
    if resume:
        print(f"Reusing {reused} decisions. {count} remaining. Up to {maximum} new requests.")
    if args.action != "check" and args.max_calls < count:
        raise ValueError(f"Set --max-calls {count} to allow up to {count} requests")
    if args.action == "run" and not research:
        original = baseline(locate(args.baseline), d, limits, args.information == "value")
    check(session, args.account, models)
    if args.global_luna:
        info = session.client("bedrock").get_inference_profile(inferenceProfileIdentifier=LUNA)
        arn = f"arn:aws:bedrock:{REGION}:{args.account}:inference-profile/{LUNA}"
        if info["status"] != "ACTIVE" or info["inferenceProfileArn"] != arn:
            raise ValueError("Check global Luna profile")
        models["luna"] = LUNA
    if args.action == "check":
        print("Metadata verified. Invocation remains untested.")
        return
    output = args.output or Path("runs") / datetime.now().strftime(f"lab-{args.action}-%Y%m%d-%H%M%S")
    print(f"Writing {output}", flush=True)

    def initialise(folder):
        if resume and (resume/"adjustments.jsonl").exists():
            (folder/"adjustments.jsonl").write_bytes((resume/"adjustments.jsonl").read_bytes())
        (folder/"checkpoint.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
        if usage:
            write(folder/"usage.csv", usage)

    def adjustment(strategy, quarter, changes):
        with (output/"adjustments.jsonl").open("a", encoding="utf-8") as f:
            print(json.dumps(dict(strategy=strategy, quarter=quarter, changes=changes)), file=f)

    def connect(provider, model):
        def record(tokens):
            usage.append(dict(model=model, call=len(usage)+1, input_tokens=tokens.get("inputTokens"),
                              output_tokens=tokens.get("outputTokens"), total_tokens=tokens.get("totalTokens"),
                              max_tokens=tokens.get("maxTokens"), stop_reason=tokens.get("stopReason")))
            write(output/"usage.csv", usage)
            print(f"{len(usage)-previous}/{maximum} {model}", flush=True)
        if model == EU["haiku55"] and cap is not None:
            return bedrock(model, session=session, on_usage=record, max_tokens=cap)
        if model == SONNET:
            return bedrock(model, session=session, on_usage=record, max_tokens=16384)
        if research and model == LUNA:
            schema = evaluation.value_schema()
            if market:
                schema["properties"]["team"] = {"type": "string", "enum": ["none", "seasonal", "booked", "dedicated"]}
                schema["required"].append("team")
            return bedrock(model, session=session, on_usage=record, max_tokens=16384,
                           luna_schema=schema)
        return bedrock(model, session=session, on_usage=record)

    specs = {k: "bedrock:"+m for k, m in models.items()}
    results = run(d, limits, output, specs, args.max_calls, connect=connect, mode=args.information,
                  saved=saved, initialise=initialise, on_adjustment=adjustment, retry_invalid=retry, strategic=research, market=market)
    if args.action == "run" and not research:
        compare(original, results, output)
    print(f"Completed {len(usage)-previous} new requests. Reports in {output}")
    return len(usage)-previous


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("policy", "baseline", "check", "smoke", "run"))
    p.add_argument("--account", default=os.getenv("SIM_ACCOUNT"))
    p.add_argument("--profile")
    p.add_argument("--models", nargs="+", choices=EU, default=list(MODELS))
    p.add_argument("--global-luna", action="store_true", help="Allow global routing for an extra Luna entrant")
    p.add_argument("--information", choices=(*evaluation.MODES, "value"), default="forecast")
    p.add_argument("--baseline", type=Path)
    p.add_argument("--resume", type=Path, help="Read saved lab decisions and usage into a new run")
    p.add_argument("--output", type=Path)
    p.add_argument("--haiku55-max-tokens", type=int, help="Haiku 5.5 output ceiling per new call (default 4096)")
    p.add_argument("--retry-invalid", action="store_true", help="Spend spare calls on invalid decisions only")
    p.add_argument("--max-calls", type=int, default=0)
    args = p.parse_args()
    if args.action != "baseline" and not args.account:
        p.error("Set SIM_ACCOUNT or --account")
    try:
        if args.action in ("policy", "baseline"):
            return execute(args)
        try:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError
        except ImportError:
            p.error("Install the optional bedrock extra")
        try:
            execute(args, boto3.Session(region_name=REGION, profile_name=args.profile))
        except (BotoCoreError, ClientError) as exc:
            p.error(aws_error(exc))
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
