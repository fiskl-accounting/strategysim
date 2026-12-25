# Business value experiment (v0.10)

This opt-in mode reuses the growth assumptions, entrants and 36 decision
months. The score is month-36 cash less starting capital plus the next
12 months of operating cash discounted back to month 36 at 1% monthly.
It is a finite comparison metric. It excludes company overhead, financing,
new sales after month 36 and any resale multiple or residual after month 48.

During runoff the engine keeps existing sales delays, firm exits, migration
schedules, onboarding queues, churn and service costs. Retained value is
the discounted margin of customers active at month 36, including ongoing
support costs for existing firms. Pipeline value is the residual discounted
margin, net of migration and incremental support costs. This includes
prepaid sales still awaiting signature. Terminal value sums those components
once. No customer is counted twice.

The optional invest boolean purchases one permanent 40-slot monthly
increase for $30,000, debited immediately from both cash and the spendable
balance before acquisition. It arrives three months later, even during
runoff. The cost, lag, slots, discount and horizon are illustrative constants
in strategysim/valuation.py. Fixed policies remain unchanged for continuity.
Compare with the separately upgraded fixed policies before claiming an AI advantage.

The board shows ledger-derived signings, activations, spending and investment
by quarter alongside prior actions, actuals and labelled forecasts. Written
notes stay in the audit file and are excluded from future prompts. This
prevents a mistaken narrative becoming the next board's source of facts.
The simulator does not fact-check prose or prevent new reasoning errors.

## Run from the repository root

Use the completed v0.9 folder with all three models. Keep it private.
The offline command verifies the ledger and tests every feasible purchase
quarter for each strategy while replaying its original allocations and
spending fractions. An upgrade can change available funds. The best
quarter in hindsight is a diagnostic, never supplied to the CEOs.

```sh
BASE=runs/lab-run-YYYYMMDD-HHMMSS
python -m examples.ceo_lab baseline --information value --baseline "$BASE" --output runs/value-baseline
```

For live inference follow [the access guide](ceo-lab.md). Use the same
AWS session and SIM_ACCOUNT. Up to 36 paid requests are made. Start fresh
for the new objective. Only resume checkpoints from this same value run.

```sh
python -m examples.ceo_lab run --information value --baseline "$BASE" --models nova haiku haiku55 --max-calls 36 --haiku55-max-tokens 16384
```

Read valuation.csv in descending score order. comparison.csv reports live
minus rescored v0.9, with separate contribution and terminal value deltas.
The baseline command writes baseline.csv and upgrade.csv. Replay value
decisions with the growth CLI and --information value to include all fixed
controls. Existing sensitivity and capacity reports still target cash alone.

## Resume after malformed JSON

Use the same baseline, models and information mode. Pass --resume latest to
select the newest timestamped run matching those models, scenario and mode,
or specify its directory. A completed latest match stops automatic selection.
The baseline path is supplied separately and must remain the same.

With 11 saved decisions, 25 new decisions are needed. This example allows
three extra paid requests across the entire invocation.

```sh
python -m examples.ceo_lab run --information value --baseline "$BASE" --models nova haiku haiku55 --resume latest --haiku55-max-tokens 16384 --retry-invalid --max-calls 28
```

Retries are opt-in. Up to two retries per quarter use the same board with
extra formatting guidance. The runner reserves one call per remaining decision,
logs retries in adjustments.jsonl and usage.csv, and never guesses missing
financial values. Provider errors and token truncations stop immediately.
