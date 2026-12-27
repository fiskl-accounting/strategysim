"""Decision checks for paired, synthetic engineering studies."""
from hashlib import sha256
from math import sqrt
from pathlib import Path
import platform
from statistics import mean, stdev
import subprocess

from strategysim import __version__


def score(row):
    return row["survived"], round(row["value"], 2)


def rank(rows):
    scores = [score(r) for r in rows]
    for r, key in zip(rows, scores):
        r["rank"] = 1 + sum(s > key for s in scores)
        r["joint"] = scores.count(key) > 1


def paired_interval(gains, minimum, failure):
    margin = 1.96 * stdev(gains) / sqrt(len(gains))
    low, high = mean(gains)-margin, mean(gains)+margin
    if failure:
        verdict = "Review survival before value"
    elif len(gains) < 30:
        verdict = "Too few markets for verdict"
    elif low > minimum:
        verdict = "Higher simulated value"
    elif high < -minimum:
        verdict = "Lower simulated value"
    else:
        verdict = "No clear difference"
    return dict(ci_low=low, ci_high=high, verdict=verdict)


def comparison(group, minimum):
    interval = paired_interval([r["value"] for r in group], minimum, any(r["failure_pair"] for r in group))
    return dict(**interval,
                beats_balanced=sum(r["vs_balanced"] > 0 for r in group),
                ties_balanced=sum(r["vs_balanced"] == 0 for r in group),
                best_plan=sum(r["best"] for r in group),
                joint_best=sum(r["joint_best"] for r in group))


def diagnostics(rows, opening_mrr):
    def ratio(num, den):
        total = sum(r[den] for r in rows)
        return sum(r[num] for r in rows)/total if total else None

    return dict(failures=sum(not r["survived"] for r in rows),
                marketing_per_add=ratio("marketing", "additions"),
                monthly_exit_rate=ratio("exits", "exposure"),
                y1_growth=mean(r["mrr12"] for r in rows)/opening_mrr-1 if opening_mrr else None,
                peak_debt=max(r["max_debt"] for r in rows),
                idle_months=mean(r["idle_months"] for r in rows),
                dropped_runs=sum(bool(r["dropped"]) for r in rows),
                constrained_runs=sum(r["constrained_months"] > 0 for r in rows))


def render(summary, minimum):
    lines = ["## Decision checks", "",
             f"Paired approximate 95% intervals estimate sampling error in mean USD gains over balanced. "
             f"The decision threshold is ${minimum:,.2f} in either direction. "
             "Intervals assume the input model and exclude calibration and model uncertainty. "
             "They cover individual comparisons, without adjustment for selecting a winner.",
             "", "| Plan | Mean gain | 95% interval | Five-year PV change | Continuation change | Verdict |",
             "|---|---:|---:|---:|---:|---|"]
    for r in summary:
        verdict = "Reference" if r["plan"] == "balanced" else r["verdict"]
        lines.append(f"| {r['plan']} | {r['mean_gain']:+,.2f} | {r['ci_low']:+,.2f} to {r['ci_high']:+,.2f} "
                     f"| {r['cash_pv_delta']:+,.2f} | {r['terminal_pv_delta']:+,.2f} | {verdict} |")
        if r["cash_pv_delta"]*r["mean_gain"] < 0:
            lines[-1] = lines[-1][:-1] + " **Reverses without continuation** |"
    lines.extend(["", "## Plausibility checks", "",
                  "Check these against business cohorts. Marketing per gross addition includes organic and "
                  "referred customers and excludes sales labour. It understates fully loaded cost when other "
                  "expenses apply. Monthly exits include switches and closures per opening customer-month. "
                  "Activation changes awareness. Trial conversion is unmeasured. Staffing changes leave payroll fixed. "
                  "Prices and competitor roadmaps follow synthetic assumptions.",
                  "", "| Plan | Failures | Marketing/add | Monthly exits | Year 1 MRR growth | Peak debt | "
                  "Mean idle months | Runs dropping work | Funding constrained runs |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for r in summary:
        metrics = [format(r[k], fmt) if r[k] is not None else "undefined"
                   for k, fmt in (("marketing_per_add", ".2f"), ("monthly_exit_rate", ".2%"),
                                  ("y1_growth", ".1%"))]
        lines.append(f"| {r['plan']} | {r['failures']} | {' | '.join(metrics)} | {r['peak_debt']:,.2f} "
                     f"| {r['idle_months']:.1f} | {r['dropped_runs']} | {r['constrained_runs']} |")
    if not any(r["peak_debt"] for r in summary):
        lines.extend(["", "**No technical debt accrued.** These runs provide no evidence about debt trade-offs."])
    return lines


def manifest(root, out, files):
    def git(*args):
        try:
            return subprocess.check_output(["git", *args], cwd=root, text=True,
                                           stderr=subprocess.DEVNULL, timeout=5).strip()
        except (OSError, subprocess.SubprocessError):
            return None

    status = git("status", "--porcelain", "--untracked-files=no")
    return dict(version=__version__, python=platform.python_version(),
                implementation=platform.python_implementation(), commit=git("rev-parse", "HEAD"),
                tracked_changes=None if status is None else bool(status),
                sha256={f: sha256((Path(out)/f).read_bytes()).hexdigest() for f in files})
