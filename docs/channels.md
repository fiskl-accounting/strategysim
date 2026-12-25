# When does an accountant channel change the product decision?

Run `python -m examples.compare_channels --export runs/channels.json` from the
project root. The script adds synthetic rules to [the accounting example](accounting.md),
prints a controlled comparison and saves the full editable scenario. Run
`python -m strategysim runs/channels.json --output runs/control` to inspect it.
Only Fiskl's R&D allocation changes between columns. All eight rivals follow baseline.

## Month 36 Fiskl accounts, seed 42

| Rules | Balanced | Collaboration | Tax | Half collaboration, half tax |
| --- | ---: | ---: | ---: | ---: |
| Original | 5991.5 | 5888.8 | 5946.4 | 5930.5 |
| All | 6091.2 | 7183.1 | 6596.6 | 7618.4 |
| All except referrals | 6220.8 | 6880.2 | 6813.8 | 7401.4 |
| All except migration cost | 6160.9 | 7236.8 | 6651.1 | 7697.1 |
| All except minimums | 6436.6 | 6607.0 | 6352.2 | 6499.0 |

The split clears two thresholds. Fiskl starts at 0.70 for collaboration and
0.60 for tax. Accounting firms require 0.75 collaboration and domestic SMEs
require 0.65 tax. Collaboration alone leaves domestic SMEs out of reach.
When the thresholds are removed, collaboration alone beats the split.
Before drawing a roadmap conclusion, check lost deals for evidence that
buyers actually reject a product below a particular level. All scores,
thresholds and rates here are invented. Seed changes test growth noise only.

## Optional segment rules

Each field belongs on the target segment. Omitted fields preserve prior behaviour.

- `minimum_capabilities` maps capability names to inclusive floors from 0 to 1.
  All must pass after this month's scheduled releases. The rule applies to
  search, referrals and reviews, including renewals. Existing accounts can stay
  until review and can still refer others. If no vendor qualifies, the outside
  option takes all reviewed and searching demand. In scenarios with floors,
  `segment_months.csv` shows closing eligibility and pipe-separated missing keys.
- `switching_cost` is a nonnegative one-off USD cost perceived by a subscriber
  considering a different vendor. Price sensitivity applies to the new monthly
  price plus one twelfth of that cost. No vendor receives the fee. The existing
  switching bonus still applies to renewal. Leaving for the outside option
  carries no fee, so higher costs can also increase cancellations.
- `referral_source` names one source segment per target. Each opening source
  account recommends its own vendor at `referrals_per_account` leads per month,
  optionally multiplied by the vendor's current `referral_capability` score.
  Only active, eligible destinations participate. Scale leads proportionally
  to fit the non-searching outside pool after growth. Each lead chooses between
  that vendor at full awareness and no purchase using the usual fit, marketing
  and price terms. Declines stay outside. Direct search draws from a separate
  pool. New subscribers start generating leads next month.

Inspect `market_months.csv` for source and capped leads, and `customer_flows.csv`
for `referral` and `referral_declined` counts. Referrals assume no commission,
exclusive exposure within a month and no persistent record of prior approaches.
Accounts are fractional expectations. The model does not track unique clients
across firms or months.
