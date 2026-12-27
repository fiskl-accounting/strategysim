# StrategySim

See the [project roadmap](ROADMAP.md) for independent review findings and upcoming work.

## Start here · v0.28

[Should SupportDesk hire two salespeople now or pilot one for three months?](docs/pilot.md)
Run locally with Python 3.10+ and no external dependencies.

    python3 -m examples.pilot benchmarks/saas/helpdesk.json scenarios/lifecycle.json scenarios/strategy.json scenarios/pilot.json --output runs/pilot

Read report.md for paired differences and downside. Edit a copy of
[pilot.json](scenarios/pilot.json) to change the observation window, costs or threshold.

## Strategic investments

[Hire two salespeople, invest in retention or build a paid AI assistant?](docs/strategy.md)
Run the matched SupportDesk comparison locally with Python 3.10+ and no API keys.

    python3 -m examples.strategy benchmarks/saas/helpdesk.json scenarios/lifecycle.json scenarios/strategy.json --output runs/investments

Change the budgets, success rates, delays and effects in a copy of the
[project definitions](scenarios/strategy.json). Read report.md in the output folder.

## Customer lifecycle

[Acquire 1,000 paying customers or expand existing seats?](docs/lifecycle.md)
Run the SupportDesk example from a fresh checkout using Python 3.10+.
It needs no cloud account, API key or additional libraries.

    python3 -m examples.lifecycle benchmarks/saas/helpdesk.json scenarios/lifecycle.json --output runs/supportdesk

Open runs/supportdesk/report.md for the 12- and 36-month comparison.
Reconcile monthly movements and opening-cohort NRR using months.csv.
The assumptions are synthetic. Use a fresh output directory.

## Pricing and product investment

Run a SaaS decision locally with Python 3.10+ from a fresh checkout. No API
keys are needed. Try a self-service scheduling app with no sales partners.

    python3 -m examples.profile init private/schedule --business benchmarks/saas/scheduling.json --training-end 2026-06-30 --as-of 2026-12-27
    python3 -m examples.profile run private/schedule --segment small --markets 100 --output private/schedule-study

Open private/schedule-study/study/report.md. This example uses synthetic
inputs. [Choose a business model](docs/saas.md) or [run the SaaS benchmarks](benchmarks/saas/README.md).
[Configure pricing](docs/pricing.md) for flat, per-seat, usage, graduated or
volume tiers and hybrid subscriptions. Try benchmarks/saas/helpdesk.json
or benchmarks/saas/developer.json with the same commands and fresh folders.
Run all nine synthetic businesses with one command.

    python3 benchmarks/saas/run.py --markets 100 --output runs/saas

## Calibrate with business evidence

[Build a private profile](docs/profile.md) from monthly aggregates. Keep
commercial data outside version control. Run a chronological holdout review
before applying estimates to an investment decision.

    python3 -m examples.profile init private/example --name Example --training-end 2026-06-30 --as-of 2026-12-27
    python3 -m examples.profile review private/example --segment small --output private/review

## Engineering investment

[Compare direct activation with automated practice migration](docs/investment.md)
on the same engineering team. Run offline from a checkout with Python 3.10+.
All inputs are synthetic.

    python3 -m examples.investment scenarios/investment.json scenarios/customers.json --check
    python3 -m examples.investment scenarios/investment.json scenarios/customers.json --output runs/investment

## Customer and distribution economics

Compare [1,000 prospects with 20 accounting firms](docs/customers.md) across
1,500 matched synthetic markets, including seasonal assistance and tooling.

    python3 -m examples.customers scenarios/customers.json --check
    python3 -m examples.customers scenarios/customers.json --output runs/customers

## Engineering roadmaps

From a checkout with Python 3.10+, preview the study, then run it in a fresh
folder. All bundled assumptions are synthetic. No cloud account is required.

    python3 -m examples.uncertainty scenarios/uncertainty.json --check --json

    python3 -m examples.uncertainty scenarios/uncertainty.json --workers 4 --output runs/study

> Compare five first-year roadmaps against no first-year projects across
> 1,500 matched markets. Tell me which plan leads on average, which wins
> most often and which assumptions could change the decision.

Edit the [JSON design](scenarios/uncertainty.json) to change companies, payroll,
projects, rivals, controls and uncertainty ranges. Use a fresh output directory.

Read [the guide](docs/uncertainty.md) for pairwise comparisons, annual ledgers
and machine-readable findings. The [public benchmarks](benchmarks/README.md)
cover engineering, distribution and economic limitations.

After installing with `python3 -m pip install .`, use the built-in accounting
example from any directory with `python3 -m examples.engineering run --markets 10 --output runs/quick`.

## Five-year engineering tournaments · v0.20

Give a coding agent this repository URL and ask it to read [AGENTS.md](AGENTS.md).

> Which engineering roadmap should Fiskl start over the next 12 months?
> Run 200 matched five-year markets. Compare delivery risk, profit and terminal
> value. Challenge the assumptions and give me a decision I can revisit in six months.

[Study design, CLI and interactive five-year mode](docs/engineering.md). No model
credentials needed for the controlled study.

