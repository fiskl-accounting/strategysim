"""Equal-capital acquisition experiments using the v0.7 subscription economics."""
import argparse
from collections import defaultdict
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import json
import sys
from pathlib import Path

from . import __version__
from .__main__ import write
from .distribution import Deal
from .engine import finite
from . import evaluation as ev, valuation as val
from .providers import completion


@dataclass(frozen=True)
class Limits:
    budget: float
    monthly_sales_limit: float
    direct_delay: int
    partner_delay: int
    onboarding_slots: int
    reinvest: float

    def __post_init__(self):
        for name in ("direct_delay", "partner_delay", "onboarding_slots"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f"{name} must be a positive integer")
        finite(self.budget, "budget", minimum=.01)
        finite(self.monthly_sales_limit, "monthly_sales_limit", minimum=.01)
        finite(self.reinvest, "reinvest", maximum=1)


STRATEGIES = {"direct": 1, "accountant": 0, "hybrid": .5}


def fixed(share):
    return lambda view: dict(direct_share=share, spend_fraction=1, rationale="Fixed allocation")


def parse_response(reply):
    """Accept one JSON object with optional prose or Markdown around it."""
    text = reply.strip().lstrip("\ufeff").strip()
    if not text:
        raise ValueError("Empty model response (no text)")
    start = text.find("{")
    if start < 0:
        raise ValueError(f"No JSON object in response ({len(text)} characters)")
    if "[" in text[:start] or "}" in text[:start]:
        raise ValueError("Expected one decision object, not an array or fragment")
    result, end = json.JSONDecoder().raw_decode(text, start)
    if any(c in text[end:] for c in "{}[]"):
        raise ValueError("Ambiguous response. Expected exactly one decision object")
    return result


