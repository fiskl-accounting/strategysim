"""Rotate CEOs through every seat of a quarterly market."""
import argparse
import json
from math import fsum
from pathlib import Path
from statistics import mean

from . import __version__
from .__main__ import write
from .engine import Engine, Scenario
from .quarterly import Quarterly, scripted

METRICS = ("profit", "mrr_growth", "share")


def classic_score(rows):
    """Survival plus pairwise wins, with half credit for numerical ties."""
    for row in rows:
        points = 25 * row["survived"]
        for key in METRICS:
            value = round(row[key], 8)
            others = [round(r[key], 8) for r in rows if r is not row]
            points += 25 * mean(1 if value > v else .5 if value == v else 0 for v in others)
        row["points"] = points


# Keep the v0.4 scoring helper available to existing Python callers.
score = classic_score


def magnitude_score(rows):
    """Bounded outcomes against a fixed starting base, independent of rivals' ranks."""
    def scale(x):
        return .5 + .5 * x / (1 + abs(x))

    for r in rows:
        r["points"] = r["survived"] * (25 + 35 * scale(r["profit_ratio"])
                                       + 20 * scale(r["mrr_growth"]) + 20 * r["share"])


def match(scenario, lineup, seed, quarters, replay=None, scoring="magnitude"):
    if scoring not in ("classic", "magnitude"):
        raise ValueError("Unknown scoring rule")
    engine = Engine(scenario, seed)
    if set(lineup) != set(engine.companies) or len(lineup) < 2 or quarters < 1:
        raise ValueError("Provide one CEO per company, at least two companies and one quarter")
    opening = {r["company"]: r for r in engine.opening_rows()}
    if any(r["mrr"] <= 0 for r in opening.values()):
        raise ValueError("Each company needs positive opening MRR")
    def with_horizon(ceo):
        return lambda view: ceo(dict(view, tournament_quarters=quarters, scoring=scoring))

    game = Quarterly(engine, {i: with_horizon(pair[1]) for i, pair in lineup.items()}, replay)
    board = []
    for q in range(quarters):
        cash = {i: state.cash for i, state in engine.state.items()}
        monthly = []
        for _ in range(3):
            monthly.extend(engine.step(game.decide())[0])
        closing = engine.opening_rows()
        for r in closing:
            i = r["company"]
            plan = game.log[q].get(i)
            board.append(dict(quarter=q+1, ceo=lineup[i][0], company=i,
                              customers=r["customers"], mrr=r["mrr"], cash=r["cash"],
                              profit=r["cash"]-cash[i], active=r["active"], plan=plan))
            if scenario.economics:
                board[-1].update(technical_debt=engine.state[i].technical_debt,
                                 satisfaction=engine.mean_satisfaction(i),
                                 **{key: fsum(m[key] for m in monthly if m["company"] == i)
                                    for key in ("maintenance", "feature_rd", "support_cost")})
    total = fsum(r["customers"] for r in closing)
    results = []
    for r in closing:
        i = r["company"]
        results.append(dict(ceo=lineup[i][0], company=i, survived=int(r["active"]),
                            profit=r["cash"]-opening[i]["cash"],
                            mrr_growth=r["mrr"]/opening[i]["mrr"]-1,
                            share=r["customers"]/total if total else 0))
        results[-1]["profit_ratio"] = results[-1]["profit"] / (opening[i]["mrr"] * 3 * quarters)
    (classic_score if scoring == "classic" else magnitude_score)(results)
    return results, board, game.log


