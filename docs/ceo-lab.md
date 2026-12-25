# Quarterly CEO evaluation

Keep the [pilot](bedrock-pilot.md) assumptions, 36 months, $200,000 per entrant,
three fixed policies and original two models. Each CEO runs independently.
Use the original pilot output folder with decisions.json and months.csv.
The lab finds runs/bedrock-run or a single runs/tournament-* folder. Pass
`--baseline PATH` to baseline and run if needed. It checks every monthly number
against a replay before calling AWS. Keep all run files private.

## Run from the repository root

```sh
python -m examples.ceo_lab baseline
python -m pip install -e '.[bedrock]'
export SIM_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
python -m examples.ceo_lab check
python -m examples.ceo_lab run --max-calls 24
```

Use the default AWS credential chain or supply --profile. Check verifies account
and active profiles in Ireland. Only smoke and run invoke models. Smoke uses
one quarter per entrant. Each invocation can incur charges, including rejected
answers. The budget limits requests, not dollars. Invalid decisions stop the
experiment. Pick a fresh output folder for each attempt or use automatic names.

To include Haiku 5.5 in the same run, use the following **instead** of the
24-call run. Review the generated policy and apply via your AWS administrator
if needed. Generation changes no permissions.

```sh
mkdir -p private
python -m examples.ceo_lab policy --models nova haiku haiku55 > private/bedrock-v09.json
python -m examples.ceo_lab check --models nova haiku haiku55
python -m examples.ceo_lab smoke --models haiku55 --max-calls 1
python -m examples.ceo_lab run --models nova haiku haiku55 --max-calls 36
```

Nova 2 Lite and Haiku 4.5 retain the original EU inference profiles and 2048
output token limit. [Haiku 5.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-5-5.html)
uses eu.anthropic.claude-haiku-5-5. Converse sends only maxTokens in
inferenceConfig, omitting temperature, top_p and top_k. New models have a
4096 token ceiling to accommodate reasoning. Check usage.csv against actual
pricing before drawing cost conclusions.

Optional [Luna](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-56-luna.html)
uses global.openai.gpt-5.6-luna. Adding --global-luna permits routing outside
the EU, requires separate IAM permissions and adds up to 12 calls to a run.
The generated policy covers EU profiles only. Test access via smoke first.

## Read the experiment

Use --information classic for the old prompt, board for a pre-decision
brief, memory to add a rolling handover note and all past allocations and
outcomes, or forecast (default) for all features plus a declared priority
and numeric forecasts. Memory is per entrant and persisted in board_packs.json
within a run. A fresh run starts empty. Each record pairs the opening board
with the subsequent decision, actuals and signed errors (actual minus forecast).
Only prior information reaches the next prompt. Fixed policies ignore boards.

- comparison.csv reports current minus reference. Compare each original model
  to its pilot, then Haiku 5.5 to 4.5 with the same information. Repeat runs
  before attributing differences to a model or prompt.
- evaluation.csv measures mean absolute errors in native units, early and late
  halves, priority consistency, spend when opening ready work covers three
  months, and final-quarter spend. Missing forecasts remain unscored.
- Pause deltas replay prior decisions with zero acquisition in the final
  quarter and subtract observed contribution and MRR. This tests the fixed
  horizon, which assigns no terminal pipeline value. No extra calls are used.
- summary.csv retains ending cash less starting capital as contribution.
  Sensitivity and capacity reports still evaluate fixed rules only.

Replay a saved lab run offline with the growth CLI as in the pilot guide.
Use its own deal.json, limits.json and decisions.json. Replay reconstructs
the scorecard without invoking models. It cannot regenerate a fresh decision.

### Troubleshooting decisions

A response count confirms Bedrock replied. Validation follows that count.
In live forecast mode the runner reports and ignores surplus top-level
fields when all required values are valid. Replay stays strict. Missing or
renamed fields stop the run with the entrant, quarter and field names.
By default no retries are made. See the business value guide for --retry-invalid. Reproduce with a one-call smoke
test for just the affected model. The runner does not save rejected replies.

### Resume an interrupted tournament

Pass the interrupted run directory and the same model list, information mode
and baseline. The cap covers **new** requests. For example, if Nova completed
12 decisions and Haiku failed on its first reply, allow 24 more requests.

```sh
python -m examples.ceo_lab run --models nova haiku haiku55 --resume runs/lab-run-YYYYMMDD-HHMMSS --max-calls 24
```

The runner writes to a fresh folder, carries forward usage including failed
responses and rebuilds each CEO's memory by replaying accepted decisions.
Each new valid model decision is saved atomically. Resume again from the
newest folder if interrupted. Older v0.9 folders only saved completed CEOs
and lack configuration metadata, so use the same original scenario.
Surrounding prose and Markdown are accepted for a single JSON object.
Empty responses, ambiguous objects and invalid values stop the run.

### Live commentary adjustments

In memory and forecast modes the runner limits handover notes to 600
characters and rationales to 500. It serialises nonempty structured notes
as compact text. If a note is missing, empty or unusable, it retains that
CEO's previous note or uses its own rationale for the first quarter.
The runner reports changes on stderr and in adjustments.jsonl, carried
forward on resume. Check this file when evaluating memory quality.
Allocation, priority and forecast values still require strict validation.
Replaying saved decisions never rewrites them.

### Recovering from output truncation

If Haiku 5.5 stops with max_tokens, its incomplete decision is discarded.
Use --haiku55-max-tokens 16384 with --resume to raise the per-request
ceiling for new Haiku 5.5 decisions only. This leaves adaptive thinking
enabled. Thinking and final output share the limit. The flag accepts
1024–32768 tokens and does not increase the number of allowed requests.
Larger ceilings can increase actual spend and latency. Token truncation is never retried automatically.

For example, after both earlier entrants finished and Haiku 5.5 completed Q1:

```sh
python -m examples.ceo_lab run --models nova haiku haiku55 --resume runs/lab-run-YYYYMMDD-HHMMSS --max-calls 11 --haiku55-max-tokens 16384
```

New usage.csv rows record max_tokens and stop_reason, including failed
responses. Older rows leave those fields blank. Flag changes in token
ceilings when comparing models across a resumed run.
