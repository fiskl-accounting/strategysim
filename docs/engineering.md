# Where should engineering invest over the next 12 months?

Use a checkout of this version and Python 3.10+. No installation, API key or AWS
access is needed. Replace output paths with fresh directories for each run.

    python3 -m examples.engineering run --markets 200 --start 19001 --output runs/main
    python3 -m examples.engineering template > runs/alternative.json
    python3 -m examples.engineering run --markets 200 --start 19001 --config runs/alternative.json --output runs/test

Edit the template before the second command that runs the simulation. Compare paired
differences on identical seeds. All results use synthetic inputs in USD. Never infer
real vendor performance or company valuation. Company and segment inputs come from
scenarios/accounting.json. The study saves the underlying scenario, rival assignments,
effort and feature definitions in design.json. Keep config.json to replay with this code.

## Controlled engineering study

Each seed has five counterfactual worlds. Each world shares a single subscription
market among Fiskl, QuickBooks, Xero and Sage over 20 quarters. All start with
$400,000 and 2,000 accounts. Each spends $12,000 monthly on engineering and
$8,000 on marketing when affordable. Prices stay at $40. The three rival roadmaps
are fixed. Each seat reweights marketing quarterly towards its relative product
strengths. This is a rule-based test of changing Fiskl's roadmap alone. It does
not call live models. Acquisition means building a trial flow and import wizard,
not transferring payroll to advertising.

The template defines five named queues. Start with the selected queue, in order.
One project can be in development at a time. A quarter need not end for work to ship.
The team may start another first-year item through month 12. An unfinished item
carries over, delaying the same follow-on maintenance and enhancement backlog
for everyone. New features apply before customer decisions in the launch month.
Unstarted first-year items expire at month 13 and appear in the dropped column.
A launch in month 13 does not count towards first-year profit.

The sample team is three seniors, two juniors at 55% effective throughput and one
designer. Reserve 22% of senior capacity for review and 30% of team time for upkeep,
then deduct uniform monthly interruptions of 0–20%. Implementation, review and design
are parallel workstreams with separate requirements in person-months. All must finish.
Unused capacity does not roll forward. A further month for release checks follows.
The explicit R&D budget already includes maintenance. No second salary cost is added.
Headcount changes test throughput at fixed cost, not hiring economics. Rival teams
keep default capacities. All estimates are assumptions to replace with team data.

Each seed varies outside segment size by 65–135% of baseline and quality sensitivity
by 75–125%. Monthly growth shocks vary by ±35%. Project effects are 55–145% of
their design values times configurable impact multipliers, shared across vendors.
Capabilities cap at 1. Conversion gains multiply awareness by one plus cumulative
conversion increments. A practice creates up to the configured referrals per month
across four non-practice segments, scaled by collaboration and segment noise of
50–150%, limited by available prospects. Referrals are leads, not paying customers.
This model does not include the separate Studio migration queue or tax blackouts.

## Scoring and interpretation

Profit is revenue less fixed, variable, marketing, engineering and support costs.
Use it as a simplified cash-flow proxy. Each month's profit is discounted to month
zero at 1% per month by default. Terminal value at month 60 sums another 24 discounted
months of continued competition. Marketing mix, prices, payroll and normal operations
continue. Already scheduled releases land. Unfinished or speculative projects earn no
automatic credit. Discount the terminal value back 60 months once before adding it
to the first five years. There is no perpetuity, revenue multiple or added cash balance.
Set tail_months to zero to remove continuation.

Read summary.csv for averages and paired.csv for differences against balanced by seed.
tournaments.csv contains all four seats, rollout months and terminal components.
yearly.csv contains cumulative profit, cash and monthly recurring revenue by year.
Best plan compares Fiskl with its own alternatives. Vendor wins compare it to other
companies. A plan can win the first comparison but rarely beat the market leader.
Check month 12 delivery, downside, median and win counts before interpreting the mean.

## Interpreting v0.20 results

Parameter draws now use a separate random stream from monthly demand shocks.
Repeat earlier baselines and alternatives together. The same seed in v0.19 and
v0.20 represents different markets. Old templates remain valid. Two optional
settings support targeted comparisons.

- Set `vendor_impact` to `{"fiskl": {"auto_coding": 1.5}}` to multiply just
  Fiskl's execution of that project. Each local factor ranges from 0 to 3 and
  defaults to 1. The existing impact setting affects every company. Effective
  awareness caps at 1.
- Set `minimum_gain` to the smallest absolute present value change in USD that
  would justify switching plans. The default zero applies no business hurdle.
  Choose this threshold before running a study.

Seats operating at month 60 rank ahead of failed seats, then by present value
rounded to cents. Annual rows after closure retain cash and cumulative profit
with zero MRR and active false. No liquidation or funding penalty is estimated.
All-failed markets award no wins. Joint first places get a separate count per
tied plan. Regret remains the raw dollar gap to the largest financial value.
Summaries sort by failure count then mean value. No automatic value verdict
is issued when either side fails in any matched market.

The approximate interval is the mean paired gain plus or minus 1.96 times its
sample standard deviation divided by the square root of the market count.
Below 30 markets the interval is exploratory and the report withholds a verdict.
An interval must lie entirely beyond the positive or negative decision threshold
for a directional verdict. The 10th and 90th percentiles describe individual
market outcomes. Neither measure captures uncertainty about the model itself.

Available feature funding is spend after upkeep and outstanding debt divided
by the usual feature budget, capped at full capacity. The team time reserve
remains separate. Work below 1e-10 person-months is treated as complete.
Idle months count funded months without queued work through month 60.
Unreleased items include delayed launches beyond the continuation horizon.
The manifest records Python, Git revision and tracked edits when available,
plus SHA-256 hashes of the seven study files. Retain the checkout if edited.

## Separate interactive five-year boardroom

    python3 -m examples.boardroom benchmark runs/control --five-year
    python3 -m examples.boardroom start runs/interactive --five-year

Follow [boardroom handoff](boardroom.md) for independent seats. This mode keeps
quarterly pricing, targeting and roadmap choices open. It uses generic capability
milestones rather than the named project queues or extra referral model above.
At full feature funding, each milestone requires 10 implementation, 2 senior review
and 2 design months, constrained by the scarcest resource. R&D net of maintenance
and debt funds up to $9,000 monthly of feature work. Partial progress persists per
capability. Completed milestones add 0.065 after a month of release checks. No
continuous quality gain is added. The last price and ordinary baseline spending
continue for 24 months after quarter 20. Surviving firms rank first by discounted
value. Rotation points in this mode are USD present values. Legacy --quarters 20
alone keeps the original competitive scoring. Never assume permission for paid APIs.
