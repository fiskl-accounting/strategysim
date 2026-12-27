"""Conditional comparisons and descriptive sensitivity of relative roadmap value."""
from statistics import correlation, mean

from examples import integrity
from strategysim.__main__ import write


def ranks(xs):
    """Midranks keep ties, including discrete and clipped draws, neutral."""
    positions = {}
    for i, x in enumerate(sorted(xs)):
        positions.setdefault(x, []).append(i)
    lookup = {x: mean(p) for x, p in positions.items()}
    return [lookup[x] for x in xs]


def summarise(out, design, data):
    n = len(data)
    baseline = design["baseline"]
    plans = [p for p in design["model"]["plans"] if p != baseline]
    summary, sensitivity = [], []
    minimum = design["model"]["team"].get("minimum_gain", 0)
    lines = ["# Matched roadmap experiment", "",
             f"{n:,} synthetic markets. Each change measures discounted USD relative to **{baseline}**. "
             "Ranks compare alternatives only. Solvent companies rank first. Joint leaders are shown separately. "
             f"The minimum decision threshold is USD {minimum:,.2f}.",
             ""]
    if design["legacy_stream"]:
        lines += ["**Historical replay only.** Parameter and demand draws reuse the same random stream. "
                  "Use independent streams for new decisions.", ""]
    lines += ["| Plan | Outright first | Joint first | Mean change | Approx. 95% interval | Failures | Verdict vs control |",
              "|---|---:|---:|---:|---:|---:|---|"]
    inputs = {k: ranks([d[k] for d, _ in data]) for k in data[0][0] if k != "seed"}
    by_seed = [{r["plan"]: r for r in rows} for _, rows in data]
    centre = [mean(row[p]["increment"] for p in plans) for row in by_seed]
    for p in plans:
        rows = [r[p] for r in by_seed]
        pairs = []
        for r, market in zip(rows, by_seed):
            first = r["rank"] == 1 and r["survived"]
            score, base = integrity.score(r), integrity.score(market[baseline])
            pairs.append(dict(value=r["increment"], failure_pair=not (score[0] and base[0]),
                              best=first and not r["joint"], joint_best=first and r["joint"],
                              vs_balanced=int(score > base)-int(score < base)))
        stats = integrity.comparison(pairs, minimum)
        stats["beats_control"] = stats.pop("beats_balanced")
        stats["ties_control"] = stats.pop("ties_balanced")
        avg = mean(r["increment"] for r in rows)
        failures = sum(not r["survived"] for r in rows)
        cash_gain = mean(m[p]["cash_pv"]-m[baseline]["cash_pv"] for m in by_seed)
        reversals = sum((m[p]["cash_pv"]-m[baseline]["cash_pv"])*m[p]["increment"] < 0 for m in by_seed)
        summary.append(dict(plan=p, markets=n, mean_gain=avg, failures=failures,
                            operating_gain=cash_gain, continuation_gain=avg-cash_gain,
                            continuation_reversals=reversals, **stats))
        lines.append(f"| {p} | {stats['best_plan']} | {stats['joint_best']} | {avg:+,.0f} | "
                     f"{stats['ci_low']:+,.0f} to {stats['ci_high']:+,.0f} | {failures} | {stats['verdict']} |")
        relative = ranks([r["increment"]-mid for r, mid in zip(rows, centre)])
        for name, x in inputs.items():
            if len(set(x)) > 1 and len(set(relative)) > 1:
                sensitivity.append(dict(plan=p, input=name, spearman=correlation(x, relative)))
    write(out/"summary.csv", summary)
    sensitivity.sort(key=lambda r: -abs(r["spearman"]))
    write(out/"sensitivity.csv", sensitivity)
    top = max(summary, key=lambda row: (-row["failures"], row["mean_gain"]))["plan"]
    displaced = sum(m[top]["rank"] > 1 for m in by_seed)
    lines += ["", f"**{top}** leads by fewest failures then average gain. It fell below first place "
              f"in {displaced:,} of {n:,} markets. Control failures total "
              f"{sum(not m[baseline]['survived'] for m in by_seed):,}.",
              "", "## Effect of continuation", "",
              "| Plan | Five-year PV change | Continuation change | Markets changing sign |",
              "|---|---:|---:|---:|"]
    for r in summary:
        lines.append(f"| {r['plan']} | {r['operating_gain']:+,.0f} | {r['continuation_gain']:+,.0f} | "
                     f"{r['continuation_reversals']} |")
    lines += ["", "## Assumptions to investigate", "",
              "Spearman correlations relate each draw to a plan's value above the alternatives' mean. "
              "These associations depend on the chosen ranges and cannot establish causation.", ""]
    for p in plans:
        top = [r for r in sensitivity if r["plan"] == p][:3]
        if top:
            lines.append(f"- **{p}** — " + ", ".join(f"{r['input']} ({r['spearman']:+.2f})" for r in top))
    lines += ["", "The interval measures sampling error for the paired mean against the control. "
              "It does not compare the top two plans. Win frequencies describe the configured scenarios. "
              "Review solvency and calibration before applying results to a business."]
    (out/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
