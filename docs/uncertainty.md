# Run a matched uncertainty study

Use Python 3.10+ in a checkout. No dependencies, API keys or cloud services
are required. All examples use fictional USD amounts. Keep private inputs and
results outside version control.

## Start with one JSON file

From the repository root, validate the example, run a short trial, then run
all 1,500 markets. Use fresh output folders. Omit workers for serial execution.

    python3 -m examples.uncertainty scenarios/uncertainty.json --check
    python3 -m examples.uncertainty scenarios/uncertainty.json --markets 10 --workers 2 --output runs/trial
    python3 -m examples.uncertainty scenarios/uncertainty.json --workers 8 --output runs/study

Each market evaluates five first-year roadmaps and a control against the
same three scripted rivals. The 9,000 simulations cover five operating years
and a sampled continuation. Each vendor starts with $20 million to reduce
cash failures in the historical experiment. This makes the study unsuitable
for estimating a startup's funding needs. Activation influences awareness.
Practices generate referrals. Trial stages, migration queues and actual
channel costs remain outside this study.

## Replay or audit

Use the saved design with the same code revision and Python runtime.

    python3 -m examples.uncertainty runs/study/design.json --workers 4 --output runs/replay

The original independent study used the same random stream for market
parameters and demand shocks. Reproduce that specific behaviour with the
following command. New studies use independent streams by default. A saved
historical design retains its flag, so set legacy_stream to false when
adapting it for new work.

    python3 -m examples.uncertainty scenarios/uncertainty.json --legacy-stream --workers 8 --output runs/historical

If you have the independent review's extracted CSV, check the recorded draws,
control value, incremental values and year-one delivery counts.

    python3 -m examples.compare_study runs/historical /path/to/work/raw_global.csv

The reference format has one row per seed, named input columns, a control
column named CONTROL_value, and columns PLAN and rel12_PLAN for each alternative.
Input tolerance is 1e-12 and value tolerance is half a cent. The 35 preference
multipliers were absent from the original CSV. They can be inspected in draws.csv.
The reference CSV is optional and never feeds the simulator.

## Change a business assumption

Copy the JSON into a private folder. To compare a sixth roadmap, add
`"activation_then_portal": ["trial_activation", "practice_portal"]` to
`model.plans`. To isolate a rival change, edit only its queue in `model.rivals`.
To hold an input fixed, remove its entry from inputs and set the corresponding
model value. For matched comparisons across designs, prefer changing the two
bounds to the same constant while keeping the distribution and draw order.
Integer draws may consume a different number of random bits when bounds change.
Compare draws.csv to confirm which inputs stayed matched.

| Field | Meaning |
|---|---|
| version | Design schema 1 |
| markets, start | 2–10,000 markets and first positive seed |
| stream | Label for the outer draw sequence. Change it and start for a fresh holdout |
| baseline | Name of any plan to use as comparator. An empty queue skips first-year projects. The shared follow-on backlog still begins in month 13 |
| model.scenario | Inline company and segment definitions following the accounting example. Preserve capability, customer and awareness keys |
| model.focal, model.rivals | Focal company ID and an ordered project list per other company |
| model.projects | Each project has effort in implementation, review and design months, an effort scale and capability increments. The conversion key affects awareness |
| model.impact | One multiplier per project, shared across companies. Use team.vendor_impact for individual adjustments |
| model.team, model.rival_team | Engineering template options and rival staffing overrides. See the [engineering study](engineering.md) |
| model.payroll | Additional monthly fixed expense by company ID. Exclude wages already in fixed costs or R&D. No automatic charge for headcount |
| model.rival_scale | Multiplier rounded to the nearest whole team. This scales rival capacity at fixed expense |
| model.response | Rivals copy a fraction of focal capability gains after imitation_lag months. Conversion is excluded. Rivals discount the original price by price_cut from discount_month through continuation |
| inputs | Ordered list of named draws with path and range. An empty list holds outer parameters fixed |
| preferences | Positive range for independently multiplying each segment's capability weights before normalising. Use null for fixed preferences |

