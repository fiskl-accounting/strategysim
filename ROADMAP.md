# StrategySim roadmap

Two independent AI agents evaluated the same engineering decision against v0.19.
Both ran the offline study successfully. One favoured a practice onboarding pilot,
the other favoured activation first. Both needed custom drivers to challenge
assumptions. This roadmap prioritises checks that help a new researcher distinguish
reproducible results from credible business evidence.

## v0.20 — Simulation integrity and trustworthy reporting

The controlled engineering study now covers the following review findings.

| Finding | Guardrail | Regression test in tests/test_integrity.py |
|---|---|---|
| Parameter draws reused demand shocks | Separate random streams with paired markets | test_parameters_independent_of_engine_shocks |
| A cash failure could outrank a survivor or disappear from annual totals | Survival first, explicit failure month and five annual rows per seat | test_survival_precedes_value_and_ties_are_explicit, test_failed_company_remains_in_all_years |
| Rounding delayed launches | Clamp negligible residual effort | test_delivery_roundoff_and_continuation_boundary |
| Partial budgets paid for no delivery | Scale work after upkeep and debt | test_fractional_capacity_after_debt_and_upkeep |
| Short queues left hidden idle months and longer queues lost work | Report idle time, expired projects and unreleased work | test_unstarted_projects_and_idle_time_visible |
| A local intervention changed every vendor | Separate shared demand from vendor execution | test_vendor_effect_is_local |
| Small differences appeared decisive | Paired intervals, decision thresholds, explicit ties and valuation reversals | test_uncertainty_and_materiality, test_tied_study_diagnostics_and_manifest |
| Implausible economics went unnoticed | Show acquisition spend, exits, growth, debt and model limitations alongside each result | test_tied_study_diagnostics_and_manifest |

Run the [engineering study](docs/engineering.md) and keep its manifest with the results.
Releases after v0.28 are proposed priorities. Contributions should include a
reproducible counterexample or a measurable acceptance test.

## v0.21 — Configurable experiments and uncertainty

The [JSON workflow](docs/uncertainty.md) covers the following capabilities.
Payroll is an explicit additional expense. Automatic salary modelling remains
part of the engineering economics work.

- Load validated company, competitor, payroll, project and roadmap definitions.
- Support arbitrary strategy sets, explicit comparators and a no-build control.
- Vary uncertain inputs jointly, track rank reversals and identify which measurements could change the decision.
- Add parallel workers, a workflow index for agents and one-command design replay.

**Acceptance test** — A fresh agent can reproduce a saved comparison, change a
single rival or project, and run matched sensitivity tests without editing Python.
Serial and parallel runs agree for every seed.

## v0.21.1 — Experimental integrity and AI usability

The [research benchmarks](benchmarks/README.md) preserve measured software
behaviour from [two independent reviews](benchmarks/research/independent_reviews.md).

- Preflight sampled input domains and boundary cases before launching workers.
- Conserve practice referral budgets across destination segments.
- Separate all-failed markets from wins. Compare every pair with uncertainty,
  downside, survival counts and materiality.
- Export annual vendor financial and customer flows, dropped work, launch
  milestones, input provenance, warnings and structured findings.
- Exercise the installed workflows and synthetic benchmarks in CI.

**Acceptance test** — Reconcile every market, annual customer balance and
profit roll-forward. Run a packaged experiment outside the checkout.

## v0.22 — Customer and distribution economics

The [fixed cohort study](docs/customers.md) implements these comparisons
independently of the growth and competitive engines. Churn categories are
a reporting split. Project effects are configurable assumptions. Future
integration should estimate these mechanisms using observed cohorts.

1. Track trial, activation, payment and early loss by channel and cohort.
2. Link practice portfolios, client ownership, commissions, billing and exits.
3. Add staged migrations, tax-season capacity, assisted teams and support costs.
4. Connect engineering improvements to onboarding time, switching friction
   and activation across channels. Test symmetric treatment of activation.
5. Separate preventable and involuntary churn. Measure contribution and payback
   per retained ledger. Keep uncertain effects configurable.

**Acceptance test** — Compare 1,000 direct prospects with 20 practices of
50 potential clients each, hybrid, assisted migration, tooling and adaptive
allocation. Give each $200,000 across at least 1,500 matched markets. Delayed
migration must delay billing. Reconcile firm exits, labour and spend. Find
the ranges where channel economics reverse without imposing a client threshold.

## v0.23 — Engineering and product economics

The [product investment study](docs/investment.md) connects the customer
funnel to role-based payroll, supervision, parallel queues, release upkeep,
debt, correlated proof outcomes and budgeted imitation. This is a separate
experiment from the five-year roadmap tournament. Its launch and cost rules
do not change historical replays.

**Acceptance test** — Hiring changes payroll, skipped upkeep accrues debt,
and a failed prerequisite cannot unlock a complementary workflow. Compare
sequential and parallel delivery with equal resources.

## v0.24 — Calibration and validation

[Private profiles](docs/profile.md) import aggregate cohorts and acquisition
costs. Review dated evidence and chronological holdout errors by segment
and channel before applying approved inputs. Engineering estimates remain
separate. Whole-business forecast validation still requires external actuals.

## v0.24.1 — Generic SaaS profiles and optional distribution

[Business profiles](docs/saas.md) support flat subscriptions with direct,
partner or mixed acquisition. Choose terminology, onboarding windows and
independent list prices. Protect sparse cohorts with an exposure minimum.

The initial benchmark suite covered five flat profiles and rejected seat and metered pricing.
Disabled channels contribute zero activity and have no project choices.
Preserve historical designs and record intentional changes to reference values.

## v0.25 — Configurable revenue

[Pricing](docs/pricing.md) covers monthly per-seat, usage, graduated tiers,
volume tiers and base-plus-overage subscriptions. The [nine benchmarks](benchmarks/saas/README.md)
include positive developer and helpdesk cases. Delivery costs, discounts and
commissions reconcile separately. Annual cash timing and price-dependent
demand remain open extensions.

## v0.26 — Customer expansion and retention

The [direct lifecycle workflow](docs/lifecycle.md) tracks account churn,
quantity upgrades and downgrades, delivery costs and retention of opening
revenue. The SupportDesk benchmark tests acquisition against expansion with
equal campaign spend, alternative upgrade sizes and organic growth controls.
The earlier investment workflow retains its fixed account mix for replay.

## v0.27 — Configurable investments

[Project portfolios](docs/strategy.md) combine hiring, retention, seat movement
and paid features under a fixed budget with launch delays, dependencies and
failure risk. SupportDesk compares three investments and an unspent control.
Future extensions include prospect activation and explicit price elasticity.

## v0.28 — Statistical confidence and value of information

The [sales pilot](docs/pilot.md) measures signed teams with Poisson uncertainty,
then compares immediate hiring, fixed controls and a precommitted stopping rule.
Matched runs separate the value of evidence from delay and research costs.

## v0.29 — Independent AI CEO tournaments

Run isolated decision makers with matched shocks, rotated seats and explicit
inference budgets. Reconcile quarterly ledgers against scripted controls.

## v0.30 — Public release candidate and independent evaluation

Give fresh agents the repository URL and unfamiliar business questions.
Record setup failures, custom code, evidence quality, reproducibility and
unsupported conclusions. Require the full benchmark suite and a documented
path from a clean installation to a decision report.
