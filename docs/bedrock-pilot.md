# First Bedrock pilot

The pilot compares Amazon Nova 2 Lite and Claude Haiku 4.5 with direct,
accountant and hybrid controls in the [equal-budget experiment](growth.md).
Each CEO separately manages the same synthetic $200,000 business for 36 months.
Each quarter it chooses how much available cash to spend within the monthly
sales cap and what share to put into direct sales. Highest ending cash wins.
The [shared-market tournament](tournament.md) is a separate experiment.

## 1. Generate the permission policy locally

Use a non-production account with AWS IAM Identity Center available, AWS CLI v2
and Python 3.10+. Run from the project root. Replace the example account number
with the 12-digit target AWS account ID. Keep this shell open for all commands.

```sh
export SIM_ACCOUNT=123456789012
python3 -m venv .venv
source .venv/bin/activate
mkdir -p private
python -m examples.bedrock_pilot policy --account "$SIM_ACCOUNT" > private/bedrock-policy.json
cat private/bedrock-policy.json
```

Policy generation is offline and needs no AWS credentials. On macOS, copy the
JSON with `pbcopy < private/bedrock-policy.json`. Keep generated files and
credentials out of Git.

## 2. Configure AWS once

1. In IAM Identity Center, create a custom permission set named StrategySimPilot.
   Paste the generated JSON as its inline policy. Assign it to your user or group
   for the selected AWS account. Use an existing permission set only if it is
   dedicated to this experiment. The policy adds permissions and cannot remove
   privileges from an existing identity.
2. The pilot pins Bedrock to Ireland (eu-west-1). This is independent of the
   region hosting your Identity Center directory. The two geographic profiles
   can route processing to Ireland, Frankfurt, Paris, Stockholm, Milan and Spain.
   Check organisation restrictions and service control policies for all routes.
   The policy grants GetInferenceProfile and InvokeModel on just these profiles.
   Each underlying foundation model grant requires the corresponding profile ARN.
3. In the Bedrock model catalogue in Ireland, check Amazon Nova 2 Lite and
   Anthropic Claude Haiku 4.5. Have an authorised administrator review model
   terms and complete any first-time Anthropic use-case submission and Marketplace
   enablement. First invocation can trigger subscription. Keep subscription
   permissions off the pilot role. AWS Playground requests can incur charges.
4. Configure AWS billing alerts as appropriate. Call limits apply per execution,
   not across runs or to other AWS users. They do not cap spend in dollars.

## 3. Sign in and inspect the profiles

```sh
python -m pip install -e '.[bedrock]'
aws configure sso --profile strategysim
aws sso login --profile strategysim
python -m examples.bedrock_pilot check --account "$SIM_ACCOUNT"
```

Use your organisation's SSO start URL and Identity Center region. Select the
target account and StrategySimPilot role. The default client region can be
eu-west-1. For an existing SSO profile skip configuration and pass
`--profile YOUR_PROFILE` to each pilot command instead. The tool uses that
named Boto3 session for identity, metadata and inference. The check confirms
the account, profile ARNs, active status and allowed destinations. Only a
real inference can confirm runtime access.

## 4. Run the two paid stages separately

First, request one decision per model. This three-month scenario checks
connectivity and response format only. Ignore its economic ranking.

```sh
python -m examples.bedrock_pilot smoke --account "$SIM_ACCOUNT" --max-calls 2
```

Review runs/bedrock-smoke/usage.csv and decisions.json. When ready, start
the independent 12-quarter comparison. It makes up to 24 additional model
requests. The two stages together allow up to 26. No automatic retry is
configured for model calls. Each response allows at most 2,048 output tokens.
The profile IDs are eu.amazon.nova-2-lite-v1:0 and
eu.anthropic.claude-haiku-4-5-20251001-v1:0.

```sh
python -m examples.bedrock_pilot run --account "$SIM_ACCOUNT" --max-calls 24
```

Read runs/bedrock-run/summary.csv for results, months.csv for the ledger,
usage.csv for reported token counts and decisions.json for the plans. Model
charges are outside simulated cash. Replay the decisions without AWS access.

```sh
python -m strategysim.growth runs/bedrock-run/deal.json runs/bedrock-run/limits.json \
  --replay runs/bedrock-run/decisions.json --output runs/pilot-replay
```

## Troubleshooting

- Expired login or missing credentials — refresh the named SSO session.
- AccessDeniedException — check the role assignment, first-use steps, profile
  and destination model permissions and any organisation restrictions.
- Changed routing — compare current AWS model cards against the policy generator
  before extending access. The check stops if a new destination appears.
- Throttling or invalid replies — check quotas and usage before retrying.
  A fresh `--output runs/another-name` starts a new run and may repeat paid
  requests. Only completed entrants have saved decisions.
- Use synthetic inputs for this pilot. Growth sends scenario terms, the
  participant's balances and recent simulated activity to each provider.

## AWS references

- [CLI SSO configuration](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html)
- [Model access and Marketplace](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html)
- [Geographic inference permissions](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html)
- [Nova 2 Lite](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-2-lite.html)
- [Claude Haiku 4.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-4-5.html)
