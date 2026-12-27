"""Matched portfolio decisions in an existing private calibration workspace."""
import argparse
import json
import re
from pathlib import Path
from statistics import mean, median, quantiles
from tempfile import TemporaryDirectory

from examples import calibrate as c, studio
from examples.holdout import compare
from strategysim import __version__, portfolio as model


def memory(root):
    events = c.entries(root)
    studies = [r for r in events if r["kind"] in ("portfolio", "study")]
    last = studies[-1] if studies else None
    changed = {}
    if last and last["kind"] == "portfolio":
        name = last["name"]
        if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,60}", name):
            raise ValueError("Invalid journal study name")
        saved = studio.load(root/"portfolios"/name/"profile.json")
        current, _ = c.current(root)
        changed = {k: [saved[k], v] for k, v in current.items() if saved[k] != v}
    return dict(last=last, profile_changes=changed,
                questions=[r["follow_up"] for r in events if r.get("follow_up")],
                notes=[r["text"] for r in events if r["kind"] == "note"],
                portfolios=[r["name"] for r in studies if r["kind"] == "portfolio"])


def run(root, name, *, experiment=None, follow=None, metric="cash"):
    if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,60}", name):
        raise ValueError("Choose a short alphanumeric name")
    dest = root/"portfolios"/name
    if dest.exists():
        raise FileExistsError("Use a new study name")
    context = memory(root)
    if follow is not None:
        if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,60}", follow) or follow not in context["portfolios"]:
            raise ValueError("Unknown parent study")
        parent = dest.parent/follow
        p, e, prior, evidence = (studio.load(parent/f) for f in
                                 ("profile.json", "experiment.json", "summary.json", "evidence.json"))
        if prior["version"] != __version__ or not e["response"]:
            raise ValueError("Use a same-version study with active competitors")
        e["response"] = 0
        metric = prior["metric"]
    else:
        p, evidence = c.current(root)
        e = experiment
    model.validate(e)
    studio.validate_profile(p)
    if not p["monthly_fee"]:
        raise ValueError("Supply a positive cost per assisted capacity block")
    rows, breakdown = [], []
    for seed in range(e["start"], e["start"]+e["markets"]):
        scores = {}
        for label, plan in e["strategies"].items():
            score, cells = model.simulate(p, e, plan, seed)
            scores[label] = dict(seed=seed, strategy=label, **score)
            breakdown.extend(dict(seed=seed, strategy=label, region=r, segment=s, **values)
                             for (r, s), values in cells.items())
        rows.append(scores)
    outcomes = {label: dict(insolvent=sum(not row[label]["solvent"] for row in rows),
                            **{k: mean(row[label][k] for row in rows)
                               for k in ("value_score", "contribution", "mrr", "waiting", *model.FUNCTIONS)})
                for label in e["strategies"]}
    primary = "contribution" if metric == "cash" else "value_score"
    winner = max(outcomes, key=lambda label: outcomes[label][primary])
    comparisons = []
    for label in outcomes:
        base = e["baseline"]
        if label == base:
            continue
        pair = compare(rows, label, base)
        gains = [r[label]["contribution"]-r[base]["contribution"] for r in rows]
        pair.update(cash_wins=sum(d >= .005 for d in gains), cash_losses=sum(d <= -.005 for d in gains))
        pair["metric"] = metric
        if metric == "cash":
            cuts = quantiles(gains, n=10, method="inclusive")
            pair.update(score_delta=pair["mean_delta"], mean_delta=mean(gains),
                        median_delta=median(gains), p10=cuts[0], p90=cuts[-1],
                        wins=pair["cash_wins"], losses=pair["cash_losses"],
                        ties=len(rows)-pair["cash_wins"]-pair["cash_losses"])
        else:
            pair["score_delta"] = pair["mean_delta"]
        comparisons.append(pair)
    summary = dict(version=__version__, metric=metric, winner=winner, model="portfolio",
                   outcomes=outcomes, comparisons=comparisons, parent=follow)
    cells = {}
    for row in breakdown:
        key = (row["strategy"], row["region"], row["segment"])
        aggregate = cells.setdefault(key, dict(active=0., mrr=0., waiting=0., acquisition=0.))
        for k in aggregate:
            aggregate[k] += row[k]/e["markets"]
    summary["breakdown"] = [dict(strategy=a, region=b, segment=d, **v) for (a,b,d),v in cells.items()]
    if follow:
        summary.update(previous_winner=prior["winner"],
                       response_effect={k: prior["outcomes"][k][primary]-v[primary] for k, v in outcomes.items()})
    challenger = max((k for k in outcomes if k != winner), key=lambda k: outcomes[k][primary])
    gap = outcomes[winner][primary]-outcomes[challenger][primary]
    summary.update(runner_up=challenger, mean_lead=gap)
    if e["response"]:
        suggestion = f"Does {winner} still lead {challenger} without competitive responses?"
    elif follow and prior["winner"] != winner:
        suggestion = f"The leader changed from {prior['winner']} to {winner}. Test intermediate response strengths."
    else:
        suggestion = f"Does {winner} still lead {challenger} with active competitors on fresh market seeds?"
    summary["next_question"] = suggestion
    dest.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/"run"
        folder.mkdir()
        for filename, value in (("profile", p), ("experiment", e), ("summary", summary), ("evidence", evidence)):
            c.dump(folder/(filename+".json"), value)
        studio.write(folder/"markets.csv", [v for r in rows for v in r.values()])
        studio.write(folder/"segments.csv", breakdown)
        (folder/"report.html").write_text(studio.render(p, e, summary, rows), encoding="utf-8")
        folder.rename(dest)
    return c.append(root, "portfolio", name=name, title=e["title"], markets=e["markets"],
                    start=e["start"], response=e["response"], **{k:v for k,v in summary.items() if k not in ("version", "breakdown")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    init = sub.add_parser("init")
    init.add_argument("root", type=Path)
    init.add_argument("--business", required=True)
    sub.add_parser("template")
    sub.add_parser("memory").add_argument("root", type=Path)
    for key in ("run", "follow"):
        cmd = sub.add_parser(key)
        cmd.add_argument("root", type=Path)
        if key == "follow":
            cmd.add_argument("parent")
        else:
            cmd.add_argument("experiment", type=Path)
            cmd.add_argument("--metric", choices=["score", "cash"], default="cash")
        cmd.add_argument("name")
    a = parser.parse_args()
    try:
        if a.action == "init":
            c.init(a.root, a.business)
            c.dump(a.root/"portfolio.json", model.DEFAULT)
            data = dict(business=a.business, plan=str(a.root/"portfolio.json"),
                        question=model.DEFAULT["title"], markets=model.DEFAULT["markets"])
        elif a.action == "template":
            data = model.DEFAULT
        elif a.action == "memory":
            data = memory(a.root)
        elif a.action == "follow":
            data = run(a.root, a.name, follow=a.parent)
        else:
            data = run(a.root, a.name, experiment=studio.load(a.experiment), metric=a.metric)
        print(json.dumps(data, indent=2))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
