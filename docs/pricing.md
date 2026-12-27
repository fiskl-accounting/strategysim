# Monthly subscription economics

Use the [profile workflow](saas.md) with a public preset or a private copy.

    python3 -m examples.profile init private/desk --business benchmarks/saas/helpdesk.json --training-end 2026-06-30 --as-of 2026-12-27
    python3 -m examples.profile run private/desk --segment small --markets 1500 --output private/desk-study

The study compares engineering plans at specified rates. It does not infer how many prospects would accept a new price. Hold and build use the same market draws. Pricing changes revenue and costs for paying accounts only.

## Configure a rate card

Leave pricing as the string flat for the previous monthly price fields. Otherwise supply an object with one rate card for each enabled channel, direct or partner. Here is the pricing field for a single direct channel.

```json
{
  "pricing": {
    "direct": {
      "model": "hybrid",
      "unit": "thousand calls",
      "mix": [[20, 0.50], [120, 0.40], [500, 0.10]],
      "unit_cost": 0.22,
      "base": 25,
      "included": 50,
      "unit_price": 0.40
    }
  }
}
```

Each mix pair contains monthly units per account and its share of paying accounts. Shares must be positive and total one. The unit label is optional. Use consistent USD prices and costs per unit. Every account receives its own allowance and tiers before averaging. The example above bills $25, $53 and $205, averaging $54.20. Average consumption is 108 thousand calls and average overage is 73 thousand. Billing a single account at the mean consumption would understate revenue.

| Model | Additional fields | Monthly list charge per account |
|---|---|---|
| [per_seat](../benchmarks/saas/helpdesk.json) | unit_price | Positive whole seats times price per seat |
| [usage](../benchmarks/saas/developer.json) | unit_price | Measured quantity times unit price, including zero usage |
| [tiered](../benchmarks/saas/tiered.json) | tiers, mode | Graduated marginal bands or one volume rate for the entire quantity |
| [hybrid](../benchmarks/saas/hybrid.json) | base, included, unit_price | Base subscription plus overage above the included quantity |

Tier pairs contain an inclusive upper bound and unit rate. Bounds increase strictly and the last bound must be null. For [[100, 0.50], [null, 0.40]], 100 units cost $50 in both modes. At 101 units graduated costs $50.40 and volume costs $40.40. Volume schedules can lower the bill at a threshold.

## Reconcile the study

- monthly_quotes in findings.json summarises each channel. The rate card in profile.json is authoritative during review. Legacy deal price fields in generated inputs are inactive for rate cards. The aggregate price metric is rejected because a single revenue average cannot identify the rate card.
- markets.csv and first_market.csv include direct_units and partner_units, list_revenue, discount_value, revenue, delivery, service, commission and support. Delivery is unit_cost times all consumed units including allowances. Service is a separate cost per account. Exclude delivery costs from service evidence.
- Revenue equals list revenue less partner discounts. Commissions apply to discounted partner revenue. Net contribution subtracts delivery, service, commissions, partner support, migration, acquisition, payroll, build and running costs from revenue. Competitor spending stays separate.
- All amounts are expected values in USD before tax, without per-invoice rounding. The clock is monthly. There are no annual prepayments, changing seat counts, usage growth or price elasticity. Change mix assumptions to test sensitivity. Follow-up months track the original cohorts with no new prospects.

For a fair comparison of rate cards use identical volume, activation, churn, acquisition and engineering assumptions. Treat results as conditional on the mix and verify the willingness-to-pay assumption separately.
