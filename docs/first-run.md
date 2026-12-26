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

## Studio handover test (v0.15)

In a new empty workspace, provide the public revision URL and ask the following.

> My accounting software business starts with $200,000 and charges $45 per month.
> Should we let firms onboard clients themselves, book help when needed or staff
> a permanent team at $6,000 a month? Use adaptive acquisition and the same early
> platform upgrade throughout. Run 200 markets with firms able to delegate half
> the work, then see what changes at full delegation. Save my business profile for
> reuse, check the experiment history and give me interactive reports and a comparison.

Review both profile snapshots. Only delegation should change. Verify 600 rows per
ledger with one result per seed and plan, including insolvencies. Confirm the
HTML selector compares each alternative with the named baseline. Check that the
second run changes the estimated benefit of booking, including its cash component.
After moving both run folders to a new parent, rediscover them with
`python -m examples.studio history PARENT`. Compare them using
`python -m examples.studio compare PARENT/half PARENT/full` with the actual folder names.
Replay from the repository root with the saved files and a new output directory.

    python -m examples.studio run PARENT/half/experiment.json --profile PARENT/half/profile.json --output runs/replay

History is local. Export the folders or ZIPs before a temporary session ends.
Use the original engine revision for exact reproduction. Cross-profile comparison
checks version and design, not local source modifications or real-world validity.