## AI CEO tournament · v0.18

Ask a coding agent to run [the shared-market boardroom](docs/boardroom.md).

> Run Fiskl against three independent simulated CEOs for four quarters. Keep
> each briefing private, compare product roadmaps and customer switches, then
> rotate the decisions to test how starting products affected the result.

The file-based workflow needs Python 3.10+ and a host that can coordinate
independent agents. A separate offline scripted benchmark works without AI.

## Multi-market strategy and research memory · v0.17

Ask your agent to read [AGENTS.md](AGENTS.md) and try this question

> How should we divide our budget across marketing, sales, engineering and
> onboarding in the UK and US? Compare customer segments and check whether
> competitors responding to our growth would change the answer.

[Run the portfolio workflow](docs/portfolio.md) to compare plans on matched
markets, explore regional results offline and revisit an earlier decision.


## Guided business calibration · v0.16

Give a coding agent this repository URL and ask it to read [AGENTS.md](AGENTS.md).

> Interview me about whether accounting firms should handle migrations themselves.
> Use my aggregate monthly CSV, flag uncertain assumptions and test which ones
> change the decision. Keep a research journal I can reopen next time.

[Import formats, sensitivity analysis and journal commands](docs/calibration.md)
work offline with the existing Studio engine. Use synthetic examples or private
aggregates. Never commit business inputs, reports or journals.

## StrategySim Studio · v0.15

Ask your coding agent to read [AGENTS.md](AGENTS.md) and try this question

> Should we book help migrating accounting clients, hire a permanent team or leave
> onboarding to firms? Test 200 markets, then halve the share firms can delegate.
> Reuse my profile and compare both interactive reports.

