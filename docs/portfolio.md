# Portfolio experiments

Run from the checkout with Python 3.10+. Use an existing calibration workspace or initialise one once.

    python -m examples.portfolio init private/demo --business "Demo Books"
    python -m examples.portfolio memory private/demo
    python -m examples.portfolio run private/demo private/demo/portfolio.json launch --metric cash
    python -m examples.calibrate note private/demo "Review the leading strategy" --follow-up "Does the ranking depend on rival responses?"
    python -m examples.portfolio memory private/demo
    python -m examples.portfolio follow private/demo launch passive
    python -m examples.calibrate export private/demo private/results.zip

Edit portfolio.json before running. For an existing calibration workspace use
`python -m examples.portfolio template` to generate it in an unused file.
Default market count is 100. Change markets for larger studies. Summary means,
medians, percentiles, wins and losses in comparisons follow the selected metric.
score_delta always includes runoff. contribution_delta excludes it. Give each study a new name. Use the current profile
from calibration. The memory command recalls the latest study, recorded questions,
notes and portfolio IDs. Follow uses the named parent's frozen experiment, evidence,
profile, ranking metric and market seeds. It switches off only competitive reaction.
response_effect is active minus passive for each plan. Compare paired advantages
as well as the leading mean. A suggestion is a check to run, never new evidence.
After extracting the ZIP in an empty folder, pass that folder to memory or follow.

## What is modelled

This is a separate expansion model for comparing allocation choices across countries.
It starts with no customers. Results cannot be spliced onto Studio's migration studies.
All sample geography, timing and behavioural coefficients are hypothetical. Use USD.
Each plan has one cash account and a single monthly spending ceiling, split four ways.
Each of allocation, regions and segments must sum to one. Region and segment shares
multiply to determine target acquisition spend. The defaults are examples, not estimates.

- Each quarter draws demand multipliers (0.7–1.3 by country) and cost multipliers
  (0.75–1.35 per country and segment) shared across plans. Region price and cost
  multiply segment terms. Segment price multiplies profile monthly_price. Demand
  is a monthly pool per segment. Marketing is 1.5 times as effective for direct
  buyers and 0.5 for managed clients. Sales reverses those weights. Conversion
  saturates exponentially as effective spend increases relative to pool and cost.
- Engineering adds to a common product investment stock with 4% monthly decay.
  Its benefit starts next month, saturating with a $50k scale. It improves conversion
  according to segment product sensitivity and lowers churn by up to 35%.
- Rival pressure starts at zero per cell. Each month retain 70% and add 30% of
  response times the share of the pool won last month scaled to peak at 25% share.
  A pressure of one raises effective acquisition cost 60%, divides conversion fit
  by 1.25 and raises attrition 30%. This is a stylised response to prior performance.
  No named rival, actual repricing or AI model is involved. Test response from 0 to 2.
- Each managed unit is one client business acquired through a practice. Managed
  clients inherit partner churn, firm exit, discount, commission and migration costs.
  Firm support is approximated per client. Direct demand activates immediately if
  capacity permits. Profile sales delays, migration duration, upgrade and global
  blackout settings do not apply. Each region defines its own blocked months.
- Ordinary firm capacity is shared proportionally outside local blackouts. Onboarding
  spend buys fractional extra capacity at assisted_slots times delegation per monthly_fee,
  including during blackouts. All segments then share platform slots proportionally.
  Waiting clients carry forward. The model assumes they do not abandon the queue.
- Profile reinvestment replenishes the spending balance from positive margin.
  Cash ranks 36-month net contribution. Score adds 12 discounted months with no
  new spending or acquisition. Early insolvencies stop and retain their actual cash
  loss. No FX conversion, regime change, taxes or fixed overhead is modelled.

Each portfolios/NAME folder has an interactive report, profile and evidence snapshots,
experiment, summary, markets.csv (one row per plan and seed) and segments.csv (one
row per plan, seed, region and segment at the operating horizon). Revenue and acquisition
are cumulative. Active, waiting and MRR are closing balances. Responses sums monthly
pressure. Compare against baseline on matched seeds. Before acting, test unseen seeds
and replace assumptions with measured segment evidence.
