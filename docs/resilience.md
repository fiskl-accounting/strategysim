# Seasonal resilience experiment

Use --seasonal on the research CLI for v0.12. The original CLI defaults
remain available to reproduce the earlier experiment. The new series
replaces Nova with EU Claude Sonnet 4.6 using a 4,096-token thinking budget within the 16,384-token output ceiling. Haiku 5.5
uses its EU profile and GPT-5.6 Luna still requires explicit global routing,
potentially outside the EU. All three output ceilings are 16,384 tokens.

## Matched markets

Each trial uses one seed, starting at --seed (default 1) and incrementing
by one. All entrants and controls face the same path. Quarterly draws
are independent and visible only when the quarter starts. At purchase,
firm CAC is $1,500/$2,000/$3,000 and direct CAC $150/$200/$250.
A shared 15% shock probability raises both by 50%. Expected uptake is
5/15/25/40 businesses per new practice before 0/10/20% migration loss.
Signing delay is 2/3/5 months. Purchases keep their original terms.
These illustrative distributions are not estimated market probabilities.

Month 1 is January. In December and January the example practice channel
has no activation capacity. It can still sign firms and queue migrations.
Outside that window practices can activate 120 businesses per month in
aggregate. Direct onboarding bypasses this queue. Combined activations
still share 120 platform slots, or 160 after a $30,000 upgrade with a
three-month lead time and $1,000 monthly running cost once deployed.

Each CEO chooses one staffing policy per quarter. A staffed month costs
$6,000 and adds up to 60 practice-side slots for pre-authorised businesses.
No staffing is purchased during the 12-month discounted runoff. Platform
maintenance and blackout months continue. Staff fees reduce operating
cash and hence future acquisition budgets. Early insolvency ends play.

* none leaves migration with the practices
* seasonal buys cover for every blackout month
* booked buys blackout cover only with at least 60 managed clients waiting
  at month opening, before new arrivals
* dedicated pays every month in the chosen quarter

The default live scenario assumes all 60 assisted slots can be filled if
there is enough demand. No staff can override partner sign-off. The offline
study also tests 0 and 30 usable slots at the same fee. Change the Market
defaults for different calendars or staffing prices. Service is available
without recruitment delay or minimum contracts, an optimistic assumption.

## Offline replay

From the repository root use a completed v0.11 series ZIP.

```sh
python -m examples.staffing runs/research11/results.zip --output runs/staffing12 --seeds 100
python -m examples.research_lab baseline --seasonal --output runs/controls12
```

The paired study applies six historical Luna and Haiku schedules to
100 market paths each, changing staffing policy for the entire horizon.
It preserves allocation fractions and requested upgrade dates. The
upgrade is skipped if unaffordable and actual spending varies with cash.
Deltas compare against no team on the identical schedule and seed.
The p10 column is the ascending observation at zero-based index n//10.
The six schedules share seeds. Do not treat the rows as independent
estimates of real-world success. No fresh inference occurs here.

## Live series

Use default AWS credentials. Review and apply the generated IAM permissions
before the first run. A new model may need separate account activation.

```sh
export SIM_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
mkdir -p private
python -m examples.research_lab policy --seasonal > private/research12.json
python -m examples.research_lab check --seasonal --global-luna
# Optional one-call Sonnet diagnostic
python -m examples.research_lab smoke --seasonal --sonnet-only --max-calls 1
python -m examples.research_lab smoke --seasonal --global-luna --max-calls 3
python -m examples.research_lab run --seasonal --global-luna --output runs/research12 --repeats 3 --max-calls 114 --retry-invalid
```

Smoke uses three separate paid requests. The series plans 108 calls plus
up to six invalid-decision retries. Resume with --resume and a new call
allowance on the same output folder. Keep results.zip private.

Per seed compare four policies (direct, firms, hybrid and adaptive), two
upgrade settings (never or Q1) and four staffing settings. Adaptive switches
to direct when managed CAC plus migration reaches direct CAC or opening
managed backlog exceeds 360. The highest of these 32 scores is a hindsight
reference. Standings give the worst result, sample deviation, mean gap
and strict wins against this reference. Variation mixes model and market
effects. More seeds are needed to assess tail risk.
