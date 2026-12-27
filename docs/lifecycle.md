# SupportDesk | Acquire 1,000 paying teams or sell more seats?

Use the [direct rate card](../benchmarks/saas/helpdesk.json) and
[lifecycle design](../scenarios/lifecycle.json) with Python 3.10+.

    python3 -m examples.lifecycle benchmarks/saas/helpdesk.json scenarios/lifecycle.json --check
    python3 -m examples.lifecycle benchmarks/saas/helpdesk.json scenarios/lifecycle.json --output runs/supportdesk
    python3 benchmarks/saas/lifecycle.py --output runs/four-cases

Supply --markets 12 for a fast smoke test. Use a fresh directory and keep
private inputs and outputs outside version control. Replay research.zip by
extracting it and passing business.json and lifecycle.json to examples.lifecycle.

## Decision and costs

All three arms begin with the same synthetic 4,000 paying accounts and
29,200 seats. Half use three seats, 35% use eight and 15% use 20. Monthly
list price is $18 per seat, delivery $3 per seat and service $3 per account.

- Hold has normal churn and organic quantity movements with no campaign.
- Acquire brings in 1,000 gross paying accounts over 12 monthly batches.
  The assumed $312.50 paid acquisition cost corresponds to $200 per prospect
  divided by 80% activation and 80% payment. Acquiring this volume is assumed
  feasible. Each new payer contributes from that month and faces an extra
  5% expected loss before its second bill, then regular churn as well.
- Expand commits the same $312,500 on the same dates. The original book is
  divided into equal monthly waves. Each surviving team has at most one
  campaign opportunity. Only teams below the maximum that would otherwise
  stay at their current level can be induced to upgrade. This is an assumption
  about incremental lift. Measure it against a control, excluding organic sales.
  Campaign cost is fixed even if few accounts qualify.

Neither campaign repeats after month 12. Compare cumulative contribution
relative to hold. Revenue is monthly closing units times the rate for linear
plans. Apply allowances and tiers separately at each quantity for nonlinear
plans. Deduct unit delivery, account service and campaign spend. There is no
incremental hiring, discounting, price response or terminal value.

## Lifecycle and measurement

An account moves up or down one level in a month, or stays put. Opening
payers first face any applicable early loss and then ordinary churn. Outcomes
are mutually exclusive among survivors. Outward moves at the top and bottom
become stays. Expected counts can be fractional. The levels are a modelling
choice with large effects. They are independent of the pricing tiers.

    Closing recurring revenue = opening + new + expansion − contraction − churn
    Monthly NRR = (closing − new) / opening
    Monthly GRR = (opening − contraction − churn) / opening

New sales join after transitions. Both revenue movements are classified by
actual change in charge even if a volume discount lowers the price of more
units. Monthly ratios are null with zero opening revenue.

Headline NRR tracks only accounts present at the very start. Divide their
surviving current revenue by their original revenue. GRR follows the lowest
monthly charge retained per original account so recovered or expanded revenue
does not restore a past loss. Churned accounts contribute zero. Both are
cumulative since inception, so month 36 is not annual retention. Neither is
the product of rolling monthly ratios on a changing book. For metered plans
these are run-rate analogues, not contracted recurring revenue.

The CLI expects a direct-only business preset containing a pricing.direct
rate card. The separate lifecycle file controls all volumes, costs outside the
rate card and transition rates. Other preset acquisition and funnel settings
are not used. Include all quantities from the initial mix in levels. Use
positive integer levels for seats. Price or plan switches at unchanged
quantity and expansion within managed portfolios are outside this workflow.

## Interpreting the sensitivity study

The base case fixes each input at its named value. For the matched markets
each range replaces that value with an independent uniform draw held constant
over time. Changes to one range do not reseed the others. Examples include
10–40% incremental take-up and 0.5–2.5% monthly churn. Monte Carlo intervals
describe precision under these assumptions, not forecast confidence.

| Case | Levels | Monthly organic movements |
|---|---|---|
| main | 3, 8, 20, 32 | Sampled |
| smaller | 3, 5, 8, 10, 20, 22, 32 | Sampled |
| static | 3, 8, 20, 32 | Disabled |
| small_static | 3, 5, 8, 10, 20, 22, 32 | Disabled |

The first two cases change both organic and campaign step sizes. The last two
isolate campaign size while keeping churn. Because each account receives at
most one offer, expansion's gross incremental contribution is proportional
to take-up and opening book size. Break-even estimates change one at a time,
assuming the same cost and reach efficiency. Scaling outreach may cost more.

Read months.csv for fixed-case account, unit and revenue bridges. markets.csv
contains matched outcomes by seed, plan and horizon. findings.json separates
base conditions from sampled results. A high NRR can coexist with lower total
profit because new sales are excluded from NRR.
