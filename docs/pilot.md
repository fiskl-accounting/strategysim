# Hire both now or test one salesperson?

    python3 -m examples.pilot benchmarks/saas/helpdesk.json scenarios/lifecycle.json scenarios/strategy.json scenarios/pilot.json --output runs/pilot

Run from a fresh checkout. Use --check in place of --output and its path to
validate, or add --markets 10 for a smoke run. Use a new folder per run.
Copy the input files to change assumptions. No model access is needed.

## What the pilot can see

The [sales project](../scenarios/strategy.json) defines two hires. Each costs
half the annual programme, including overhead. The [pilot](../scenarios/pilot.json)
selects that independent sales project by ID. Its only effect must be
paid_accounts_per_rep (up to 500). Other projects are excluded.

1. Hire one rep for pilot_months. Launch month two and a four-month ramp
   yield 0, 0.25 and 0.50 full rep-months in the first quarter. Count only
   incremental paying signups. Baseline intake is excluded.
2. Divide the count by total ramp exposure. If this meets minimum_monthly_payers,
   keep the first and start a second hire next month with a fresh ramp.
   Otherwise release the first and pay exit_cost once the next month.
   Retained accounts continue to pay after stopping.
3. Charge research_cost once at month one for the adaptive policy. Combined
   pilot fees cannot exceed first-year savings on the delayed second hire.
   Fixed costs accrue monthly until funding ends. Use a funding window long
   enough for the second rep to sell. The default threshold of nine comes
   from the prior three-year break-even estimate and stays fixed at both horizons.

Seven signups qualify at month three. That gives an estimated 9.33 per
full rep-month, with an exact central 95% Poisson interval of 3.75–19.23.
The rule acts on the point estimate. It does not require statistical
significance. The interval assumes a known ramp and constant underlying rate.

## Matched controls and information value

The [cohort engine](lifecycle.md) charges service and delivery, tracks churn
and seat changes, and calculates cumulative contribution without terminal value.
Each market shares demand, pricing and retention across plans. Conditional on
execution, both reps have the same sampled underlying rate with independent
Poisson counts matched by rep and month of tenure. A common execution failure
sets both rates to zero. Set independent_failure to true in the pilot JSON to
draw the second rep's success independently. A real team may also differ in
skill or compete for leads. The benchmark omits those effects.

- **Hold** makes no additional hires. **Immediate** hires both on day one.
- **Delayed** starts with one and always hires the second after the window.
  **Stop** always ends the pilot. Both skip measurement fees.
- **Pilot** chooses between delayed and stop solely from the observed prefix.
  The difference from immediate equals delayed minus immediate, plus the gain
  from acting versus delayed before fees, less research cost.
- The gross signal figure compares the rule before fees with whichever fixed
  staged policy has the higher sample mean across all markets at that horizon.
  Net signal deducts the study fee. This is the value of a particular rule
  and can be negative. The selected comparison is exploratory.

findings.json includes mean gains, paired normal 95% intervals, P10, wins
and ties. The verdict uses the lifecycle materiality threshold and requires
at least 30 markets. Intervals describe uncertainty in a simulated mean.
P10 describes variation across markets. Neither establishes external validity.
Freeze rules and use disjoint seeds before evaluating a tuned threshold.

observations.csv records decisions and count intervals. simulated_rate is
the first rep's hidden rate for audit only. markets.csv contains outcomes by
seed, plan and horizon. first_market.csv includes one monthly ledger per plan.
research.zip includes the inputs and outputs for replay on the same revision.

## Reproduce the sensitivity study

    python3 benchmarks/saas/pilot.py --output runs/pilot-suite

Each case reuses 1,500 seeds. The base assumes 8–24 monthly paying teams per
fully ramped rep and a 10% shared chance of failure. Change one input at a time
to halve productivity, pilot six months, fund just one year, raise failure to
30%, remove failure, or separate failure by rep. These are synthetic cases.

The base pilot gains about USD 40,000 versus immediate hiring in year one
while both trail hold. At three years the pilot trails immediate by USD 56,000.
At 4–12 teams per rep per month the pilot leads immediate by USD 116,000.
