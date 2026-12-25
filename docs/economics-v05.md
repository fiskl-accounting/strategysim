# Does the marketing-heavy CEO still win?

The accounting arena uses invented inputs. Three companies start with identical
products and capital. Each plays 36 months on seeds 42, 43 and 44. The full
tournament rotates all three seats within each seed. These rotations share a
shock path. The comparison script uses one fixed seating for each seed.

```sh
python -m examples.arena --output runs/current.json
python -m strategysim.tournament runs/current.json --seeds 42 43 44 --output runs/current
python -m examples.compare_economics
python -m examples.train_ceo --current
python -m strategysim.tournament runs/current.json --seeds 42 43 44 --output runs/retrained \
  --entrant steady=steady --entrant adaptive=adaptive --entrant retrained=retrained
```

## Results and sensitivity

| Strategy | Original rules, classic | Original rules, magnitude | New rules, classic | New rules, magnitude |
| --- | ---: | ---: | ---: | ---: |
| Trained on v0.4 | 100 | 79.90 | 37.5 | 76.53 |
| Adaptive | 37.5 | 75.34 | 75 | 77.10 |
| Steady | 50 | 75.24 | 75 | 76.85 |

Compare rankings within each column. The old policy spends $750 per month
on R&D against $3,000 of maintenance. After 36 months the backlog is
$81,000. Setting maintenance to zero restores its lead at 78.27 points.
Removing satisfaction feedback alone leaves it effectively tied with
Adaptive at 76.91 each. These parameters materially affect the result.

Repeating the same search over 24 candidates on training seeds 11 and 12 yielded
a policy spending 89.96% on R&D, including maintenance. In a separate tournament
against the same scripted rivals it scored 85.69 and captured 51.91% of subscribers.
Removing minimum capability requirements cut its share to 28.87% and its score to
79.93. The old policy scored 80.48 without minimums in its own run. Neither policy
was tested against unseen opponents. The threshold assumptions deserve validation
before using this experiment for any real allocation decision.

## Monthly rules

Omit the top-level `economics` object to preserve v0.4 market behaviour. An empty
object enables these defaults. The arena generator includes the settings unless
given `--legacy`. Each field can be changed independently.

| Field | Default | Meaning |
| --- | ---: | --- |
| marketing_cap | 2 | Upper limit on effective spend in units of marketing scale |
| maintenance_fraction | 0.25 | Monthly maintenance as a fraction of company R&D scale |
| decay | 0.006 | Maximum monthly proportional decline per capability |
| support_rate | 0.02 | Monthly extra service cost per dollar of outstanding work |
| satisfaction_update | 0.25 | Weight of current experience in closing satisfaction |
| renewal_sensitivity | 2 | Response of incumbent log utility to prior satisfaction |

1. Replace the original marketing log term with elasticity times
   `log1p(spend / (marketing_scale + spend / marketing_cap))`. Full spend is
   charged. This preserves the initial slope and caps the lift at elasticity
   times `log1p(marketing_cap)`.
2. R&D pays the opening backlog and current maintenance first. Unpaid work
   becomes closing technical debt in USD of estimated engineering effort.
   Debt is not borrowing. Charge extra support expense of support_rate times
   closing debt. Maintenance is already included in R&D.
3. Burden equals debt divided by debt plus R&D scale. Before scheduled releases,
   multiply each capability (or scalar quality) by `1 - decay * burden`.
   Allocate only remaining R&D to delayed feature improvements. Repayment
   stops further deterioration but cannot restore lost capability by itself.
4. Each company and segment starts at satisfaction 0.5. Reviewing subscribers
   add `renewal_sensitivity * (previous satisfaction - 0.5)` to their eligible
   incumbent's log utility. After choice, smooth toward
   `fit * min(1, reference price / price) * (1 - burden)` using satisfaction_update.
   Empty cohorts reset to neutral. This is a cohort proxy, not a measured survey.

Monthly company reports split gross R&D into maintenance and feature_rd and show
support cost, debt, log marketing lift and subscriber-weighted satisfaction.
Capability rd_spend records feature funding only. Segment reports show satisfaction.
Quarterly board reports show closing debt and satisfaction and realised costs.

## Magnitude scoring

Insolvent companies score zero. Survivors receive 25 points plus 35 times
F(profit ratio), 20 times F(fractional MRR growth) and 20 times final paid
subscriber share. Profit ratio is cumulative change in cash divided by opening
MRR times months. F(x) = 0.5 + 0.5 x / (1 + |x|). Break-even and flat growth
therefore earn half their respective weights. These weights are modelling choices.
The transformation rewards larger gains with diminishing increments. It cannot
distinguish the timing of profit or directly penalise a terminal backlog.
The [original rank score](tournament.md) remains available with `--scoring classic`.
