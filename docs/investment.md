# Automated migration or direct activation?

Run from the checkout using Python 3.10+ and a fresh output folder.

    python3 -m examples.investment scenarios/investment.json scenarios/customers.json --check
    python3 -m examples.investment scenarios/investment.json scenarios/customers.json --output runs/investment

The [engineering assumptions](../scenarios/investment.json) and [customer
inputs](../scenarios/customers.json) are synthetic. Copy both files to
private/ before substituting company data. Use --markets 10 for a smoke test.

## Decision design

Hold keeps the same team with no new builds. Compare activation alone,
migration alone, both sequences and parallel delivery. Each of 1,500 markets
uses identical inputs, practice lifetimes, proof shocks and work estimates
across plans. The principal metric is 12-month cumulative contribution
relative to hold. Month 36 follows the same cohorts, without terminal value,
new leads after year one, investment of receipts or cash failure rules.

Unlike the [channel study](customers.md), every plan acquires both channels.
Four waves in months 1, 4, 7 and 10 bring 250 direct prospects and five
signed practices each, paying acquisition costs of $240,000 in total. The
channel-only budget ceiling, tool cost, activation lift and assisted team
settings are unused. Change businesses and firms independently. Acquisition
cost is fixed across arms and cancels from the comparison. Absolute net
amounts cover only these new cohorts and their assigned engineering team.

## What ships

- A reserved team of one senior, one junior and a quarter designer costs
  $15,000 monthly in every arm. Senior supervision consumes 0.2 per junior.
  Junior output is 0.65 per month. Design availability caps throughput at
  one unit per 0.15 designer-months. A unit approximates one senior-month.
  The default team has 1.45 units before upkeep. Pay continues during follow-up.
- Monthly upkeep draws at most 25% of capacity to service 0.15 units plus
  0.1 per live release and outstanding debt. Missed work accumulates as debt,
  reducing next capacity by the divisor 1 + 0.2 times debt. Unused capacity
  has no resale value. Each unit built costs an extra $600 and each live
  product costs $75 monthly outside payroll.
- Activation needs one proof unit and two build units. Migration needs 1.5
  and 4.5. Each project's total scales uniformly by 0.8–1.25. Each proof
  succeeds with 85% probability. In 35% of draws they share a uniform shock,
  otherwise they use independent shocks. A failed proof consumes work and
  blocks its build. Monthly lanes split available capacity equally. The next
  project in sequence can start the month after failure or completion.
  Work stops after month 12. Completion in December first benefits January.
- Direct lift is 2–10 percentage points at trial only. Migration improves
  partner activation by 1–7 points and cuts friction by three points, with
  30 extra ordinary slots and a 15–65% cost reduction per migration attempt.
  Newly signed firms get a one-month shorter rollout. Existing queues get
  operational improvements without resetting previous releases. December
  and January remain closed. All conversion rates are capped at 100%.
- An illustrative rival has $15,000 to copy releases after five live months,
  spending $2,000 per estimated unit in release order. Copying reduces the
  affected activation lift by 30%. Internal savings remain. Rival expenses
  are tracked separately. This is a simple response rule outside the
  competitive tournament engine.

## Reading the evidence

Read report.md and findings.json, then pairs.csv for signed differences and
stress.csv for the two year-one counterfactuals. First minus second is the
sign convention in pairs.csv. The $1,000 threshold applies to paired mean
intervals. The approximate 95% intervals describe Monte Carlo uncertainty
under chosen assumptions. They exclude model error and multiple-testing
adjustments. P10 measures downside. The direct-volume crossover scales the
direct benefit at fixed practice demand and ignores integer rounding.

Use markets.csv for each horizon and first_market.csv for the first seed's
monthly cost and release ledger. The archive contains both input files.
For a scope sweep, change migration proof and build estimates together,
keeping build work three times proof work, and repeat the command with the same seeds.

The default 12-month comparison favours activation by $1,592. Giving both
projects equal proof and build estimates favours migration by $3,358.
Halving direct lift favours migration by $863, below the materiality threshold.
Use actual engineering estimates and activation data before prioritising.
