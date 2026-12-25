# How much should a vendor invest in accountant collaboration?

The [accounting scenario](../scenarios/accounting.json) isolates product fit. Nine vendors each start with 2,000 accounts, $400,000 cash, a $40 monthly price, equal visibility and $12,000 monthly R&D. All inputs are synthetic. Numerical ratings illustrate different product profiles. They have no empirical basis as vendor comparisons or commercial forecasts.

## Buyer preferences

Weights are percentages of the product component of customer choice. Price, visibility, advertising, the option to abstain and switching costs are separate terms.

| Segment | Automation | Multicurrency | Bank feeds | Collaboration | Tax | Invoicing | Reporting |
|---|---:|---:|---:|---:|---:|---:|---:|
| Freelancers | 10 | 5 | 10 | 5 | 10 | 50 | 10 |
| International SMEs | 15 | 40 | 15 | 5 | 5 | 10 | 10 |
| Accounting firms | 15 | 5 | 10 | 40 | 15 | 5 | 10 |
| Domestic SMEs | 10 | 0 | 20 | 10 | 35 | 5 | 20 |
| Startups | 40 | 5 | 10 | 5 | 5 | 5 | 30 |

Accounting firms count as individual subscriptions. One practice does not yet generate multiple client accounts. Tax is a generic capability with no country-specific eligibility checks.

## Economic rules

Declare a unique list of capability_names. Each company supplies capabilities scored from 0 to 1. Each segment supplies preferences over the same keys summing to 1. Product fit equals the sum of score times preference across capabilities. Fit replaces quality in the [choice calculation](economic-design.md) for both new buyers and subscribers who reconsider. The reported company quality becomes the simple mean for display only. Without capability_names, the original scalar quality rules apply.

Each month's R&D produces a single gain of rd_efficiency × ln(1 + rd / rd_scale). Allocation shares divide this gain. It arrives after rd_delay months, so month 1 investment affects buyers in month 4 by default. Scores are capped at one. Spending on a saturated capability yields no further gain and stays charged. A concentrated strategy can therefore waste resources. The default splits R&D equally. To test another split, add this field to the top level of a local copy of the scenario.

```json
"policies": {"fiskl": {"automation": 0.5, "collaboration": 0.5}}
```

Omitted capabilities receive zero under an explicit allocation. The shares must sum to 1. Python policies can also return a Decision with rd_allocation. Policy observations expose each segment's preferences and competitors' released scores. Outstanding rival investments remain hidden.

## Reproduce the experiment

Run `python -m examples.compare_accounting` from the project root. This compares five policies for Fiskl over 36 months using the same 20 seeds per policy. Rivals split their budgets evenly. Mean expected accounts are rounded here.

| R&D strategy | Accounting firms | All segments |
|---|---:|---:|
| Equal allocation | 1,034 | 5,994 |
| Collaboration | 1,193 | 5,891 |
| Automation | 1,011 | 5,958 |
| Multicurrency | 957 | 5,677 |
| Half collaboration, half automation | 1,125 | 6,029 |

Seeds vary market growth only. To test sensitivity, the script also varies the collaboration weight for accounting firms, rescaling the other preferences proportionally. At seed 42 the split strategy gains 36 total accounts over equal allocation at 40% weight and loses 15 at 20%. Empirical preference estimates would be needed before drawing a business conclusion.

Use capability_months.csv to trace spending and delayed delivery. Use segment_months.csv for closing fit, accounts and MRR. Both include opening state. customer_flows.csv distinguishes transfers from new purchases and cancellations.

## Product references

Vendor pages informed the choice of capability categories. Coverage varies by plan and jurisdiction. The pages provide no numerical model inputs.

- [Fiskl](https://fiskl.com/features/fiskl-ai/)
- [QuickBooks Online](https://quickbooks.intuit.com/uk/ai-accounting/accountants-comparison/)
- [Xero](https://www.xero.com/uk/ai-in-accounting/jax/)
- [Sage Accounting](https://www.sage.com/en-gb/sage-business-cloud/sage-accounting/)
- [Zoho Books](https://www.zoho.com/uk/books/)
- [FreshBooks](https://www.freshbooks.com/en-gb/pricing)
- [FreeAgent](https://www.freeagent.com/pricing/)
- [Puzzle](https://puzzle.io/)
- [Digits](https://digits.com/pricing/)
