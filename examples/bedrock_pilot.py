"""Offline IAM policy, metadata check and capped Bedrock growth comparison."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import re

from strategysim.__main__ import write
from strategysim.distribution import Deal
from strategysim.growth import Limits, run
from strategysim.providers import aws_error, bedrock

ROOT = Path(__file__).resolve().parents[1]
REGION = "eu-west-1"
DESTINATIONS = ("eu-central-1", "eu-north-1", "eu-south-1", "eu-south-2", REGION, "eu-west-3")
MODELS = {"nova": "eu.amazon.nova-2-lite-v1:0",
          "haiku": "eu.anthropic.claude-haiku-4-5-20251001-v1:0"}


def resources(account, model):
    if not re.fullmatch("[0-9]{12}", account):
        raise ValueError("Supply your 12-digit AWS account ID")
    profile = f"arn:aws:bedrock:{REGION}:{account}:inference-profile/{model}"
    base = model.removeprefix("eu.")
    return profile, [f"arn:aws:bedrock:{r}::foundation-model/{base}" for r in DESTINATIONS]


def policy(account, models=None):
    statements = []
    for model in (models or MODELS).values():
        profile, foundations = resources(account, model)
        statements.extend([
            dict(Effect="Allow", Action=["bedrock:GetInferenceProfile", "bedrock:InvokeModel"],
                 Resource=profile),
            dict(Effect="Allow", Action="bedrock:InvokeModel", Resource=foundations,
                 Condition={"StringEquals": {"bedrock:InferenceProfileArn": profile}})])
    return {"Version": "2012-10-17", "Statement": statements}


def check(session, account, models=None):
    if session.region_name != REGION or session.client("sts").get_caller_identity()["Account"] != account:
        raise ValueError("Unexpected AWS region or account. Check the active AWS identity")
    control = session.client("bedrock")
    for model in (models or MODELS).values():
        print(f"Checking GetInferenceProfile for {model}", flush=True)
        data = control.get_inference_profile(inferenceProfileIdentifier=model)
        profile, foundations = resources(account, model)
        targets = {entry["modelArn"] for entry in data["models"]}
        if data["status"] != "ACTIVE" or data["inferenceProfileArn"] != profile:
            raise ValueError(f"Unexpected or inactive profile {model}")
        if not targets or not targets.issubset(foundations):
            raise ValueError(f"Review the allowed destinations for {model}")


def pilot(session, account, mode, output, max_calls, only=None):
    if only and mode not in ("check", "smoke"):
        raise ValueError("--only applies to check and smoke")
    models = {only: MODELS[only]} if only else MODELS
    d = Deal(**json.loads((ROOT/"scenarios/distribution.json").read_text()))
    limits = Limits(**json.loads((ROOT/"scenarios/growth.json").read_text()))
    if mode == "smoke":
        d = replace(d, months=3)
    required = len(models) * ((d.months+2)//3)
    if mode != "check" and max_calls < required:
        raise ValueError(f"This run needs --max-calls {required}")
    check(session, account, models)
    if mode == "check":
        print("Account and selected EU profile definitions verified. Invocation remains untested.")
        return
    usage = []

    def connect(provider, model):
        def record(tokens):
            usage.append(dict(model=model, call=len(usage)+1, input_tokens=tokens.get("inputTokens"),
                              output_tokens=tokens.get("outputTokens"), total_tokens=tokens.get("totalTokens")))
            write(output/"usage.csv", usage)
        invoke = bedrock(model, session=session, on_usage=record)

        def request(prompt):
            print(f"Calling Converse for {model}", flush=True)
            return invoke(prompt)
        return request

    entrants = {name: "bedrock:"+model for name, model in models.items()}
    results = run(d, limits, output, entrants, max_calls, connect=connect)
    if mode == "smoke":
        print("Selected models returned valid decisions. This is a connectivity check only.")
    else:
        for row in sorted(results, key=lambda r: -r["cash"]):
            print(f"{row['strategy']:12} contribution ${row['contribution']:,.0f} | MRR ${row['mrr']:,.0f}")
    print(f"{len(usage)} responses. See {output} for token usage and replay files.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("policy", "check", "smoke", "run"))
    parser.add_argument("--account", required=True)
    parser.add_argument("--profile", help="Optional named AWS profile. Defaults to the AWS credential chain.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--only", choices=MODELS, help="Check or smoke-test one model")
    parser.add_argument("--max-calls", type=int, default=0)
    args = parser.parse_args()
    if not re.fullmatch("[0-9]{12}", args.account):
        parser.error("Use a 12-digit AWS account ID")
    if args.only and args.mode not in ("check", "smoke"):
        parser.error("--only applies to check and smoke")
    if args.mode == "policy":
        print(json.dumps(policy(args.account), indent=2))
        return
    try:
        import boto3
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError:
        parser.error("Install the optional bedrock extra first")
    try:
        options = {"region_name": REGION}
        if args.profile:
            options["profile_name"] = args.profile
        session = boto3.Session(**options)
        output = args.output or Path("runs") / ("bedrock-" + args.mode)
        pilot(session, args.account, args.mode, output, args.max_calls, args.only)
    except (BotoCoreError, ClientError) as exc:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
        if code == "ProfileNotFound":
            parser.error("AWS profile not found. Check --profile, AWS_PROFILE and AWS_DEFAULT_PROFILE.")
        parser.error(aws_error(exc))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
