"""Quarter-at-a-time shared market for independent CEO agents."""
import argparse
from itertools import permutations
from statistics import mean
import json
from pathlib import Path
from random import Random
from zipfile import ZipFile, ZIP_DEFLATED

from strategysim import __version__, quarterly, tournament, providers, engineering
from strategysim.__main__ import write
from strategysim.engine import Engine, Scenario

ROOT = Path(__file__).resolve().parents[1]
SEATS = ("fiskl", "quickbooks", "xero", "sage")
RULES = """You run one synthetic accounting vendor. Maximise the final score while staying solvent.
Survival earns 25 plus 35 for scaled profit ratio (profit / opening MRR / total months),
20 for scaled fractional MRR growth and 20 times paying account share.
Scaling is 0.5 + 0.5*x/(1+abs(x)). Insolvency scores zero.
Set monthly USD price within price_range. Monthly marketing + rd cannot exceed monthly_limit.
Price applies to existing customers too. R&D first pays 25% of rd_scale for maintenance
plus outstanding debt. Unpaid work degrades quality. Remaining investment releases after
rd_delay months. Customers consider fit, price, marketing and switching friction.
Rival customer estimates are noisy and capabilities rounded. Future demand is hidden.
Return one JSON object with price, marketing, rd, roadmap (at most two capability shares
summing to one, empty if no rd), targeting (marketing segment shares summing to one),
and rationale (1–500 character public decision summary). Decisions bind for three months."""


LONG_RULES = """Maximise the present value of 60 monthly profits plus 24 months of continuation
at the final price with normal marketing and payroll, discounted at 1% monthly.
Survival ranks ahead of failure. Monthly R&D above $12,000 cannot increase throughput.
Three seniors, two juniors and one designer can complete about one capability milestone
per six fully funded months. Each adds .065 to the capability after QA. Partial progress
persists when priorities change. Incomplete milestones receive no sale credit.
"""


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def start(root, quarters=4, seed=18001, mode="external", five_year=False):
    if five_year:
        quarters = 20
    if type(quarters) is not int or not 1 <= quarters <= 20 or type(seed) is not int:
        raise ValueError("Use 1–20 quarters and an integer seed")
    raw = read(ROOT/"scenarios/accounting.json")
    raw["companies"] = [c for c in raw["companies"] if c["id"] in SEATS]
    raw["economics"] = {}
    raw["market_shock"] = .35
    if five_year:
        raw.update(rd_efficiency=0, rd_delay=1)
    root.mkdir(parents=True, exist_ok=False)
    dump(root/"match.json", dict(version=__version__, mode=mode, five_year=five_year, scenario=raw, seed=seed, quarters=quarters))
    dump(root/"decisions.json", [])
    return advance(root, prepare=True)


def packet(engine, company, config, log, months):
    view = quarterly.briefing(engine, company, engine.baseline_decisions()[company])
    q = view["quarter"]
    # Identical market research for every observer of a given competitor.
    for rival, info in view["competitors"].items():
        rng = Random(f"{config['seed']}/{q}/{rival}")
        info["customers"] = round(info["customers"]*rng.uniform(.85, 1.15), -1)
        info["capabilities"] = {k: round(x, 1) for k, x in info["capabilities"].items()}
        info["quality"] = round(info["quality"], 1)
    view.update(instructions=RULES, tournament_quarters=config["quarters"], scoring="magnitude",
                own_mrr=engine.mrr(company), past_plans=[x[company] for x in log],
                last_quarter=[{k: row[k] for k in ("month", "profit", "mrr", "acquired", "lost", "customers")}
                              for row in months if row["company"] == company][-3:])
    if config.get("five_year"):
        view.update(scoring="value", progress=engine.delivery[company].progress.copy(),
                    instructions=LONG_RULES + RULES[RULES.index("Set monthly"):].replace(
                        "Remaining investment releases after", "Completed milestones release after"))
    return view


