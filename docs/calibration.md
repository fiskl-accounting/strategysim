# Guided calibration and research journal

Use a fresh private directory from a Python 3.10+ source checkout. No installation,
network or model credentials are required. Keep one writer per workspace.

    python -m examples.calibrate init private/demo --business "Example SaaS"
    python -m examples.calibrate guide private/demo
    python -m examples.calibrate import private/demo private/demo/monthly.csv
    python -m examples.calibrate import private/demo private/demo/answers.csv
    python -m examples.calibrate study private/demo pilot --metric cash
    python -m examples.calibrate note private/demo "Pilot deferred" --follow-up "Measure approvals."
    python -m examples.calibrate journal private/demo
    python -m examples.calibrate export private/demo private/research.zip

Fill the generated CSVs before importing. Either import is optional. Guide shows
the current profile, provenance, outstanding assumptions and questions. Ask only
for missing information relevant to the decision. Start with the decision,
available evidence and constraints. Avoid collecting raw customer data.

## Import formats

Use UTF-8 comma-separated files with exactly the headers below. Examples are synthetic.

```csv
month,direct_mrr,paying_direct,opening_direct,lost_direct,ready_files,authorised_files
2026-01,4500,100,100,2,80,40
2026-02,9000,200,200,1,40,10
```

Use unique YYYY-MM periods and nonnegative counts. Direct recurring revenue is USD
per month after discounts, excluding tax. Align paying accounts with revenue.
Lost accounts are from the opening active direct cohort. Count each eligible
migration file once and count those the firm authorised Fiskl to migrate.
Ratios of totals estimate monthly_price, direct_churn and delegation, respectively.
Zero exposure leaves the field untouched. Review guide warnings for mismatched consecutive opening and closing counts. The example yields $45, 1% and 41.67%.
An observed historical ratio can still be a poor predictor of the next season.

```csv
field,value,status,source
budget,200000,estimated,Planning budget
monthly_fee,6000,estimated,Indicative quote
blackout,"[12,1]",estimated,Practice interview
assisted_slots,60,unknown,Provisional scenario only
```

Use one row per profile input except business. Values use JSON numbers or arrays,
fractions from 0 to 1 and USD. Use observed for measurements, estimated for
judgements and unknown for placeholders. Provide a short non-identifying source.
Other fields remain unknown with illustrative defaults. Import is all-or-nothing.
To revise a field, review the guide and use --replace with a complete replacement
sample for that field. Monthly files are never silently pooled across imports.
The journal retains prior values and file digests. Inspect commercial assumptions
before sharing. Market cost draws, demand and delays remain synthetic even after import.

## Study and resume

Adapt experiment.json as in AGENTS.md. Edit ranges.json with plausible alternatives
for numeric profile inputs or blackout schedules, for example

```json
{"delegation":[0.25,0.5,1],"monthly_fee":[4000,8000],"blackout":[[1],[12,1,2]]}
```

Review before running. The default question compares booked help with unassisted
migration. Each study saves a base Studio run and one run per distinct alternative
that differs from the current value. All share seeds and strategies. Under
studies/pilot open base/report.html, sensitivity.csv and case-N/report.html.
Each row compares one candidate against the named baseline. The baseline_status
column describes the original evidence. All alternative values are hypothetical. Original and tested
are mean score advantages in USD, change is tested minus original, cash is the
tested mean contribution advantage and wins count tested markets. Reversal means
a strict change in sign. The cash_change and cash_reversal columns apply the same tests to 36-month
cash contribution. Conflicting flags opposite signs for cash and score under the
tested input. Wins count score wins and cash_wins count cash wins. The selected metric opens first in HTML. Use --metric
cash for a cash decision or --metric score (default) for a longer-term decision.
Ranking uses the selected metric and the largest absolute change per field across
tested values and candidates. It depends on the chosen ranges, excludes interactions
and cannot establish an exact break-even point or causal effect.

Record the decision and unresolved questions with note. Read journal and guide
before continuing later. Reuse the directory with a new study name. For a fresh
session extract the exported ZIP into a new private directory, then pass that
directory to guide or journal. The archive includes derived profiles, sources,
notes, studies and current settings. It excludes source CSVs and arbitrary files.
Use the original engine revision for replay. This local journal is append-only
through the CLI, with no encryption, synchronisation or tamper protection.
