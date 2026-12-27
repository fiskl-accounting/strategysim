# Research benchmarks

Run these offline commands from a checkout with Python 3.10 or later.

    python3 benchmarks/check.py
    python3 -m unittest discover -s tests -p 'test_review_audit.py'
    python3 -m unittest discover -s tests -p 'test_research_contract.py'

The reference in [expected.json](expected.json) pins 46 synthetic outputs at
v0.21.1. It measures repeatability and detects drift. It cannot establish whether
a model matches a real business. CI checks all three supported test runtimes.

| Fixture | What changes | What is compared |
|---|---|---|
| [Engineering](engineering/markets.json) | Three matched markets, five alternatives | Incremental discounted USD over no first-year builds and launches by month 12 |
| [Distribution](distribution/channels.json) | 1,000 direct businesses or 20 practices with 50 potential clients each | 36-month contribution after acquisition, then equal-capital hybrid contribution with 30 or 120 slots |
| [Economic integrity](economic_integrity/probes.json) | Maintenance reserve and imitation at fixed staffing | USD value, peak debt and cumulative exits |

The distribution cohort comparison uses different acquisition spend by channel.
The hybrid capacity check uses the growth model and $200,000 per run. Neither
experiment infers actual practice unit economics. Time reserve and imitation
probes deliberately measure [current limitations](research/independent_reviews.md).

For an intentional change, run `python3 benchmarks/check.py --print`, compare
against the frozen file, explain the mechanism and quantify the change in the
pull request. Update the reference only after reviewing the differences.
Dollar tolerance is half a cent. Count tolerance is one millionth.
The full uncertainty workflow is documented in the [research guide](../docs/uncertainty.md).

[Cross-SaaS acceptance suite](saas/README.md) covers generic profiles and model boundaries.
