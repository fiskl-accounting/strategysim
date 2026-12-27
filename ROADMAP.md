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
Releases after v0.21 are proposed priorities. Contributions should include a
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

## v0.22 — Customer and distribution economics

Connect trial, payment, activation and retention cohorts to the shared market.
Include firm-owned clients, commission, migration batches, tax-season capacity,
assisted onboarding, fully loaded costs and correlated exits.

**Acceptance test** — Compare 1,000 direct businesses with 20 practices of 50 clients.
Delayed migrations delay billing. A firm exit removes only its attached ledgers.
Acquisition costs reconcile to channel spend and labour.

## v0.23 — Product and engineering economics

Model dependencies, complementary features, minimum quality, release-specific
upkeep, hiring and review costs, sequential and parallel delivery, AI operating
costs, price-triggered switching and competitor imitation.

**Acceptance test** — A larger team increases payroll. Unfunded maintenance builds
debt. A price shock triggers customer review. A prerequisite gates a workflow's
commercial benefit. Compare delivery policies with equal resources.

## v0.24 — Calibration and validation

Guide private CSV imports, record the source and date of each assumption, fit on
historical cohorts, and evaluate on an untouched period. Agree error tolerances
before viewing validation results.

**Acceptance test** — A company can reconcile actuals, inspect forecast errors by
channel and segment, and identify unsupported assumptions without publishing data.

## Independent evaluation

Repeat the same business question in fresh sessions after v0.21. Record setup
failures, custom code required, reproducibility, unsupported claims and whether
the agent identifies assumptions that reverse the decision. Keep private research
and customer data outside the public repository.
