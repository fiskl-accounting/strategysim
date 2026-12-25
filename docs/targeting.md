# Which buyers should Fiskl target?

The v0.6 experiment reallocates a fixed $8,000 monthly marketing budget across
six audiences. Fiskl keeps a $40 base price and splits $12,000 monthly R&D
equally between collaboration and tax before maintenance deductions. Eight
other vendors follow adaptive quarterly policies. All inputs are synthetic.
Each company starts with 2,000 subscribers and identical cash and budgets.
This experiment tests acquisition spending. Product work, commissions,
onboarding, partner discounts and bulk migrations are separate questions.

## Reproduce the comparison

Run from the repository root with Python 3.10 or newer. Choose unused folders.
Use `--markets 2` on both targeting commands for a smoke test.

```sh
python -m examples.targeting --workers 4 --output runs/primary
python -m examples.targeting --workers 4 --targets examples/mixes.json --output runs/mixes
python -m examples.compare_targets runs/primary runs/mixes --output runs/combined
```

The combined results contain 13 strategies × 256 markets × 36 months.
The comparison checks the duplicated control and recomputes wins across the
union. Each results.csv row reports the market draw, cumulative Fiskl profit,
difference from broad, closing monthly recurring revenue, survival, marketing
spend, gross acquisitions by channel and final accounts by audience. Switches
come from other vendors. Direct search and referrals come from the outside
pool. Gross acquisitions can include returning customers. The summary uses
arithmetic means except for win counts, median and empirical deciles of
paired profit differences. A tie earns each tied strategy a win.

| Audience | Starting accounts per vendor | Outside pool | Monthly price at $40 base |
| --- | ---: | ---: | ---: |
| Solo | 650 | 16,000 | $20 |
| Micro, 2–9 employees | 590 | 12,000 | $40 |
| Small, 10–49 | 330 | 6,000 | $72 |
| Medium, 50–249 | 90 | 1,500 | $120 |
| Independent accountants | 240 | 3,000 | $40 |
| Accounting firms | 100 | 1,400 | $80 |

These mutually exclusive groups are modelling choices. A practice counts as
one subscription. Its clients can buy separately. Firms generate 0.105 leads
per month across all four end-user groups before scaling by collaboration.
Independent accountants generate 30% of that rate. Both sources draw from
the same capped non-searching pool. Buyers may decline. No observed Fiskl
conversion rates went into these numbers.

## Read the results

The broad control sends one sixth to each group, so two thirds reaches end
users. Direct sends 80% across the four business groups, partners sends 80%
across the two practice groups. A single-group strategy puts 80% into one
group and splits the rest evenly. The second run adds 90% direct, 50% direct
and two size tilts with 60% in the chosen size band, 20% in the other and
20% in practices. Change the shares in a copy of [mixes.json](../examples/mixes.json)
to try another mix. Keep the broad control. Omitted groups receive zero.

| Allocation | Highest profit out of 256 | Mean 36-month profit | Mean ending MRR |
| --- | ---: | ---: | ---: |
| 90% direct | 152 | $3,106,930 | $234,594 |
| 80% direct | 25 | $3,099,054 | $235,625 |
| Broad | 36 | $3,059,373 | $235,010 |
| Under 10 tilt | 28 | $3,041,012 | $232,134 |
| 10–249 tilt | 5 | $3,040,743 | $232,632 |
| 50% direct | 10 | $2,967,558 | $231,464 |
| 80% practices | 0 | $2,680,440 | $217,401 |

When referral volume exceeded five times the example rates, 80% direct beat
90% direct on profit in 40 of 42 draws. Across all draws each size tilt beat
the other 128 times. Win counts describe these draws only. The ranges are
judgement calls, so the counts are not probabilities for a real market.

## Mechanics and uncertainty

Monthly Decision and quarterly CEO JSON accept optional `targeting` shares
by segment. Shares sum to one. Equal shares reproduce untargeted marketing.
For reach, scale each allocation by the number of segments before applying
the saturation curve. Charge the actual total once. The assumed equal
marketing scales favour diversification when marginal returns fall.
Segment price_multiplier affects choice, switching costs, satisfaction and
billing. Each choice pool splits into strict and flexible buyers according
to strict_fraction. Only strict buyers enforce all minimums. This is a fresh
expected split at each decision, without persistent buyer identities.
The brand signal averages prior marketing lift and satisfaction above or
below neutral over time. It enters next month's log choice weight. The
brand_update rate defaults to zero for existing scenarios.

Seeds 6000–6255 each specify one growth shock path and a shared parameter
draw. Referral multipliers are log-uniform from 0.1 to 10. Other draws are
uniform, with strict share 5–95% at baseline, elasticity 0.35–1.15, brand
update 0.02–0.22, price sensitivity multiplier 0.8–1.25, and separate pool
multipliers 0.5–2 for practices and businesses with 10+ employees. Independent
coin flips trigger a slowdown (months 13–18 with no growth and search down
40%) and a price war (Xero cuts to 80% of starting price for Q5–Q6).
These fictional actions are experiment inputs. The scripts set events at
runtime. Run the example with `--seed N --markets 1` to recreate a draw.

## Calibrate with private aggregate data

Use a local CSV under private/ with the following schema. These rows are
illustrative only. Use matching data for both runs via `--calibration private/counts.csv`.
Outputs include derived rates, so keep them private too.

```csv
segment,metric,source,numerator,exposure
solo,search_rate,,55,1000
micro_2_9,referrals,firms,50,1000
micro_2_9,referrals,independent,15,1000
small_10_49,price_multiplier,,7200,4000
firms,strict_fraction,,45,100
```

Repeated rows pool numerators and denominators before division. Search uses
searching buyers per outside account-month. Review uses reviewed subscriptions
per surviving subscriber-month. Involuntary churn uses forced exits per opening
subscriber-month. Monthly growth uses entrants per opening population-month.
Strict fraction uses buyers requiring all minimums per assessed buyer. Referrals
use leads before conversion per collaboration-adjusted practice-month, for a
named source and target. Price multiplier uses billed revenue divided by the
same account-months at base price. This is a market-wide assumption affecting
every vendor. Omit unknown rows. The sweep varies referral rates and strict
fractions around the resulting estimates, clipping strict fractions at one.
Calibration estimates rates directly. Validate against a separate period
before interpreting the simulation as a forecast.
