# Direct businesses or accounting firms?

Run the [public design](../scenarios/customers.json) offline with Python 3.10+.
Copy it to private/ before entering company data. Use a fresh output directory.

    python3 -m examples.customers scenarios/customers.json --check
    python3 -m examples.customers scenarios/customers.json --output runs/customers

The design embeds the [historical deal](../scenarios/distribution.json). The
[original workflow](distribution.md) remains available for signed portfolios.
This separate experiment evaluates a fixed opportunity pool. It does not
feed the competitive engine, draw new leads, reinvest earnings or enforce
cash solvency. The growth workflow handles repeated sales with reinvestment.

## What changes the answer?

Base inputs are synthetic USD for 36 months starting in January. The common
$200,000 ceiling covers acquisition and projects. Unused funds stay idle.
Support, migration, commissions and optional staffing reduce contribution
as incurred. Contribution excludes overhead, financing and terminal value.

| Case | Acquisition | New payers | Retained | Contribution |
|---|---:|---:|---:|---:|
| Historical direct, already paying | $200,000 | 1,000 | 589 | $835,089 |
| Historical 20 firms, phased uptake | $40,000 | 792 | 536 | $555,425 |
| Direct, 1,000 signed with early losses | $200,000 | 1,000 | 560 | $785,185 |
| Direct, 1,000 prospects at $200 each | $200,000 | 640 | 364 | $417,264 |
| Direct, 1,000 prospects at $200 per payer | $128,000 | 640 | 364 | $489,264 |
| Firms, 20 portfolios of 50 | $40,000 | 673 | 444 | $404,223 |

The historical $200 bought a payer. Applying it to a prospect implies $312.50
per payer at 64% conversion. The alternative pricing case prepays $128 per
prospect to preserve $200 per expected payer. At $200 per prospect and 80%
payment after activation, direct needs 78.31% activation to match firms.
Holding signed volume constant leaves a much larger direct advantage.

## Monthly ledger

- A direct prospect begins a trial immediately. A signed practice releases
  80% of its portfolio evenly over six months. Pending demand carries forward.
  Practices share 120 monthly slots proportionally, with zero in January and
  December. Each attempted migration costs $10, including failed attempts.
- Direct activation and payment each have 80% expected success. Firms face 5%
  migration friction then 95% activation and 95% payment. Billing starts after
  one trial month. Partners pay $32 after discount versus $40 direct. Commissions
  apply to discounted revenue. Each live firm costs $50 monthly.
- Firm exit precedes billing and removes the entire associated share of scheduled,
  queued, trial and paying ledgers. Similar firms signing together share a cohort.
  Base rows use expected attrition. Matched markets draw whole practice lifetimes
  by ID and tenure. Client counts remain fractional expectations throughout.
- New payers experience an extra 5% loss once, before their second bill. Regular
  churn then applies to surviving opening subscribers. The involuntary share
  labels losses for reporting and does not change total churn. Payback is first
  nonnegative cumulative contribution. Per-retained contribution divides the
  entire cohort result by ending payers and is undefined at zero.

## Seven policies

Direct and accountant allocate all reach to one channel. Hybrid splits reach
evenly. Assisted hires 60 slots for $6,000 per blackout month with work queued.
Tooling and hybrid_tools spend $20,000 upfront to lift activation by five
percentage points for both channels where present, reduce migration friction
by three points and shorten the release ramp by one month. Improvements start
immediately and are hypotheses. Adaptive signs 200 prospects and four firms,
then assigns the remaining 600 opportunities in month seven to the higher
cumulative contribution pilot, breaking ties towards direct. This short cash
test favours lower upfront spend and leaves less billing time.

## Evidence and replay

The default 1,500 seeds begin at 42. Independent uniform draws within the
JSON ranges are shared by every plan, including integer slots. Parameter
midpoints differ from base assumptions. Direct leads firms in 1,139 markets,
with a mean advantage of $89,136. Preserving cost per payer raises that to
1,370 and $162,468. Hybrid with tooling leads at base settings. Direct leads
on average. These frequencies depend on the assumed ranges.

Seasonal assistance earns $1,724 extra at base, breaking even at $7,724 per
staffed month. Across matched markets it averages a $64 loss. Splitting on
ordinary capacity gives a $1,892 gain below 120 slots and a $1,929 loss at
or above 120. This exploratory split is not a hiring threshold.

Read report.md and findings.json first. Inspect months.csv for the seven base
policies, markets.csv for raw outcomes and sampled inputs, and pairs.csv for
first-minus-second comparisons. Approximate 95% intervals describe Monte Carlo
precision conditional on the design. The archive includes design.json for replay.
Measure actual prospect and paid acquisition cost, uptake, seasonal throughput,
first payment, incremental labour and early retention before committing resources.