def play(config, log):
    if tuple(c["id"] for c in config["scenario"]["companies"]) != SEATS:
        raise ValueError("Expected four standard seats")
    engine = Engine(Scenario.from_dict(config["scenario"]), config["seed"])
    if config.get("five_year"):
        engine.delivery = {i: engineering.Delivery(config["seed"], i) for i in engine.companies}
    game = quarterly.Quarterly(engine, {}, replay=log)
    months, flows, products, markets, segments = [], [], [], [], []
    if len(log) > config["quarters"]:
        raise ValueError("Too many decisions")
    for _ in range(3*len(log)):
        plans = game.decide()
        company, market, flow = engine.step(plans)
        if config.get("five_year"):
            for seat, decision in plans.items():
                if engine.state[seat].active:
                    engine.delivery[seat].fund(engine, seat, decision)
        months.extend(company)
        markets.extend(market)
        flows.extend(flow)
        features, accounts = engine.product_rows(plans)
        products.extend(features)
        segments.extend(accounts)
    return engine, dict(months=months, markets=markets, flows=flows, products=products, segments=segments)


def advance(root, *, prepare=False, scripted=False):
    config = read(root/"match.json")
    log = read(root/"decisions.json")
    if config["version"] != __version__:
        raise ValueError("Replay with the recorded StrategySim version")
    engine, ledgers = play(config, log)
    while True:
        quarter = len(log)+1
        if quarter > config["quarters"] or not engine.baseline_decisions():
            return finish(root, config, log, ledgers, engine)
        plans = {}
        for company in engine.baseline_decisions():
            directory = root/company
            directory.mkdir(exist_ok=True)
            view = packet(engine, company, config, log, ledgers["months"])
            if prepare:
                dump(directory/f"q{quarter}.json", view)
                continue
            plan = (quarterly.scripted(view) if scripted else
                    read(directory/f"plan{quarter}.json"))
            try:
                quarterly.validate(view, plan)
            except ValueError as exc:
                raise ValueError(f"{company} Q{quarter} — {exc}") from exc
            plans[company] = plan
        if prepare:
            return dict(quarter=quarter, seats=list(engine.baseline_decisions()))
        log.append(plans)
        engine, ledgers = play(config, log)
        pending = root/"pending.json"
        dump(pending, log)
        pending.replace(root/"decisions.json")
        prepare = not scripted


def finish(root, config, log, ledgers, engine):
    if config.get("five_year"):
        return value_report(root, config, log, ledgers, engine)
    scene = Scenario.from_dict(config["scenario"])
    seats = {c.id: (c.id, quarterly.scripted) for c in scene.companies}
    scores, board, _ = tournament.match(scene, seats, config["seed"], len(log), replay=log)
    scores.sort(key=lambda r: -r["points"])
    for row in scores:
        end = next(r for r in reversed(board) if r["company"] == row["company"])
        row.update(mrr=end["mrr"], customers=end["customers"], cash=end["cash"])
    report = ["# Shared accounting market", "", f"Decision source: {config.get('mode', 'external')}.",
              "Survival and profit, MRR growth and subscriber share determine the score. Seat names are labels, not vendor forecasts.",
              "",
              "Synthetic vendor profiles. Illustrative USD results. All seats share one customer pool.",
              "", "| Seat | Score | Profit | Closing MRR | Accounts |",
              "|---|---:|---:|---:|---:|"]
    report.extend(f"| {r['company']} | {r['points']:.2f} | ${r['profit']:,.0f} | ${r['mrr']:,.0f} | {r['customers']:,.0f} |"
                  for r in scores)
    report.extend(["", tournament.board_report(board)])
    return archive(root, ledgers, scores, report)


def value_report(root, config, log, ledgers, engine):
    values = engineering.continuation(engine, ledgers["months"])
    scores = []
    for row in engine.opening_rows():
        seat = row["company"]
        scores.append(dict(company=seat, survived=row["active"], mrr=row["mrr"],
                           profit=row["cash"]-engine.companies[seat].cash, **values[seat]))
    scores.sort(key=lambda r: (r["survived"], r["value"]), reverse=True)
    report = ["# Five-year boardroom", "", "Simulated USD. Terminal is measured at month 60.",
              "Total present value discounts both operating profits and continuation at 1% per month.",
              "", "| Seat | Profit | Closing MRR | Terminal | Present value |", "|---|---:|---:|---:|---:|"]
    for r in scores:
        report.append(f"| {r['company']} | ${r['profit']:,.0f} | ${r['mrr']:,.0f} | ${r['terminal']:,.0f} | ${r['value']:,.0f} |")
    report.extend(["", "## Decisions", ""])
    for q, plans in enumerate(log, 1):
        report.extend([f"### Quarter {q}", "", "    "+json.dumps(plans), ""])
    return archive(root, ledgers, scores, report)