def board_report(board):
    lines = ["# Quarterly board report"]
    for row in board:
        title = f"## Quarter {row['quarter']}"
        if title not in lines:
            lines.extend(["", title])
        plan = row["plan"]
        lines.extend(["", f"### {row['ceo']} ({row['company']})", "",
                      f"Quarterly profit ${row['profit']:,.0f} · Closing MRR ${row['mrr']:,.0f} · "
                      f"Cash ${row['cash']:,.0f} · Accounts {row['customers']:,.0f}"])
        if "technical_debt" in row:
            sat = row["satisfaction"]
            rating = f"{sat:.1%}" if sat is not None else "no subscribers"
            lines.extend(["", f"Technical debt ${row['technical_debt']:,.0f} · Satisfaction {rating} · "
                          f"Maintenance ${row['maintenance']:,.0f} · Feature R&D ${row['feature_rd']:,.0f} · "
                          f"Support ${row['support_cost']:,.0f}"])
        if plan:
            lines.extend(["", f"Monthly plan at ${plan['price']:.2f} per account with "
                          f"${plan['marketing']:,.0f} marketing and ${plan['rd']:,.0f} R&D.", "",
                          "    " + json.dumps(plan["roadmap"]),
                          "    " + json.dumps(plan["rationale"], ensure_ascii=True)])
        if not row["active"]:
            lines.extend(["", "Insolvent at quarter end."])
    return "\n".join(lines) + "\n"


def tournament(scenario, entrants, seeds, quarters, output, scoring="magnitude"):
    seats = sorted(c.id for c in scenario.companies)
    players = list(entrants.items())
    if len(players) != len(seats) or not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Require one distinct CEO per seat and distinct seeds")
    output.mkdir(parents=True, exist_ok=False)
    all_rows = []
    for seed in seeds:
        for rotation in range(len(seats)):
            lineup = dict(zip(seats, players[rotation:] + players[:rotation]))
            results, board, log = match(scenario, lineup, seed, quarters, scoring=scoring)
            folder = output / f"seed-{seed}-rotation-{rotation}"
            folder.mkdir()
            (folder / "board.md").write_text(board_report(board), encoding="utf-8")
            for name, data in [("board", board), ("decisions", log)]:
                (folder / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
            all_rows.extend(dict(seed=seed, rotation=rotation, **r) for r in results)
    summary = []
    for name in entrants:
        rows = [r for r in all_rows if r["ceo"] == name]
        summary.append(dict(ceo=name, games=len(rows), **{
            key: mean(r[key] for r in rows) for key in ("points", "survived", *METRICS)}))
    summary.sort(key=lambda r: -r["points"])
    write(output / "matches.csv", all_rows)
    write(output / "leaderboard.csv", summary)
    return summary


def main():
    from .learned import trained, retrained
    from .providers import provider
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scenario", type=Path)
    p.add_argument("--entrant", action="append", help="Unique LABEL=adaptive|steady|trained|retrained|provider:model")
    p.add_argument("--seeds", type=int, nargs="+", default=[42])
    p.add_argument("--quarters", type=int, default=12)
    p.add_argument("--scoring", choices=["classic", "magnitude"], default="magnitude")
    p.add_argument("--max-calls", type=int, default=0)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        raw = json.loads(args.scenario.read_text(encoding="utf-8"))
        scenario = Scenario.from_dict(raw)
        local = {"steady": lambda v: scripted(v, False), "adaptive": scripted, "trained": trained,
                 "retrained": retrained}
        specs = {}
        for item in args.entrant or [f"{n}={n}" for n in ("steady", "adaptive", "trained")]:
            label, spec = item.split("=", 1)
            if not label.isidentifier() or label in specs:
                raise ValueError("Use distinct identifier labels")
            specs[label] = spec
        if args.quarters < 1:
            raise ValueError("Quarters must be positive")
        calls = sum(s not in local for s in specs.values()) * len(specs) * args.quarters * len(args.seeds)
        if calls > args.max_calls:
            raise ValueError(f"Up to {calls} model calls required. Set --max-calls explicitly.")
        entrants = {k: local[s] if s in local else provider(*s.split(":", 1))
                    for k, s in specs.items()}
        summary = tournament(scenario, entrants, args.seeds, args.quarters, args.output, args.scoring)
        manifest = dict(version=__version__, scoring=args.scoring, entrants=specs, seeds=args.seeds,
                        quarters=args.quarters, maximum_calls=calls)
        for name, data in [("manifest", manifest), ("scenario", raw)]:
            (args.output / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        for row in summary:
            print(f"{row['ceo']:20} {row['points']:6.2f} points | {row['games']} games")
    except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
