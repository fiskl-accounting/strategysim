# StrategySim Research Lab

The series uses the [v0.10 economics](business-value.md) and changes the
decision prompt and memory. Each of three independent trials starts with
empty histories, $200,000 per entrant and 12 quarterly decisions per model.
Trials measure model response variability in one deterministic market.
They do not establish performance across different market assumptions.

The lineup keeps EU Nova 2 Lite and Haiku 5.5 and replaces Haiku 4.5 with
[GPT-5.6 Luna](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-56-luna.html).
From Ireland the latter uses global.openai.gpt-5.6-luna. The explicit
--global-luna option permits processing outside the EU. Only use suitable
scenarios. The historical pilot and v0.10 CLI remain available.

## Run

Use your default AWS credentials and the optional bedrock dependency.
Set BASE to the completed v0.10 run folder containing months.csv and
decisions.json. The offline baseline checks each returning CEO's monthly
ledger and runs the six controls. No AWS credentials are needed for it.

```sh
BASE=runs/lab-run-YYYYMMDD-HHMMSS
python -m examples.research_lab baseline --baseline "$BASE" --output runs/controls11
export SIM_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
mkdir -p private
python -m examples.research_lab policy > private/research11.json
```

Review and grant missing permissions in AWS. Generation changes no IAM
settings. The generated policy includes source and regionless model ARNs
for Luna conditioned on its inference profile. Check validates metadata.
Smoke invokes each entrant once in a short scenario and is billed separately.

```sh
python -m examples.research_lab check --global-luna
python -m examples.research_lab smoke --global-luna --max-calls 3
python -m examples.research_lab run --global-luna --baseline "$BASE" --output runs/research11 --repeats 3 --max-calls 114 --retry-invalid
```

108 planned calls plus up to six extra invalid-decision retries. Each
invocation has its own call allowance. A call cap is not a dollar cap.
Output ceilings are 2048 tokens for Nova and 16384 for Haiku 5.5 and Luna.
For an interruption append --resume with the same series settings and
set --max-calls to the remaining allowance you authorise. Completed trials
are skipped and the partial trial replays accepted decisions locally.
Keep the original baseline and series folder unchanged.

## Interpret the results

The latest self-authored strategy note supplies a hypothesis and review
trigger. The verified ledger stays separate. A note is never treated as
a verified fact. There is no sharing between models or trials.

- benchmarks.csv includes direct, accountant and hybrid with and without
  the $30,000 upgrade purchased in Q1. The fixed controls run once per
  series invocation. Standings compare against the highest value of all six.
- trials.csv includes investment timing, cash contribution, MRR and flags.
  standings.csv shows mean, median, sample deviation, range, AI top finishes
  including ties, strict benchmark wins and changes from the single v0.10
  result where available. Luna has no prior result.
- consistency.csv flags priority mismatches, absolute spend forecast misses
  above $1 and selected phrases suggesting inconsistent acquisition pauses,
  upgrade refusals or CAC comparisons. These are review prompts. Phrasing,
  scope and unanticipated changes in liquidity can cause false positives.
  v010_checks.csv applies the same checks to the returning entrants.
- results.zip includes final trial reports, notes, model decisions and usage.
  Keep it private. It excludes the local series configuration and superseded
  attempt folders. Includes historical controls but no historical raw notes.

Luna decisions use Bedrock Converse strict JSON Schema output. Upgrade
boto3 if the local Converse service description lacks outputConfig.
The priority enum is constrained without inferring it from the allocation.
Existing checkpoints remain valid. When resuming a pre-schema series,
only subsequent Luna calls use the schema. Record this change when
comparing response reliability across trials.
