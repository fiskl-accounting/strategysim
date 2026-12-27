# SaaS acceptance suite

From a fresh checkout run the standard-library test suite.

    python3 -m unittest discover -s tests -p test_saas.py -v
    python3 -m unittest discover -s tests -p test_pricing.py -v
    python3 benchmarks/saas/run.py --output runs/reference
    python3 benchmarks/saas/run.py --markets 100 --output runs/sample

CI runs this suite on every push and pull request through unittest discovery.
Each supported fixture runs the private profile, review and investment
workflows across the same 12 seeds, 42 through 53. Compare average first-year
incremental USD per plan against expected.json to the nearest cent. This small
sample detects software drift. It cannot support business recommendations.
For a longer study use [the profile commands](../../docs/saas.md).

| Preset | Business question or limitation | Expected behaviour |
|---|---|---|
| [Scheduling](scheduling.json) | Improve first booking setup? | Direct only, no partner costs |
| [Agency hosting](agency.json) | First site publishing or automated site imports? | Both channels with independent prices |
| [Fleet reseller](reseller.json) | Invest in bulk setup? | Portfolio only with December closure |
| [Accounting](accounting.json) | Trial activation or ledger migration? | Historical shared list price and closures |
| [Enterprise](enterprise.json) | Improve activation during long company trials? | Flat subscription with three trial months |
| [Helpdesk](helpdesk.json) | Per-seat billing | Weighted seat charges |
| [Developer API](developer.json) | Metered usage revenue | Cost per thousand calls |
| [Graduated API](tiered.json) | Discount larger volumes? | Price each band per account |
| [Hybrid API](hybrid.json) | Include an allowance? | Base and chargeable overage |

A 12-market run checks the 26 frozen values. Other market counts produce
study outputs without comparing to the 12-market reference. Compare the three
API profiles at the same assumed usage and customer demand. The suite also checks zero-channel rejection, disabled
channel isolation, sparse evidence, terminology and price coupling.
All examples are synthetic. Report changes to pinned values in a pull request.

[SupportDesk lifecycle](../../docs/lifecycle.md) compares paying account acquisition with seat expansion across four matched designs. Run python3 benchmarks/saas/lifecycle.py --output runs/lifecycle-suite.

## SupportDesk strategic investment benchmark

    python3 benchmarks/saas/strategy.py --output runs/portfolios

Five [matched comparisons](../../docs/strategy.md) reuse 1,500 seeds each.
Pass --markets 3 for a smoke run. Each folder contains all inputs and outcomes.

## SupportDesk pilot benchmark

    python3 benchmarks/saas/pilot.py --output runs/pilot-suite

The [seven cases](../../docs/pilot.md) reuse the same market seeds to test
sales productivity, pilot length, funding and execution risk.
Use --markets 3 for a smoke run.
