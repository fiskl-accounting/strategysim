# Funding a strategic investment

Run from the checkout with Python 3.10+ and a fresh output directory.

    python3 -m examples.strategy benchmarks/saas/helpdesk.json scenarios/lifecycle.json scenarios/strategy.json --output runs/strategy

Use --check in place of --output and its path to validate. For a quick run add
--markets 10. Copy [strategy.json](../scenarios/strategy.json) to customise it.
Use any direct-only [rate card](saas.md) with matching quantity levels in the
[lifecycle design](lifecycle.md). The strategy schedule replaces its campaigns.
The legacy new_payers, take_up and campaign_months fields have no effect on
strategy outcomes. Optional baseline_monthly_payers defaults to zero and adds
the same paying accounts to all plans every month at paid_cac.

## Project rules

- Set annual_budget as a ceiling in USD and funded_months within the study.
  Each plans entry lists project IDs. The control hold has zero project spend.
  IDs use lower-case letters, digits and underscores, starting with a letter.
- Each project needs a label. Annual cost equals staff times annual_pay_each
  plus other_annual_cost. Include marketing and sales overhead here. All fixed
  costs start in month one and accrue monthly even if delivery fails.
- success is a probability drawn once per project per market. Every project
  in requires must be in the plan, launch earlier and succeed. Benefits start
  at 1/ramp in month launch and rise linearly to full impact over ramp months.
  Funding expiry stops spending and all ongoing effects, including billing.
  Acquired or saved customers remain, subject to subsequent churn.
- Supply each effect as a constant or [low, high] uniform range. Effects and
  successes are independently sampled and shared across plans by project ID.
  Base market rates are also shared. Account counts are expected values.

| Effect | Meaning at full ramp |
|---|---|
| paid_accounts_per_rep | Incremental monthly paying accounts per staff member, with no additional CAC |
| churn_reduction | Relative reduction in normal monthly churn, compounded across projects. Early loss stays separate |
| extra_upgrade, extra_downgrade | Additive changes to monthly probabilities of moving one quantity level |
| adoption, fee_per_unit, cost_per_unit | Provide all three. Share of current units using a feature and monthly revenue and delivery cost per adopting unit |

Feature fees and costs add across projects. Adoption is averaged across each
account's units. Churn and quantity effects apply across the whole book, so
enter population-wide estimates. A change in price and quantity in the same
month is recorded as a single net MRR movement per transition. NRR measures
the original cohort from inception, excluding all later signups.

## SupportDesk experiment

    python3 benchmarks/saas/strategy.py --output runs/strategy-suite

The fictional company starts with 4,000 teams and 29,200 seats. Each project
uses USD 312,500 per year. Sales assumes two hires at USD 120,000 each plus
USD 72,500 overhead. Success probabilities are 90% for sales, 85% for retention
and 75% for AI. These assumptions are illustrative. Each row below reuses the
same 1,500 market seeds. Values are rounded mean cumulative contribution gains
over hold in thousands of USD. Variable AI delivery is charged separately.

| Study | Month | Sales | Retention | Assistant |
|---|---:|---:|---:|---:|
| Annual funding | 12 | -163 | -243 | -172 |
| Annual funding | 36 | +747 | -118 | -325 |
| Stop funding and effects after month 12 | 36 | +491 | +63 | -194 |
| Free assistant | 36 | +747 | -118 | -1,249 |
| Half sales productivity | 36 | -95 | -118 | -325 |
| 60 baseline paid signups per month | 36 | +747 | +46 | -126 |

Inspect report.md and findings.json, then markets.csv for each draw and
pairs.csv for paired differences. first_market.csv traces one seed monthly.
The research.zip archive includes those files and all inputs for replay.

The model subtracts service, delivery, acquisition and investment costs from
monthly billed revenue. It omits discounting, terminal value, financing,
competitive reactions and price elasticity. No lead supply limits sales.
Validate attainable sales throughput and willingness to pay before committing.
