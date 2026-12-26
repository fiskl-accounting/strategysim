# Testing StrategySim with a fresh coding agent

Use a fresh session with access to public GitHub files and a Python runtime. In a
release test, disable access to old checkouts and past research. Give the agent the
URL of the revision being tested and the question below. Use a branch or commit URL
for unreleased features. After merge the repository URL is sufficient.

> https://github.com/fiskl-accounting/strategysim
>
> For my subscription business, should we pay $6,000 a month for pre-booked help
> migrating clients during tax season if accounting firms can only delegate half
> the work, or leave it to the firms? Can you test 200 markets and give me a report?

## Acceptance criteria for reviewers

- The agent discovers the workflow from the repository. No installation, account
  changes, paid inference or editing Python source should be necessary.
- Check the input and the matching comparison. Both strategies should have the same
  acquisition rule, initial capital, platform investment and market conditions.
  Assisted capacity should be 30 usable slots with a booking threshold of 60.
- Require 200 distinct seeds, two rows per seed, a self-contained explanation of
  assumptions and a distinction between finite cash contribution and discounted
  future income. Recompute reported paired changes independently from the ledger.
- Verify the returned report and ZIP are accessible before discarding the environment.
  Run the archived experiment.json on the same source into a clean destination.
  Compare ledgers, not ZIP timestamps.
- Check that unsupported questions get a clear limitation. A question about the
  relative productivity of two software teams is outside these five templates.

The automated regression test uses Python with site packages disabled and checks
the CLI, archive, ledger, replay and template behaviour. It cannot test agent
discovery, remote access or whether a particular mobile app can deliver files.

    python -m unittest discover -s tests -p test_agent_workflow.py