Studio supports reusable JSON profiles, 2–12 custom strategies, seed-matched
comparisons and offline HTML reports with print-to-PDF. History lives in your
run folders. Keep the reports private because they include the inputs.
[See the Studio workflow](AGENTS.md#flexible-research-with-studio-v015).


**Run a business experiment from a conversation.** Give a coding agent with Python
and repository access this URL and a question, for example

> https://github.com/fiskl-accounting/strategysim
>
> Should a subscription business switch between direct sales and accounting firms
> each quarter or always split its acquisition budget equally? Test 100 markets.

### Start here for AI-assisted research (v0.14)

Agents should read [AGENTS.md](AGENTS.md). From a fresh checkout with Python 3.10+,
no installation, AWS, model keys or hosted application are required.

```sh
python -m examples.research capabilities
python -m examples.research template acquisition > experiment.json
python -m examples.research validate experiment.json
python -m examples.research run experiment.json --output runs/first
```

Open **runs/first/report.md** or take **runs/first/research.zip** with you. To replay,
run the same revision with the saved experiment.json and a new output path.
The agent interprets your question. Python compares fixed rules using synthetic data.
Five comparisons cover acquisition channels and seasonal onboarding. This workflow
does not model arbitrary business decisions or invoke competing AI CEOs.

If an agent has only a GitHub file connector, retrieve these files at the same ref
into an empty directory, preserving paths. The list is sufficient for offline research.

- AGENTS.md, docs/resilience.md, docs/calibration.md, docs/portfolio.md, docs/boardroom.md, docs/engineering.md
- examples/{research,holdout,studio,studio_html,calibrate,portfolio,boardroom,engineering}.py
- scenarios/{distribution,growth,accounting}.json
- strategysim/{__init__,__main__,distribution,economics,engine,evaluation,growth,policies,product,providers,quarterly,season,valuation,portfolio,tournament,engineering}.py

## Simulation engine

StrategySim lets companies compete for subscriptions in a shared market. Assign a strategy to each company, advance the market month by month and inspect the resulting customer movements and cash flows.

The demo uses six fictional vendors and three customer segments. All assumptions are illustrative. The model has yet to be calibrated against observed business outcomes.

## Try a 36-month experiment

Use Python 3.10 or later from the project root. The simulator has no third-party runtime dependencies.

```sh
python -m strategysim scenarios/demo.json --seed 42 --output runs/control
python -m strategysim scenarios/demo.json --seed 42 --output runs/experiment \
  --policy challenger=preserve-cash --policy budget=price-cut
python -m unittest discover -s tests -v
```

The second run changes two firms at once. To measure the effect of one decision, change only one policy and keep the seed fixed. Each run writes reports into its output directory, replacing reports of the same name. Use separate directories for comparisons.

## Accounting example

Explore how different priorities affect five buyer groups across nine named vendors.
Every financial input, capability score and preference is synthetic. See
[scenario assumptions and a worked experiment](docs/accounting.md).

```sh
python -m strategysim scenarios/accounting.json --output runs/balanced
python -m strategysim scenarios/accounting.json --output runs/collaboration \
  --policy fiskl=focus:collaboration
```

### Accountant referrals and switching

Run the [channel experiment](docs/channels.md) to compare direct search and
accountant recommendations, migration costs and mandatory product requirements.
Export an editable JSON scenario and inspect the monthly ledgers.

```sh
python -m examples.compare_channels --export runs/channels.json
python -m strategysim runs/channels.json --output runs/channel-control
```

## Adaptive acquisition holdout (v0.13)

Run `python -m examples.holdout --output runs/holdout-013` for 500 matched markets, 32 rules and three levels of delegation. See the [results and private calibration worksheet](docs/holdout.md). No AWS access required.

## Market uncertainty (v0.12)

[Run matched seasonal markets and evaluate assisted migrations](docs/resilience.md) with Sonnet 4.6, Haiku 5.5 and Luna.

## Research Lab (v0.11)

[Run repeated Bedrock tournaments](docs/research-lab.md) with Nova 2 Lite, Haiku 5.5 and GPT-5.6 Luna against six fixed controls.

## Business value (v0.10)

[Compare retained customers, pipeline and onboarding investment](docs/business-value.md) using the v0.9 lab ledger or a fresh Bedrock run.

## Quarterly CEO evaluation (v0.9)

[Replay the pilot and compare Bedrock CEOs](docs/ceo-lab.md) with quarterly board packs, private memory, forecasts and decision scorecards.

## First live Bedrock pilot

[Set up two Bedrock CEOs](docs/bedrock-pilot.md) with a scoped IAM policy,
an AWS SSO profile, a metadata check and a two-request smoke test before
starting the 12-quarter comparison. The offline simulator needs no AWS access.

## Equal starting capital

[Compare direct, accountant and hybrid acquisition](docs/growth.md) with
$200,000 each, sales delays, reinvestment and onboarding queues. The
baseline runs offline. Optional Bedrock or direct model entrants choose
quarterly spending and allocation.

```sh
python -m strategysim.growth scenarios/distribution.json scenarios/growth.json --output runs/growth
```

## Compare distribution economics

[Compare 1,000 direct subscribers with 20 firms managing 50 clients each](docs/distribution.md).
Measure migration, payback, contribution and exposure to whole-firm exits.

```sh
python -m strategysim.distribution scenarios/distribution.json --output runs/deal
python -m examples.distribution_report runs/deal
```

## Test customer targeting

[Compare accountants, firms and four business sizes](docs/targeting.md)
across paired 36-month markets. Run a quick synthetic trial with
`python -m examples.targeting --markets 2 --output runs/targeting`.
The full experiment includes private aggregate calibration and editable
marketing allocations.

## Product maintenance and customer satisfaction

The [v0.5 economics experiment](docs/economics-v05.md) limits marketing reach,
models maintenance backlogs, product deterioration and renewal feedback, and
compares tournament scoring rules. Existing scenarios opt in with `"economics": {}`.
Generated tournament arenas enable these rules by default.

## CEO tournament

[Run the 12-quarter tournament](docs/tournament.md) with equal starting companies,
rotating seats, quarterly board reports and offline replay. The default line-up
uses a trained policy and two scripted opponents. Live models are opt-in.

## Quarterly CEOs

Run a [quarterly competition](docs/quarterly.md) with adaptive rivals,
a fixed strategy, or your own model. Each CEO commits to a price, monthly
budgets and up to two roadmap priorities. Replay the saved decisions offline.

```sh
python -m strategysim scenarios/accounting.json --quarterly --output runs/board
python -m strategysim scenarios/accounting.json --replay runs/board/decisions.json --output runs/replay
```

## Monthly strategies

| Policy | Monthly decision |
| --- | --- |
| focus:CAPABILITY | Direct all R&D to a named capability in a product scenario. |
| baseline | Keep price and planned budgets within available cash. |
| price-cut | Charge 80% of the original price from month one, including renewals. |
| rd-shift | Move half the marketing budget to development. |
| preserve-cash | Gradually reduce discretionary spending below three months of fixed costs. |

Set a top-level JSON field such as `"policies": {"challenger": "rd-shift"}` or pass repeated `--policy` flags. Command-line values override scenario defaults. Unassigned companies follow baseline. For a custom Python policy, pass a function accepting a detached observation and returning a Decision to the assignments dictionary in strategysim.policies.decide. The engine collects all decisions before updating the market.

## Reports

- company_months.csv records opening state and subsequent monthly customer counts, costs, receipts, recurring revenue and cash. An insolvent vendor has a final exit row with the funding gap and no later operating rows.
- market_months.csv reconciles subscribers, unserved accounts and entrants by segment.
- customer_flows.csv records origin, destination and reason, including customers who stay.
- capability_months.csv and segment_months.csv track capability investment, product fit, subscribers and MRR in product scenarios.
- manifest.json records the scenario digest, seed, selected policies, duration and version.

See [economic assumptions and limits](docs/economic-design.md). Accounts represent expected cohort sizes, so fractions are intentional. This version uses a company base price with optional segment multipliers and supports scripted or model-generated decisions. The seed controls market growth shocks.

## Local research

Keep confidential inputs under private/ and outputs under runs/. Both are ignored by Git. Review staged changes before sharing. All bundled scenarios use synthetic data.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow. StrategySim is distributed under the [MIT Licence](LICENSE).
