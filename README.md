# StrategySim

StrategySim lets companies compete for subscriptions in a shared market. Assign a strategy to each company, advance the market month by month and inspect the resulting customer movements and cash flows.

The demo uses six fictional vendors and three customer segments. All assumptions are illustrative. The model has yet to be calibrated against observed business outcomes.

## Try a 36-month experiment

Use Python 3.10 or later from the project root. The simulator has no third-party runtime dependencies.

```sh
python -m strategysim scenarios/demo.json --seed 42 --output runs/control
python -m strategysim scenarios/demo.json --seed 42 --output runs/experiment \
  --policy challenger=preserve-cash --policy budget=price-cut
python -m unittest discover -s tests -v
```

The second run changes two firms at once. To measure the effect of one decision, change only one policy and keep the seed fixed. Each run writes reports into its output directory, replacing reports of the same name. Use separate directories for comparisons.

## Strategies

| Policy | Monthly decision |
| --- | --- |
| baseline | Keep price and planned budgets within available cash. |
| price-cut | Charge 80% of the original price from month one, including renewals. |
| rd-shift | Move half the marketing budget to development. |
| preserve-cash | Gradually reduce discretionary spending below three months of fixed costs. |

Set a top-level JSON field such as `"policies": {"challenger": "rd-shift"}` or pass repeated `--policy` flags. Command-line values override scenario defaults. Unassigned companies follow baseline. For a custom Python policy, pass a function accepting a detached observation and returning a Decision to the assignments dictionary in strategysim.policies.decide. The engine collects all decisions before updating the market.

## Reports

- company_months.csv records opening state and subsequent monthly customer counts, costs, receipts, recurring revenue and cash. An insolvent vendor has a final exit row with the funding gap and no later operating rows.
- market_months.csv reconciles subscribers, unserved accounts and entrants by segment.
- customer_flows.csv records origin, destination and reason, including customers who stay.
- manifest.json records the scenario digest, seed, selected policies, duration and version.

See [economic assumptions and limits](docs/economic-design.md). Accounts represent expected cohort sizes, so fractions are intentional. This version uses one blended price per company and rule-based decision policies. The seed controls market growth shocks.

## Local research

Keep confidential inputs under private/ and outputs under runs/. Both are ignored by Git. Review staged changes before sharing. Only the fictional demo is included in this repository.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow. StrategySim is distributed under the [MIT Licence](LICENSE).
