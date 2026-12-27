# Private calibration and chronological validation

Use Python 3.10+ in an offline checkout. The older Studio workflow remains
available for growth studies. This workflow feeds examples.investment.

    python3 -m examples.profile init private/example --name Example --training-end 2026-06-30 --as-of 2026-12-27
    python3 -m examples.profile review private/example --segment small --output private/review
    python3 -m examples.investment private/review/investment.json private/review/customers.json --check

Keep the folder outside Git or under ignored private/. Use a fresh output
directory. The location check does not provide encryption or protect against
manual uploads. Never publish private designs, reports, source records or
archives. Use approved storage and aggregate upstream.

## Inputs

Use requirements.csv to select the channel, metric and denominator. Append
one complete aggregate per month, channel, segment and metric to observations.csv.
Use short lowercase source aliases and segment labels. No identifiers, customer
names, credentials, raw exports, free text or small identifiable groups.

    month,available_on,segment,channel,metric,numerator,exposure,source
    2026-03,2026-05-01,small,direct,activation,60,100,events
    2026-03,2026-05-01,small,direct,payment,30,60,billing
    2026-03,2026-05-01,small,direct,acquisition,10000,100,finance

Month is the cohort or exposure month. available_on is when complete outcomes
were knowable. Use consistent windows. Each ratio must use its own eligible
population. Never use zero for missing exposure. Suppress immature cohorts.
Enter total USD costs or net recurring revenue over counts, count successes
over eligible trials, and discount or commission dollars over eligible dollars.
Partner activation is conditional on clearing migration friction. Direct
acquisition is per opportunity and firm acquisition is per signed practice.
Do not add early cancellations or portfolio exits to normal churn.

## What is validated

Rows available through training_end train a constant pooled rate using sums
of numerators divided by sums of exposures. Later cohorts available through
as_of are held out. Earlier cohorts reported late enter neither partition.
Review audit.json for dates, sources and predicted versus observed rates.
Holdout error is the exposure-weighted mean absolute monthly error, expressed
as a proportion or USD per unit. Holdout exposures are known. This tests unit
economics, not future volumes, treatment effects or total profit.

Set min_months for each partition and agree absolute error tolerances before
examining outcomes. In profile.json, metric_tolerances overrides unit defaults
by metric name, e.g. {"churn": 0.005}. Until tolerance_status is approved,
the review is diagnostic only. Only passing metrics in the selected segment
replace defaults. Matching sampling ranges are removed to prevent silent
overrides. Other inputs and ranges stay unchanged. Keep a further untouched
period for revalidation after adapting thresholds. Run segments separately
and adjust opportunity volumes for each.

## Engineering evidence

Use engineering.json to record remaining effort in senior-equivalent months.
A private example follows.

    {"estimates":[{"project":"migration","proof":1,"build":3,"source":"scope_review","as_of":"2026-12-01"}]}

These estimates apply separately from metric approval. Omit unestimated
projects. Use investment.json for staffing, payroll and trialled lift ranges.
Set business and firm volumes in customers.json. Record definitions and dates
privately. Investment reports retain the synthetic simulation warning even
when some inputs come from observations. Keep the audit with the report.

After review, run the command above replacing --check with --output private/study.
Compare actuals with the no-build forecast before trusting recommendations.