Paths target existing numeric fields beneath model. Company and segment arrays
use IDs. A wildcard shares one draw across the selected fields. For example,
`scenario.segments.*.involuntary_churn` changes all segments together.
Ranges use `["uniform", low, high]`, `["log", positive_low, high]` for
log-uniform draws, or `["integer", low, high]` inclusive. Optional floor
clips the sampled value before use. Optional multiply scales the existing
field instead of replacing it. Preserve input, project and preference order
when replaying. Input ranges are research assumptions. The regular engine
still samples market mix, feature effects, delivery interruptions and demand.

## Interpret the evidence

- report.md and summary.csv compare each alternative with the control using
  paired mean differences and approximate individual 95% sampling intervals.
  An interval against the control cannot distinguish two competing alternatives.
- Ranks exclude the control. A company still operating at month 60 outranks
  a failure. Joint firsts are reported separately per tied plan. Count a
  shared market once when adding market totals.
- draws.csv records the sampled factors. results.csv contains focal results by
  seed and plan. Rank zero denotes the control. Operating and continuation
  effects are separated so that changes of sign are visible.
- sensitivity.csv ranks Spearman correlations with each plan's incremental
  value minus the alternatives' mean in the same market. Ties use average
  ranks. Constant series are omitted. Associations can guide measurement.
  They do not estimate causal effects or business probabilities.
- research.zip includes inputs, outputs and a runtime and SHA-256 manifest.
  It includes any supplied private business assumptions. Review before sharing.

## v0.21.1 reporting contract

Use `--check --json` for a machine-readable preview or `--json` on a run to
print findings. Design errors use exit code 2 and a JSON error on stderr in
machine mode. Preflight checks simultaneous low and high bounds after clipping
and multiplication, then constructs each requested market before starting
the operating simulations. This covers the selected draws, not every possible
combination or future cash path.

Optionally add top-level `"provenance": {"model": "synthetic", "referrals": "estimated"}`.
Labels for model, preferences and individual input names can be measured,
published, estimated or synthetic. Unlabelled inputs default to synthetic.
These are researcher declarations. Store supporting evidence separately.

The default referral rate is now shared across eligible destination segments
by normalising their random weights before collaboration, acceptance and
demand limits. Earlier versions divided every weight by four. This changes
some v0.21 results even with four destinations. Historical stream mode retains
the earlier divisor and coupled streams. Pin v0.21 for exact replication of
its independent-stream study.

- **findings.json** schema 1 records decision warnings, provenance, thresholds,
  delivery and market counts. Outright, joint and all-failed counts sum to the
  number of seeds. A failed plan cannot win. The uncertainty control is excluded
  from ranks. The standard engineering study ranks all five alternatives.
- **pairs.csv** lists each unordered pair once. All changes equal plan minus
  comparator in discounted USD. P10 is the inclusive tenth percentile.
  Survival differences and joint failures are shown alongside values. If either
  fails in any seed, review survival before interpreting the financial interval.
  Intervals crossing zero or the chosen hurdle support no clear difference.
  The leading pair is exploratory because the same sample selected both plans.
- **yearly.csv** records each vendor's annual revenue, costs, marketing, R&D,
  operating profit and end-of-year cash, MRR and status through month 60.
  Marketing and R&D are already included in costs. Opening customers plus
  direct additions, referrals and switch-ins minus switch-outs, involuntary
  churn, other departures and closure losses equals closing customers. Direct
  means market-origin additions outside referrals. It does not identify paid
  advertising. Expected customer counts may be fractional.
- **results.csv** records named items started, completed, live and unreleased
  at 12, 60 and end (including continuation). Completion precedes release
  checks. The original unreleased field aliases unreleasedend. Dropped items
  expired before starting. Failed seats cease work, so unstarted projects
  at failure may be unreleased without having expired.

Run the [public benchmarks](../benchmarks/README.md) after engine changes.
