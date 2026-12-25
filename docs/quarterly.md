# Quarterly CEO competition

## A controlled Fiskl experiment

```sh
python -m examples.compare_channels --export runs/channels.json
python -m strategysim runs/channels.json --quarterly --output runs/adaptive
python -m strategysim runs/channels.json --ceo fiskl=steady --output runs/steady
python -m strategysim runs/channels.json --replay runs/adaptive/decisions.json --output runs/replay
```

With seed 42 over 36 months, adaptive Fiskl ends with 6,428 accounts
against 6,044 for steady Fiskl. The other eight vendors use the same adaptive
rule in both runs and can react differently. The adaptive Fiskl roadmap starts
with tax and collaboration, moves to automation and tax in Q3, then automation
and multicurrency in Q4. These are synthetic comparisons of scripted rules.
They provide a baseline for testing a model. All starting prices are equal,
so the median price response alone produces no initial price cuts.

## Timing and trade-offs

Quarterly mode replaces monthly policy selection. Omit monthly policy settings.
At the start of months 1, 4, 7 and so on, every active company receives its
own detached opening observation. No one sees another CEO's new plan before
committing. Briefings include cash, costs, subscribers by segment, pending
releases, previous plan and opening balances, buyer preferences, market rules
and public competitor estimates. Rival budgets, cash and plans stay private.

Monthly price must stay within 80–120% of the company's original price.
Marketing and R&D share the monthly baseline budget affordable at quarter
opening. Unused budget stays in cash. If later cash after fixed costs falls
short, both amounts scale down proportionally for that month. Insolvent
companies leave play. Up to two capabilities share all R&D, with the usual
release delay. This is a limit on concurrent priorities, without explicit
headcount or project completion costs. In scalar quality scenarios use an
empty roadmap. The final quarter may be partial.

- **adaptive** matches a cheaper median rival within bounds and halves spending
  below three months of fixed costs. It ranks capabilities by customer-weighted
  preferences amplified by the gap to the strongest rival, plus a bonus for
  each unmet segment minimum. It counts queued improvements and splits R&D
  equally between the two highest priorities with room to improve.
- **steady** keeps original price and budgets, splitting R&D between the two
  highest aggregate preference weights. Both strategies break ties by name.
- **model** lets an external model choose the allocation and commercial terms
  under the same limits. Unassigned companies use adaptive in quarterly mode.

## Connect a model

```sh
python -m strategysim runs/channels.json --months 6 --ceo fiskl=model \
  --model-command /absolute/path/to/your-adapter --output runs/model
```

Supply a trusted executable. It reads one UTF-8 prompt on stdin and prints
one JSON object on stdout. A valid opening reply for the Fiskl example follows.

```json
{"price":40,"marketing":8000,"rd":12000,"roadmap":{"tax":0.6,"collaboration":0.4},"rationale":"Meet the domestic tax threshold while expanding accountant access."}
```

The executable controls provider, credentials, model version and cost limits.
Only use data you intend to share with that provider. Expect one call per
active model CEO per quarter, with a 120-second timeout per command. A failed
command or invalid response stops the run before that month's market update.
There are no automatic retries. Reports are written when the run completes.
The CLI shares one executable across model CEOs. To compare different providers
directly in Python, pass a separate text-to-text callable for each CEO.

```python
from strategysim.quarterly import Quarterly, model_adapter

def compete(engine, complete_a, complete_b):
    game = Quarterly(engine, {"fiskl": model_adapter(complete_a),
                              "xero": model_adapter(complete_b)})
    for _ in range(12):
        engine.step(game.decide())
    return game.log, engine.opening_rows()
```

Each element of decisions.json maps active company IDs to plans for one
quarter in order. Compare planned spending with realised company_months.csv
and capability_months.csv. Replay validates the plans without contacting a
provider. Use the same scenario, seed, engine version and duration from
manifest.json to reproduce the same market. The replay file alone does
not enforce those settings. Store outputs in separate directories.
