# Direct acquisition versus accountant portfolios

Run from the repository root. The second command creates an offline HTML
report with selectors for uptake, discount and rollout duration.

```sh
python -m strategysim.distribution scenarios/distribution.json --output runs/deal
python -m examples.distribution_report runs/deal
```

The [editable assumptions](../scenarios/distribution.json) are synthetic.
Copy them into private/ for company data. Choose a new output directory for
each run. Change the trial count and seed with `--trials` and `--seed`.

## The question

What is a signed portfolio worth? The two routes have equal potential reach,
different acquisition budgets and no new prospects after signing. This
standalone comparison conditions on winning the accounts. The competitive
market engine separately estimates which vendors win new business. Do not
add these clients to the referral ledger without removing overlapping demand.

| Route | Initial acquisition | Activated | Month 36 paying | Payback | 36-month contribution |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | $200,000 | 1,000 | 589 | Month 6 | $835,089 |
| Firms, 80% over six months | $40,000 | 792 | 536 | Month 5 | $555,425 |
| Firms, 100% over six months | $40,000 | 990 | 669 | Month 5 | $712,679 |
| Firms, 100% immediately | $40,000 | 1,000 | 656 | Month 2 | $768,695 |
| Firms, 100% over six months at list | $40,000 | 990 | 669 | Month 4 | $932,312 |

The first three partner cases give clients a 20% discount. At full uptake,
the six-month rollout supports an 8.85% discount at parity. Immediate uptake
supports 14.35%. With 80% uptake over six months, the 20% discount requires
at least 73 potential clients in each of 20 equal portfolios to match the
original 1,000 direct customers. This increases potential reach. Holding
portfolio size fixed instead, direct CAC would have to rise to about $480.

## How the ledger works

- At signing, charge $200 per direct customer or $2,000 per firm, plus any
  one-time route-specific investment. These are USD cash outlays. All direct
  customers activate in month one. Firms pay no separate practice fee.
- Each of 20 firms has 50 distinct potential clients. Each surviving firm
  activates an equal portion of its target each month during rollout.
  Only activated clients generate fees. Migration costs $10 per activation.
- From month two, firm exits remove all their active clients and future
  migrations before billing. The monthly firm hazard is 0.4%. Then existing
  clients cancel at 0.8% per month for partners or 1.5% direct. New clients
  receive a full month of billing. Later cohorts have less exposure to churn,
  which can raise closing customers even as revenue falls.
- Bill $40 direct or $32 discounted. Any revenue share is a separate expense
  on discounted billings, zero by default. Service costs $3 per client-month
  plus $50 per active practice-month. Contribution is undiscounted billings
  less these costs, migration, acquisition and configured investment. Common
  overhead, taxes, funding costs and reinvestment of savings are excluded.
- Payback is the first nonnegative closing balance. A blank means it was
  never reached. Effective CAC divides acquisition spend by gross activations.
  It excludes service, migration and investment. Costs alone do not change
  conversion or retention. Pair any portal investment with explicit assumptions
  about its effect.

## Outputs and limits

summary.csv and months.csv show the expected-value comparison. Separate stress
cases replace random exits with zero, one or five departures at the start of
month 13. Compare each stress with the no-exit case. Losing one firm costs
about $22,357 in contribution by month 36. Five departures cost $111,786.

sensitivity.csv contains a grid of migration, uptake and pricing assumptions.
metrics.json gives base-case parity thresholds. Negative allowable CAC or
discount and uptake above one indicate infeasible terms. A blank indicates an
undefined threshold or no positive marginal return. The model assumes all
other parameters stay fixed. A lower price may change uptake in practice.

risk.csv samples independent, whole-firm exits with 10,000 trials by default.
Individual cancellations remain expected values. Trial percentiles capture
only exit timing, excluding variation in firm size, client mix, conversion,
market shocks and correlated exits. The same seed reproduces the draws.