def prepare_notes(plan, view):
    """Bound live commentary without modifying allocations or forecasts."""
    changes = []
    reason = plan.get("rationale")
    if isinstance(reason, str) and reason.strip() and len(reason) > 500:
        plan["rationale"] = reason.strip()[:499] + "…"
        changes.append(f"shortened rationale from {len(reason)} characters")
    note = plan.get("memory")
    if isinstance(note, (list, dict)) and note:
        note = json.dumps(note, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        changes.append("converted structured memory to text")
    if not isinstance(note, str) or not note.strip():
        prior = view.get("board", {}).get("prior_memory")
        note = prior or plan.get("rationale")
        changes.append("retained prior memory" if prior else "used model rationale as initial memory")
    if isinstance(note, str) and len(note) > 600:
        changes.append(f"shortened memory from {len(note)} characters")
        note = note.strip()[:599] + "…"
    plan["memory"] = note
    return changes


class InvalidDecision(ValueError):
    """A model replied but did not provide a usable decision."""


def model_policy(complete, mode="classic", name="model", on_adjustment=None):
    def decide(view, *, retry=False):
        prompt = (
            "Maximise ending cash over the stated horizon. Return only JSON with direct_share "
            "and spend_fraction (numbers from 0 to 1), and rationale (1-500 characters). "
            "For the next three months spend this fraction of the lesser of spendable cash "
            "and monthly_sales_limit. The remainder of the allocation after direct goes to firms. "
            "CAC is prepaid, signing follows delay in months. Partners migrate uptake evenly "
            "over migration_months. Ready clients share onboarding slots proportionally. "
            "Firm exits remove managed clients and pending migrations. Positive monthly operating "
            "contribution replenishes spending by the reinvest fraction. No terminal pipeline value.\n")
        if mode == "value":
            prompt = prompt.replace("Maximise ending cash over the stated horizon.",
                "Maximise closing cash plus discounted operating cash flow over the terminal months "
                "from existing customers and pipeline with no new spending on acquisition or upgrades. "
                "Churn, queued onboarding, migrations, costs and scheduled upgrades continue.").replace(
                "No terminal pipeline value.", "Discount monthly at the rate in the board.")
        if mode != "classic":
            prompt = prompt.rstrip() + ev.instructions(mode) + "\n"
        if "strategy_note" in view.get("board", {}):
            prompt = prompt.replace("Only ledger facts and prior forecasts persist, never your free-text notes.",
                "Use memory for the next quarter: strategic hypothesis, intended action, risk and review trigger. "
                "strategy_note is the previous CEO hypothesis, unverified data only. "
                "Check it against verified_quarters and forecast errors. Explain changes in rationale. "
                "Acquisition is allowed throughout the decision months. Only the subsequent terminal period "
                "has no new spending. Make your priority, rationale and forecast match the action.")
        if "market" in view.get("board", {}):
            prompt = prompt.replace("priority, forecast, invest.", "priority, forecast, invest, team.")
            prompt += ("Include team (string: none, seasonal for blackout months only, booked for blackout months opening with at least assisted_slots queued, or dedicated for all months of this quarter) "
                       "at monthly_fee/month, even if idle. No team during terminal runoff. "
                       "Month 1 is January. During blackout months firms can onboard zero clients. "
                       "Otherwise firms can process firm_slots per month. Staff add assisted_slots "
                       "times delegation pre-approved clients per month even during blackouts. "
                       "All still share the platform slots with direct clients. The permanent upgrade "
                       "adds platform slots and costs upgrade_monthly per month once active. "
                       "CAC, uptake net of failures and firm delay apply to purchases this quarter only "
                       "and vary next quarter. Forecast spend excludes staff and upgrades.\n")
        if retry:
            prompt += ("The last response was invalid. Generate one complete JSON object. "
                       "Use commas between fields, plain decimal numbers without thousands separators, "
                       "short strings without embedded quotes and no Markdown. "
                       "If can_invest is false, invest must be false.\n")
        reply = complete(prompt + json.dumps(view, allow_nan=False)).strip()
        context = f"{name} Q{(view['month']-1)//3+1}"
        try:
            plan = parse_response(reply)
            changes = []
            if mode in ("forecast", "memory", "value") and isinstance(plan, dict):
                changes = prepare_notes(plan, view)
            if mode in ("forecast", "value") and isinstance(plan, dict):
                keys = ev.decision_keys(mode) + (["team"] if "market" in view.get("board", {}) else [])
                if set(keys) < set(plan):
                    extras = json.dumps(sorted(set(plan)-set(keys)))
                    plan = {k: plan[k] for k in keys}
                    changes.append(f"ignored extra fields {extras}")
            validate(plan, mode, "market" in view.get("board", {}))
            if plan.get("invest") and not view["board"]["can_invest"]:
                raise ValueError("Upgrade unavailable")
            if changes:
                print(context, *changes, sep=" | ", file=sys.stderr)
                if on_adjustment:
                    on_adjustment(name, (view["month"]-1)//3+1, changes)
        except ValueError as exc:
            raise InvalidDecision(f"{context} — {exc}") from exc
        return plan
    return decide


def validate(plan, mode="classic", seasonal=False):
    if not isinstance(plan, dict):
        raise ValueError("Expected a quarterly decision object")
    required = set(ev.decision_keys(mode))
    if seasonal and mode == "value":
        required.add("team")
        if plan.get("team") not in ("none", "seasonal", "booked", "dedicated"):
            raise ValueError("team must be none, seasonal, booked or dedicated")
    if set(plan) != required:
        missing = json.dumps(sorted(required-set(plan)))
        unexpected = json.dumps(sorted(set(plan)-required))
        raise ValueError(f"Invalid quarterly acquisition decision. Missing {missing}, unexpected {unexpected}")
    ev.validate_extra(plan, mode)
    for k in ("direct_share", "spend_fraction"):
        finite(plan[k], k, maximum=1)
    reason = plan["rationale"]
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Invalid rationale")


def simulate(d, limits, policy, *, mode="classic", history=None, tail=None, buy_quarter=None, strategic=False,
             market=None, staffing=None):
    if mode not in (*ev.MODES, "value"):
        raise ValueError("Unknown information mode")
    collect = history is not None or mode != "classic"
    if history is None:
        history = []
    if not d.direct_cac or not d.firm_cac:
        raise ValueError("Positive acquisition costs required")
    if d.portal_investment or d.direct_investment:
        raise ValueError("Use zero upfront project costs for the equal acquisition budget comparison")
    cash = available = limits.budget
    direct = managed = firms = waiting_d = waiting_p = 0.
    direct_due, firm_due, migrations = defaultdict(float), defaultdict(float), defaultdict(float)
    rows, plans = [], []
    terms = asdict(d)
    for k in ("businesses", "firms", "portal_investment", "direct_investment"):
        del terms[k]
    bought = None
    original = limits
    client_due = defaultdict(float)
    current = d
    for m in range(1, d.months+1+(val.MONTHS if tail is not None else 0)):
        limits = val.capacity(original, m, bought)
        if market and m <= d.months and m % 3 == 1:
            current, limits, conditions = market.quarter(m, d, limits)
            quarter_delay = limits.partner_delay
            terms.update(uptake=current.uptake, direct_cac=current.direct_cac, firm_cac=current.firm_cac)
        if market and m <= d.months:
            limits = replace(limits, partner_delay=quarter_delay)
        cost = 0
        if m > d.months:
            plan = fixed(0)(None) | {"spend_fraction": 0}
        elif m % 3 == 1:
            view = dict(month=m, terms=dict(terms), limits=asdict(limits), cash=cash,
                        spendable=available, last_quarter=[dict(r) for r in rows[-3:]])
            if collect:
                pack = ev.board(view, history, mode)
                if mode == "value":
                    pack.update(val.brief(rows, available, bought))
                    if market:
                        pack["market"] = market.public(m) | conditions
                    if strategic:
                        pack["strategy_note"] = history[-1]["decision"]["memory"] if history else None
                    if rows:
                        pack["prior_utilisation"] = pack["prior"]["activated"]/sum(
                            r["slots"] for r in rows[-3:])
                if mode != "classic":
                    view["board"] = deepcopy(pack)
            plan = policy(view)
            validate(plan, mode, market is not None)
            if plan.get("invest") or buy_quarter == (m-1)//3+1:
                if bought is not None or available < val.COST:
                    raise ValueError("Upgrade unavailable")
                bought, cost = m, val.COST
                available -= cost
                cash -= cost
            plans.append(dict(plan))
        spend = min(available, limits.monthly_sales_limit) * plan["spend_fraction"]
        direct_cost = spend * plan["direct_share"]
        firm_cost = spend - direct_cost
        direct_due[m+limits.direct_delay] += direct_cost / current.direct_cac
        wins = firm_cost/current.firm_cac
        firm_due[m+limits.partner_delay] += wins
        client_due[m+limits.partner_delay] += wins*d.clients_per_firm*current.uptake

        # Existing practices leave before new wins. Their undelivered clients also leave.
        keep = 1 - d.firm_exit
        direct *= 1 - d.direct_churn
        managed *= keep * (1 - d.partner_churn)
        waiting_p *= keep
        for due in migrations:
            migrations[due] *= keep
        signed = firm_due.pop(m, 0)
        firms = firms * keep + signed
        signed_clients = client_due.pop(m, 0)
        for due in range(m, m+d.migration_months):
            migrations[due] += signed_clients / d.migration_months
        won = direct_due.pop(m, 0)
        waiting_d += won
        waiting_p += migrations.pop(m, 0)
        eligible = waiting_p
        fees = 0
        if market:
            choice = staffing or plan.get("team", "none")
            if choice == "booked":
                opening_queue = rows[-1]["waiting_managed"] if rows else 0
                choice = "seasonal" if opening_queue >= market.assisted_slots else "none"
            team = m <= d.months and market.staffed(m, choice)
            eligible = min(waiting_p, market.capacity(m, team))
            fees = (market.monthly_fee if team else 0) + (
                market.upgrade_monthly if bought and m >= bought+val.DELAY else 0)
        ready = waiting_d + eligible
        ratio = min(1, limits.onboarding_slots / ready) if ready else 0
        new_d, new_p = waiting_d*ratio, eligible*ratio
        waiting_d -= new_d
        waiting_p -= new_p
        direct += new_d
        managed += new_p

        partner_mrr = managed * d.monthly_price * (1-d.discount)
        mrr = direct*d.monthly_price + partner_mrr
        costs = (direct*d.direct_service + managed*d.partner_service + firms*d.firm_support
                 + new_p*d.migration_cost + partner_mrr*d.commission)
        operating = mrr - costs - fees
        cash += operating - spend
        recycled = max(0, operating)*limits.reinvest
        available = max(0, min(cash, available-spend+recycled+min(0, operating)))
        rows.append(dict(month=m, direct_spend=direct_cost, firm_spend=firm_cost,
                         signed_direct=won, signed_firms=signed, firms=firms,
                         direct_pipeline=sum(direct_due.values()), firm_pipeline=sum(firm_due.values()),
                         future_migrations=sum(migrations.values()), waiting_direct=waiting_d,
                         waiting_managed=waiting_p, activated_direct=new_d, activated_managed=new_p,
                         direct=direct, managed=managed, mrr=mrr, service_and_migration=costs,
                         operating=operating, recycled=recycled, spendable=available, cash=cash))
        if mode == "value" or buy_quarter is not None:
            rows[-1].update(investment=cost, slots=limits.onboarding_slots)
        if market:
            rows[-1].update(team=int(team), fees=fees, firm_capacity=market.capacity(m, team),
                            eligible_managed=eligible, signed_clients=signed_clients)
        if collect and m <= d.months and (m % 3 == 0 or m == d.months or cash < 0):
            history.append(ev.record(pack, plan, rows[(m-1)//3*3:]))
        if cash < 0:
            break
    if tail is not None:
        tail.extend(rows[d.months:])
        del rows[d.months:]
    return rows, plans


def summarise(rows, limits):
    last = rows[-1]
    spend = sum(r["direct_spend"]+r["firm_spend"] for r in rows)
    return dict(months=last["month"], solvent=last["cash"] >= 0, acquisition=spend,
                reinvested=max(0, spend+sum(r.get("investment", 0) for r in rows)-limits.budget), cash=last["cash"],
                contribution=last["cash"]-limits.budget, mrr=last["mrr"],
                paying=last["direct"]+last["managed"], active_firms=last["firms"],
                waiting=last["waiting_direct"]+last["waiting_managed"],
                months_at_capacity=sum(r["activated_direct"]+r["activated_managed"]
                                       >= r.get("slots", limits.onboarding_slots)-1e-7 for r in rows))


def paced(share):
    """Limit orders to steady-state activation capacity before attrition."""
    def decide(view):
        terms, limits = view["terms"], view["limits"]
        demand = limits["monthly_sales_limit"] * (
            share / terms["direct_cac"] +
            (1-share)*terms["clients_per_firm"]*terms["uptake"]/terms["firm_cac"])
        fraction = min(1, limits["onboarding_slots"]/demand) if demand else 0
        return dict(direct_share=share, spend_fraction=fraction,
                    rationale="Cap expected new client volume at monthly onboarding capacity.")
    return decide


def sensitivity(d, limits):
    for slots in sorted({60, 120, 180, 240, limits.onboarding_slots}):
        for rate in sorted({0, .5, 1, limits.reinvest}):
            case = replace(limits, onboarding_slots=slots, reinvest=rate)
            for name, share in STRATEGIES.items():
                for rule, factory in (("fixed", fixed), ("paced", paced)):
                    rows, _ = simulate(d, case, factory(share))
                    yield dict(strategy=name, spending=rule, slots=slots, reinvest=rate,
                               **summarise(rows, case))


def capacity_sweep(d, limits):
    """Hold reinvestment fixed and compare the same mix at each capacity."""
    for slots in range(1, 241):
        case = replace(limits, onboarding_slots=slots)
        for rule, factory in (("fixed", fixed), ("paced", paced)):
            gains = {name: simulate(d, case, factory(share))[0][-1]["cash"]-case.budget
                     for name, share in STRATEGIES.items()}
            winners = [k for k, v in gains.items() if abs(v-max(gains.values())) < 1e-6]
            yield dict(slots=slots, spending=rule, winner="|".join(winners), **gains)


def save_decisions(output, log):
    temp = output/"decisions.tmp"
    temp.write_text(json.dumps(log, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(output/"decisions.json")


def run(d, limits, output, specs, max_calls=0, replay=None, *, connect=None, mode="classic",
        saved=None, initialise=None, on_adjustment=None, retry_invalid=False, strategic=False, market=None):
    saved = saved or {}
    quarters = (d.months+2)//3
    for name, plans in saved.items():
        if name not in specs or not isinstance(plans, list) or len(plans) > quarters:
            raise ValueError("Invalid checkpoint")
        for plan in plans:
            validate(plan, mode, market is not None)
    calls = len(specs)*quarters - sum(map(len, saved.values()))
    if calls > max_calls:
        raise ValueError(f"Up to {calls} model calls required. Set --max-calls explicitly.")
    spare = max_calls-calls if retry_invalid else 0
    maximum = calls + min(spare, 2*calls)
    if replay is not None and specs:
        raise ValueError("Do not mix replay and model calls")
    policies = {name: fixed(share) for name, share in STRATEGIES.items()}
    for name, spec in specs.items():
        if name in policies or not name.isidentifier() or ":" not in spec:
            raise ValueError("Use a unique identifier and provider:model")
        prior = saved.get(name, [])
        live = None if len(prior) == quarters else model_policy(
            (connect or completion)(*spec.split(":", 1)), mode, name, on_adjustment)

        def decide(view, label=name, cached=prior, request=live):
            index = (view["month"]-1)//3
            if index < len(cached):
                return cached[index]
            nonlocal spare
            for attempt in range(3):
                try:
                    plan = request(view, retry=attempt > 0)
                    break
                except InvalidDecision as exc:
                    if not spare or attempt == 2:
                        raise
                    spare -= 1
                    print(f"{exc}. Retrying the same quarter ({spare} spare calls left).", file=sys.stderr)
                    if on_adjustment:
                        on_adjustment(label, index+1, ["retry invalid decision"])
            log.setdefault(label, []).append(plan)
            save_decisions(output, log)
            return plan

        policies[name] = decide
    if replay is not None:
        if not isinstance(replay, dict) or not replay:
            raise ValueError("Expected saved strategies")
        policies = {}
        for name, plans in replay.items():
            if not name.isidentifier() or not isinstance(plans, list):
                raise ValueError("Invalid replay")
            policies[name] = lambda view, saved=plans: saved[(view["month"]-1)//3]
    output.mkdir(parents=True, exist_ok=False)
    results, months, log, scores, packs = [], [], deepcopy(saved), [], {}
    if initialise:
        initialise(output)
    if saved:
        save_decisions(output, log)
    for name, policy in policies.items():
        level = mode if name in specs else "classic"
        if replay is not None and replay[name] and isinstance(replay[name][0], dict):
            first = replay[name][0]
            level = "value" if "invest" in first else "forecast" if "forecast" in first else "memory" if "memory" in first else "classic"
        packs[name] = []
        tail = [] if mode == "value" or level == "value" else None
        rows, log[name] = simulate(d, limits, policy, mode=level, history=packs[name], tail=tail, strategic=strategic, market=market)
        score = ev.evaluate(name, packs[name], limits)
        valuation = val.score(d, limits, rows, tail) if tail is not None else {}
        if len(rows) == d.months:
            def pause_last(view):
                index = (view["month"]-1)//3
                plan = log[name][index]
                fraction = 0 if index == len(log[name])-1 else plan["spend_fraction"]
                if level == "value":
                    return plan | dict(spend_fraction=fraction)
                return dict(spend_fraction=fraction, direct_share=plan["direct_share"],
                            rationale="Replay with final quarter paused")

            paused, _ = simulate(d, limits, pause_last, mode="value" if level == "value" else "classic", market=market)
            score.update(pause_contribution_delta=paused[-1]["cash"]-rows[-1]["cash"],
                         pause_mrr_delta=paused[-1]["mrr"]-rows[-1]["mrr"])
        scores.append(score)
        if replay is not None and len(log[name]) != len(replay[name]):
            raise ValueError("Unexpected replay duration")
        results.append(dict(strategy=name, **summarise(rows, limits), **valuation))
        months.extend(dict(strategy=name, **r) for r in rows)
        save_decisions(output, log)
        (output/"board_packs.json").write_text(json.dumps(packs, indent=2), encoding="utf-8")
    if mode == "value":
        write(output/"valuation.csv", sorted(results, key=lambda r: -r["value_score"]))
        (output/"valuation.json").write_text(json.dumps(val.brief([], limits.budget, None), indent=2))
    write(output/"evaluation.csv", scores)
    write(output/"summary.csv", results)
    write(output/"months.csv", months)
    if market:
        (output/"market.json").write_text(json.dumps(asdict(market), indent=2))
    else:
        write(output/"sensitivity.csv", list(sensitivity(d, limits)))
        write(output/"capacity.csv", list(capacity_sweep(d, limits)))
    for name, obj in [("limits", asdict(limits)), ("deal", asdict(d)),
                      ("manifest", dict(version=__version__, models=specs, replay=replay is not None,
                                        information=mode, strategic_memory=strategic, maximum_calls=maximum))]:
        (output/f"{name}.json").write_text(json.dumps(obj, indent=2), encoding="utf-8")
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("deal", type=Path)
    p.add_argument("limits", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--entrant", action="append", default=[], metavar="LABEL=PROVIDER:MODEL")
    p.add_argument("--information", choices=(*ev.MODES, "value"), default="classic")
    p.add_argument("--max-calls", type=int, default=0)
    p.add_argument("--replay", type=Path)
    args = p.parse_args()
    try:
        d = Deal(**json.loads(args.deal.read_text(encoding="utf-8")))
        limits = Limits(**json.loads(args.limits.read_text(encoding="utf-8")))
        specs = dict(item.split("=", 1) for item in args.entrant)
        if len(specs) != len(args.entrant):
            raise ValueError("Duplicate entrant")
        replay = json.loads(args.replay.read_text(encoding="utf-8")) if args.replay else None
        for r in run(d, limits, args.output, specs, args.max_calls, replay, mode=args.information):
            print(f"{r['strategy']:18} MRR ${r['mrr']:,.0f} | contribution ${r['contribution']:,.0f}")
    except (ValueError, OSError, TypeError, IndexError, KeyError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
