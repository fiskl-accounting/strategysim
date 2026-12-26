# Acquisition and migration support across 500 new markets

Run from the project root with Python 3.10+. No model credentials or live data needed.

    python -m examples.holdout --output runs/holdout-013

The default reproduces this report. For a new experiment choose a disjoint range with
`--start` and `--markets` and an unused output directory. The CLI excludes seeds below
10001. Keep a register of later ranges to avoid reusing them.

## Design fixed before the run

We carried forward the [v0.12 assumptions](resilience.md) and all 32 controls unchanged.
Seeds 10001–10500 are separate from the three CEO trials and earlier staffing study.
For each path we ran every strategy with 60, 30 and zero usable assisted slots.
That is 48,000 runs on 500 independent paths. Delegation levels share the same markets.
No AI CEOs participated in this test.

The primary comparison at full delegation holds Q1 investment and booked staffing
constant and changes the channel rule alone. Each quarter the adaptive rule spends
on direct sales when the opening managed queue exceeds 360 or when firm acquisition
cost divided by expected successful clients plus $10 per migration reaches direct
acquisition cost. Otherwise it buys firms. The control always splits spend equally.
Both start with $200,000 and have the same $12,000 monthly acquisition ceiling.

Booking is a proxy. It buys $6,000 of cover in December or January only when at least
60 managed clients were waiting at the previous close. There is no advance reservation
ledger. Delegation limits throughput independently of queue size. Each policy changes
later budgets and queues. Paired differences include these knock-on effects.

## Findings in simulated USD

Score is 36-month net cash contribution plus 12 months of discounted runoff.
Each row changes one choice from adaptive acquisition with a Q1 upgrade and booked help.
Positive differences favour that combined strategy. Figures are rounded from [paired results](holdout-paired.csv).

| Alternative at full delegation | Wins / ties / losses | Mean gain | Median gain | 10th to 90th percentile |
|---|---:|---:|---:|---:|
| Equal split | 491 / 0 / 9 | $361,751 | $368,329 | $144,584 to $594,879 |
| Direct | 480 / 0 / 20 | $422,377 | $416,764 | $110,622 to $744,104 |
| Firms | 497 / 2 / 1 | $588,056 | $566,672 | $336,689 to $866,261 |
| No team | 394 / 22 / 84 | $25,084 | $15,488 | −$3,388 to $65,225 |
| Every blackout month | 315 / 0 / 185 | $835 | $6,000 | −$20,901 to $20,428 |
| Year-round team | 470 / 0 / 30 | $220,557 | $172,637 | $42,114 to $371,262 |
| Skip upgrade | 247 / 0 / 253 | $15,174 | −$1,356 | −$59,767 to $113,912 |

The primary strategy averaged $1,745,787 versus $1,384,036. Neither went insolvent.
Of the $361,751 advantage, $168,654 came from the first 36 months. The balance depends
on the runoff model. Monthly recurring revenue finished $17,346 higher on average.
Switching also beat an equal split in 462 markets without either investment.

| Usable slots | Booked vs no team, wins / ties / losses | Average score gain | Average 36-month contribution gain |
|---|---:|---:|---:|
| 60 | 394 / 22 / 84 | $25,084 | $10,752 |
| 30 | 295 / 22 / 183 | $5,415 | −$2,054 |
| 0 | 1 / 22 / 477 | −$15,851 | −$15,898 |

At half delegation the payoff depends on future income. At zero the isolated win
(seed 10215) comes from changed spending and downstream customer mix despite lower
cash contribution. No assisted work was delivered. Without an upgrade, booked help
at full delegation added $34,433 versus no team. Do not sum these interacting effects.

The run directory contains design.json, three market ledgers, summary.csv and paired.csv.
Differences under half a cent count as ties. Insolvent runs are retained with the engine's
early-stop score. Percentiles describe variation across simulated markets. These are
fresh draws from the same assumptions, not validation against live outcomes. The rule
sees current expected take-up and costs exactly. Before rollout test with lagged,
noisy estimates and actual practice calendars on a later, untouched period.

## Private calibration worksheet

Aim for 24–36 months covering two busy seasons. Start with the available history and
record missing data as unknown. Separate country, channel, firm size and acquisition
month where sample sizes allow. Keep source extracts private. No client identities,
bank transactions, tax records or credentials are needed.

| Source and grain | Minimum fields | What to estimate |
|---|---|---|
| Finance + CRM, channel/month | Marketing, attributable sales labour, commissions, qualified leads, wins, first paid dates, refunds | Fully loaded cost per first paying direct business and per signed firm, sales lag and common cost shocks. Avoid counting commissions twice. |
| Partner portal, firm intake cohort | Pseudonymous firm key, signed month, eligible client count, invited, consented, data-ready, failed, migrated, first paid by months since signing | Distribution of successful clients per firm including firms with zero uptake. Separate sales delay, migration delay and permanent failure. |
| Onboarding, practice/week | Opening backlog, authorised files ready, new requests, completions by team, cancellations, deferral reason, unavailable weeks, hours, rework | Seasonal windows, delegation share, throughput, ageing and labour cost. Distinguish platform limits from partner delays and weak demand. |
| Billing, channel/cohort/month | Active paying businesses, net recurring revenue excluding tax, discounts, cancellations, firm departures and clients lost with them | Revenue per active business, client churn and firm exit risk separately. Avoid counting firm departures again as independent churn. |
| Operations + finance, month | Service cost per client, partner support hours, migration cost, loaded team and standby cost, upgrade lead time, cost and observed extra slots | Gross margin, cost per completed file, staffing threshold and platform economics. |

Use early cohorts for fitting and reserve the latest complete season for validation.
Compare predicted versus observed activations, queue length, churn, contribution and
recurring revenue by channel. Estimate take-up from mature cohorts with equal observation
windows. Do not use a firm's eventual outcome to decide spending in its signing month.
If assisted onboarding has no history, pilot it with comparable eligible groups and track
90-day paid retention and incremental margin, including idle time. Keep assumed inputs
labelled until observed. The current CLI uses synthetic inputs only.