def archive(root, ledgers, scores, report):
    (root/"report.md").write_text("\n".join(report), encoding="utf-8")
    for name, data in dict(ledgers, scores=scores).items():
        write(root/f"{name}.csv", data)
    with ZipFile(root/"match.zip", "w", ZIP_DEFLATED) as z:
        for name in ["match.json", "decisions.json", "report.md", "scores.csv",
                     *[k+".csv" for k in ledgers]]:
            z.write(root/name, name)
    return scores


def rotate(root):
    """Assign complete decision paths to every starting product, with no further inference."""
    config = read(root/"match.json")
    log = read(root/"decisions.json")
    if config["version"] != __version__ or len(log) != config["quarters"] or any(set(q) != set(SEATS) for q in log):
        raise ValueError("Need a complete same-version match with four plans per quarter")
    scene = Scenario.from_dict(config["scenario"])
    rows = []
    for index, order in enumerate(permutations(SEATS)):
        lineup = {seat: (source, quarterly.scripted) for seat, source in zip(SEATS, order)}
        replay = [{seat: q[source] for seat, source in zip(SEATS, order)} for q in log]
        if config.get("five_year"):
            engine, ledgers = play(config, replay)
            values = engineering.continuation(engine, ledgers["months"])
            scores = [dict(ceo=lineup[seat][0], company=seat, points=v["value"],
                           profit=engine.state[seat].cash-engine.companies[seat].cash)
                      for seat, v in values.items()]
        else:
            scores, _, _ = tournament.match(scene, lineup, config["seed"], len(log), replay=replay)
        best = max(r["points"] for r in scores)
        for row in scores:
            rows.append(dict(assignment=index, first=int(row["points"] == best), **row))
    write(root/"rotations.csv", rows)
    summary = []
    for field in ("ceo", "company"):
        for seat in SEATS:
            sample = [r for r in rows if r[field] == seat]
            summary.append(dict(group=field, seat=seat, firsts=sum(r["first"] for r in sample),
                                points=mean(r["points"] for r in sample),
                                profit=mean(r["profit"] for r in sample)))
    write(root/"rotation_summary.csv", summary)
    return summary


def automate(root, specs, max_calls):
    """Explicit caller-selected providers only. Persist each validated response."""
    if max_calls is None or max_calls < 1:
        raise ValueError("Set --max-calls to a positive per-invocation request cap")
    assignments = {}
    for spec in specs:
        seat, _, model = spec.partition("=")
        provider, _, name = model.partition(":")
        if seat not in SEATS or seat in assignments or provider not in (*providers.KEYS, "bedrock") or not name:
            raise ValueError("Use one --model seat=provider:model per seat")
        assignments[seat] = (provider, name)
    if set(assignments) != set(SEATS):
        raise ValueError("Specify all four CEOs")
    marker = root/"lineup.json"
    if marker.exists():
        if read(marker) != sorted(specs):
            raise ValueError("Resume with the original lineup")
    else:
        if read(root/"decisions.json") or any(root.glob("*/plan*.json")):
            raise ValueError("Use a fresh start for automated inference")
        dump(marker, sorted(specs))
        dump(root/"match.json", read(root/"match.json") | {"mode": sorted(specs)})
    calls = 0
    result = advance(root, prepare=True)
    while isinstance(result, dict):
        q = result["quarter"]
        for seat in result["seats"]:
            path = root/seat/f"plan{q}.json"
            if path.exists():
                continue
            if calls >= max_calls:
                return dict(paused=True, calls=calls, quarter=q)
            view = read(root/seat/f"q{q}.json")
            calls += 1
            plan = providers.provider(*assignments[seat])(view)
            quarterly.validate(view, plan)
            dump(path, plan)
        result = advance(root)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "advance", "resume", "benchmark", "rotate", "automate"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--five-year", action="store_true")
    parser.add_argument("--quarters", type=int, default=4)
    parser.add_argument("--seed", type=int, default=18001)
    parser.add_argument("--model", action="append", default=[])
    parser.add_argument("--max-calls", type=int)
    a = parser.parse_args()
    try:
        if a.action == "automate":
            result = automate(a.root, a.model, a.max_calls)
        elif a.action == "rotate":
            result = rotate(a.root)
        elif a.action in ("start", "benchmark"):
            result = start(a.root, a.quarters, a.seed, "scripted" if a.action == "benchmark" else "external", a.five_year)
            if a.action == "benchmark":
                result = advance(a.root, scripted=True)
        else:
            result = advance(a.root, prepare=a.action == "resume")
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
