# Equal-budget distribution experiments

Run three independent strategies and replay their quarterly decisions.

```sh
python -m strategysim.growth scenarios/distribution.json scenarios/growth.json --output runs/growth
python -m strategysim.growth runs/growth/deal.json runs/growth/limits.json \
  --replay runs/growth/decisions.json --output runs/growth-replay
```

Each starts with $200,000 in cash and no clients. They share the
[v0.7 unit economics](distribution.md), including 50 clients per firm,
80% uptake, six-month migrations and a 20% partner discount. Here the
business and firm counts emerge from acquisition spend. The v0.7 starting
counts are ignored. Set one-off project costs to zero. Numbers are synthetic.

## Monthly sequence

1. Pay acquisition costs from spendable cash, capped at $12,000 per month.
   Direct spends all on businesses, accountant all on firms and hybrid half
   on each. CAC is the expected price per win including failed sales. Each
   $200 buys one direct signing after one month. Each $2,000 buys one firm
   after three months. Fractional cohorts are expected values.
2. Apply monthly churn to active accounts. A firm exit also removes its
   waiting and scheduled clients. Add new signings, release the first
   migration batch immediately on signing and spread the rest evenly.
3. Share 120 activation slots per month in proportion to ready demand,
   including earlier backlogs. One slot means one business in either route.
   Pending signings and future migration batches are separate from waiting.
4. Charge a full month on activated clients. Deduct service, migration,
   revenue share and active firm support. Add 50% of positive operating
   contribution to next month's spending pool. Retain the remainder as
   cash. Operating losses reduce spending power. Stop if cash goes negative.

Rank by closing cash minus initial cash, equivalent to cumulative channel
contribution. No value is assigned to remaining pipeline or future renewals.
No borrowing, common overhead, capacity expansion cost, market saturation,
waiting-list abandonment or shared demand between strategies is modelled.
The comparison assumes direct and partner clients take equal onboarding effort.
A fixed acquisition policy keeps spending through the last month even if
those orders cannot close in time. Compare closing MRR and backlog alongside cash.

## Example outcome over 36 months

| Route | Spend | Contribution | MRR | Paying | Ready backlog |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | $432,000 | $755,642 | $65,727 | 1,643 | 0 |
| Accountant | $432,000 | $997,835 | $102,567 | 3,205 | 3,226 |
| Hybrid | $432,000 | $1,205,015 | $107,353 | 3,182 | 781 |

At this sales limit every strategy funds $232,000 beyond the initial budget.
With reinvestment disabled the accountant route earns $1,271,476 and ends
at the same MRR as with reinvestment. Extra sales cannot clear the queue.
The paced policy caps orders at expected steady-state throughput before
attrition. At 120 slots it cuts hybrid spend to $345,600 and increases
contribution to $1,220,241, with ending MRR of $104,385.

- summary.csv and months.csv report cash, pipeline, billing and acquisition.
- sensitivity.csv varies capacity, spending rule and reinvestment together.
- capacity.csv compares 1–240 monthly slots at the configured reinvestment rate.
  With the default inputs, fixed spending favours direct through 83 slots,
  hybrid from 84 through 165 and accountant above that. Under pacing the
  corresponding crossover points are 75 and 160. These are conditional
  comparisons at equal capacity, excluding the cost of adding capacity.
- decisions.json, deal.json, limits.json and manifest.json support replay.

## Let different models compete

The [market tournament](tournament.md) places CEOs in one shared market.
The growth experiment instead gives each entrant the same isolated starting
conditions and scores their spending decisions. Each quarter the model gets
the same contract, its balances and its last three monthly rows. It sets
direct_share and spend_fraction in [0,1] and supplies a short rationale.
Its unallocated spending fraction stays available. Fixed controls run offline.

The optional Bedrock adapter works in both commands. Install the extra, select
a configured AWS profile and region, and use Converse-compatible model IDs
or inference profiles available to your account. For an IAM Identity Center
profile, sign in with the AWS CLI first. Use a role with permission to invoke
only the intended models. Keep credentials out of scenarios and logs.

```sh
python -m pip install '.[bedrock]'
export AWS_PROFILE=simulation
export AWS_DEFAULT_REGION=eu-west-2
aws sso login --profile "$AWS_PROFILE"
python -m strategysim.growth scenarios/distribution.json scenarios/growth.json \
  --entrant "alpha=bedrock:${MODEL_A}" --entrant "beta=bedrock:${MODEL_B}" \
  --max-calls 24 --output runs/model-growth
```

Set MODEL_A and MODEL_B to distinct supported IDs before running. Other
entrants can use openai, anthropic, gemini or ollama with the credentials
described in the tournament guide. For 36 months there are up to 12 requests
per entrant. The default cap is zero. It counts calls, not money or tokens.
Only send authorised data. A failed response stops the run. Decisions for
completed entrants remain on disk. Replay with the same inputs and version.
Pin model versions and repeat trials before drawing conclusions.

See the [AWS credential chain](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)
and [Converse API](https://docs.aws.amazon.com/boto3/latest/reference/services/bedrock-runtime/client/converse.html).
