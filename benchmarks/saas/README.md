# SaaS acceptance suite

From a fresh checkout run the standard-library test suite.

    python3 -m unittest discover -s tests -p test_saas.py -v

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
| [Helpdesk](helpdesk.json) | Per-seat revenue and expansion | Explicitly unsupported |
| [Developer API](developer.json) | Metered usage revenue | Explicitly unsupported |

The two rejection fixtures check model boundaries. They do not produce
business results. The suite also checks zero-channel rejection, disabled
channel isolation, sparse evidence, terminology and price coupling.
All examples are synthetic. Report changes to pinned values in a pull request.
