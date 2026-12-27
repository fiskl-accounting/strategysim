# What the independent evaluations changed

Two agents used the same five-year roadmap question on v0.19 and v0.21.
Both ran offline from a checkout. Both needed additional code to compare
plans directly and follow customer flows. One favoured an assisted migration
pilot. The other recommended testing activation first. Neither used measured
company cohorts. We preserve synthetic checks here and keep private materials
out of the repository.

## Corrected in v0.21.1

- The first reviewer identified invalid sampled churn passing validation,
  failed companies appearing to win, referral totals changing with segment
  count and continuation length distorting delivery. See
  [contract tests](../../tests/test_research_contract.py).
- The second review supplied 13 executable probes. The [adapted suite](../../tests/test_review_audit.py)
  checks symmetric companies, absent projects in reports and workflow assets.
  CI installs the wheel and runs the workflows away from the repository.
- Both reviews raised uncertainty about the leading plans. Every pair now has
  an explicit comparison. A score above a control does not establish superiority
  over another build plan.

## Model limitations retained for subsequent releases

The audit cases for the two maintenance budgets, unpriced headcount,
involuntary churn, referral awareness, copying, additive effects, capability
caps, migration friction, marketing spend and portfolio retention describe
existing model behaviour. These assertions guard against silent changes.
Replace them with mechanism-specific tests when the economics change.

v0.22 will address trial and referral activation, practice ownership, customer
retention, migration and support costs. v0.23 will address commercial project
failure, payroll, upkeep, capability dependencies and the cost of imitation.
The exploratory extensions and their effect sizes are outside the defaults.
