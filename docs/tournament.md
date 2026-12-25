# CEO tournament

From the repository root, generate a synthetic accounting market and run
three CEOs for 12 quarters with three independent growth seeds.

```sh
python -m examples.arena --output runs/arena.json
python -m strategysim.tournament runs/arena.json --seeds 42 43 44 --output runs/cup
python -m examples.analyse_tournament
```

Each seat copies the synthetic Fiskl starting company, with anonymous IDs.
One match contains all CEOs. Each seed gets a full cycle of seat rotations.
The nine matches have three distinct shock paths. Rotations are paired
checks of seat effects, not independent samples. For an asymmetric market,
supply a different scenario with one company per entrant and positive initial
MRR. Cyclic rotations balance seat exposure without trying every permutation.

## Scoring and reports

The default [magnitude score](economics-v05.md) rewards the size of each
outcome. To reproduce the original competition, generate the arena with
`--legacy` and pass `--scoring classic` to the tournament command.

Under classic scoring, survival earns 25 points. Cumulative profit (change in cash), fractional
MRR growth and final share of subscribers each earn 25 times the fraction
of opponents beaten, counting ties as half after rounding to eight decimal
places. An empty market gives everyone zero share. Average points across
matches determine standings. Equal scores share standing. Compare raw
outcomes too, since winning margins do not affect points.

Use a fresh output directory. It contains leaderboard.csv, matches.csv,
scenario.json and manifest.json. Each match has a quarterly board.md,
board.json and decisions.json. Replay a completed match without inference.

```sh
python -m strategysim runs/cup/scenario.json --seed 42 --months 36 \
  --replay runs/cup/seed-42-rotation-0/decisions.json --output runs/replayed
```

## Historical v0.4 offline competition

The two [scripted CEOs](quarterly.md) compete against a small trained policy.
Run `python -m examples.train_ceo` to reproduce its six coefficients. Random
search with RNG seed 7 evaluated 24 candidates against these same rivals on
growth seeds 11 and 12, keeping the first highest mean score. The weights
govern price, rival response, R&D fraction, cash preservation, minimums and
competitive gaps. The selected policy assigns 3.75% of normal spend to R&D.

| CEO | Points | Mean 36-month profit | Final subscriber share |
| --- | ---: | ---: | ---: |
| Trained | 100 | $5,257,375 | 42.24% |
| Steady | 50 | $3,961,606 | 27.80% |
| Adaptive | 37.5 | $3,711,161 | 29.96% |

All survived. In a separate check with the same rivals, seeds and learned
spending rule, holding price at $40 earned $6,114,914 with 37.96% share
and the same 100 points. The learned discount bought share at a profit cost.
Marketing works immediately in this simulator, whereas R&D arrives after
a delay. Test different elasticities and rivals before generalising. These
numbers describe one synthetic market and no external LLM participated.

## Live models

[Amazon Bedrock setup](growth.md#let-different-models-compete) also works
with this tournament. Use `--entrant "a=bedrock:${MODEL_A}"` for one seat.
The tournament call cap includes all seat rotations.

The CLI supports OpenAI Chat Completions, Anthropic Messages, Gemini
generateContent and local Ollama chat on 127.0.0.1 port 11434. Choose
compatible model IDs, set OPENAI_API_KEY, ANTHROPIC_API_KEY and GEMINI_API_KEY
in the environment for hosted entrants, and start Ollama with a local model.
The following shell example uses four additional environment variables for IDs.

```sh
python -m examples.arena --seats 4 --output runs/four.json
python -m strategysim.tournament runs/four.json --quarters 1 --seeds 42 \
  --entrant "a=openai:${OPENAI_MODEL}" --entrant "b=anthropic:${ANTHROPIC_MODEL}" \
  --entrant "c=gemini:${GEMINI_MODEL}" --entrant "d=ollama:${OLLAMA_MODEL}" \
  --max-calls 16 --output runs/smoke
```

The call cap defaults to zero. A full four-model, 12-quarter cycle requires
a cap of 192 per seed. Hosted calls can incur fees. The cap counts requests,
not currency. Each provider receives its own company's quarterly briefing
and public opponent data. Only send authorised inputs. Responses must be
a single JSON plan. A timeout, provider error or invalid plan stops play
without retries. Completed match folders remain. Keep model versions pinned
where possible and use saved decisions for exact replay. Protocol tests use
mock responses. Live compatibility depends on model support for the requested
JSON mode and output limits.
