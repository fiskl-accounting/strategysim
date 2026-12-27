# Choose a SaaS business profile

Start with a flat monthly subscription. The model supports direct prospects,
partners onboarding groups of paying accounts, or both. It simulates four
quarterly intakes, a year of engineering decisions and subsequent follow-up.
A partner represents an organisation that can bring multiple accounts and
lose them together. This may suit agencies or resellers. Affiliate clicks,
individual seat billing and usage-based charges have different economics.

## Try a supported example

Run from a checkout. Choose fresh private folders. Inputs are synthetic USD.

    python3 -m examples.profile init private/agency --business benchmarks/saas/agency.json --training-end 2026-06-30 --as-of 2026-12-27
    python3 -m examples.profile run private/agency --segment small --markets 100 --output private/agency-run

Read study/report.md for the decision and review/audit.json for the evidence
inside private/agency-run. The study directory includes research.zip, the
replay inputs, per-market outcomes, first market ledger and paired comparisons.
Keep both directories private. Empty observations give an assumption-only run.

For a fresh business without a preset, use --name and select channels.

    python3 -m examples.profile init private/myapp --name MyApp --channels direct --training-end 2026-06-30 --as-of 2026-12-27

Use --channels partner for a portfolio channel or --channels direct partner
for both. The default includes both. Choose dates for your actual evidence.
The [calibration guide](profile.md) explains dates, cohorts and approvals.
Run review separately before run if using observations. New and existing
profiles require 20 total exposure units in each partition by default.
Configure min_exposure in profile.json to change that diagnostic rule.
For fractional metrics the denominator is dollars. This floor cannot
establish statistical confidence. Set a meaningful limit for the business.

## Create a reusable JSON preset

Copy a [benchmark](../benchmarks/saas/README.md) into private/. Edit its
name, channels, terms and assumptions before init. The init command copies
the settings once. Further changes belong in the generated workspace.

| Key | Meaning |
|---|---|
| name, pricing | Business name and flat billing. Other pricing modes fail before files are created. |
| channels | Nonempty list containing direct, partner or both |
| terms | Display labels for direct, partner, customers, activation, migration, hold and parallel. Use plural nouns for the first three. |
| deal | Customer economics including businesses, firms, clients_per_firm, monthly_price, partner_list_price, acquisition costs and discount |
| funnel | Trial and billing assumptions, monthly slots and blackout months. New profiles default to no closures. |
| ranges | Low and high bounds for sampled fields. A fixed override removes the corresponding default range unless an explicit range is supplied. |

The generated customers.json uses stable internal field names for replay.
The annual counts businesses and firms determine active channels. A zero
disables its channel. Keep at least one positive. Initialise a fresh profile
when changing channels to regenerate the evidence template. Remove evidence
and estimates for inactive channels. Disabled financial columns stay zero
in common CSV schemas. Project IDs and raw parameters use stable machine keys.
Only enabled plans appear in the comparisons. Each profile retains both
project definitions for editing.

For new profiles the independent partner list price starts at USD 40 before
discount. Set it explicitly or choose zero to share the direct list price.
Legacy designs without the field keep their shared price. Only direct pricing
is fitted from price observations. Changing a fixed value in customers.json
also requires removing any matching sampled range. Change report terminology
in profile.json. Control staffing and project assumptions in investment.json.

## Scope of the decision

Direct-only compares improving trial activation with holding. Partner-only
compares onboarding improvements with holding. Mixed studies also compare
both build orders and parallel work. Renaming a project preserves its
actual model effects. No pricing experiment, retention project or hiring
decision is inferred. The [investment guide](investment.md) documents the
underlying mechanics. The older examples.customers command remains a
separate fixed-reach study with both channels.
