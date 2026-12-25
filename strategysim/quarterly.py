"""Quarterly CEO decisions over the monthly market engine."""
from copy import deepcopy
from dataclasses import asdict, replace
import json
from statistics import median
import subprocess

from .engine import Decision, finite
from .product import allocation


def briefing(engine, company, budget):
    view = engine.observe(company)
    c = engine.companies[company]
    view.update(company=company, quarter=engine.month // 3 + 1,
                baseline=asdict(budget), monthly_limit=budget.marketing + budget.rd,
                price_range=[.8 * c.price, 1.2 * c.price], opening_price=c.price,
                rd_delay=engine.scenario.rd_delay, rd_scale=c.rd_scale,
                rd_efficiency=engine.scenario.rd_efficiency, unit_cost=c.unit_cost,
                max_priorities=min(2, len(c.capabilities)))
    return view


def validate(view, plan):
    fields = {"price", "marketing", "rd", "roadmap", "rationale"}
    if not isinstance(plan, dict) or set(plan) - {"targeting"} != fields:
        raise ValueError("CEO response must contain exactly " + ", ".join(sorted(fields)))
    price = finite(plan["price"], "price", *view["price_range"])
    marketing = finite(plan["marketing"], "marketing")
    rd = finite(plan["rd"], "rd")
    if marketing + rd > view["monthly_limit"] + 1e-6:
        raise ValueError("Monthly spending limit exceeded")
    rationale = plan["rationale"]
    if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 500:
        raise ValueError("Provide a rationale of 1 to 500 characters")
    roadmap = plan["roadmap"]
    if not isinstance(roadmap, dict) or len(roadmap) > view["max_priorities"]:
        raise ValueError("Invalid roadmap or too many priorities")
    if rd and view["max_priorities"]:
        allocation(tuple(view["own"]["capabilities"]), roadmap)
        if any(x <= 0 for x in roadmap.values()):
            raise ValueError("Roadmap shares must be positive")
    elif roadmap:
        raise ValueError("No roadmap allowed without R&D and named capabilities")
    targeting = plan.get("targeting")
    if targeting is not None:
        targeting = allocation(tuple(view["preferences"]), targeting)
    return Decision(price, marketing, rd, dict(roadmap) or None, targeting)


def scripted(view, adaptive=True):
    """Rank gaps using public rival scores, customer mix and mandatory floors."""
    own = view["own"]
    rivals = [v for v in view["competitors"].values() if v["active"]]
    scores = own["capabilities"]
    budget = view["baseline"]
    price = view["opening_price"]
    spend = 1.0
    reasons = []
    if adaptive and rivals:
        rival_price = median(r["price"] for r in rivals)
        price = max(view["price_range"][0], min(price, rival_price))
        reasons.append(f"Rival median USD {rival_price:.2f}")
    if adaptive and own["cash"] < 3 * view["own_fixed_cost"]:
        spend = .5
        reasons.append("Protect cash by halving spend")
    ranking = {}
    for key, score in scores.items():
        pending = sum(release[key] for release in own["releases"].values())
        projected = min(1, score + pending)
        gap = max((r["capabilities"][key] for r in rivals), default=0) - projected
        value = 0
        for sid, prefs in view["preferences"].items():
            weight = 1 + view["own_customers"][sid] if adaptive else 1
            floor = view["market_rules"][sid]["minimum_capabilities"].get(key, 0)
            value += weight * (prefs[key] * (1 + max(0, gap)) + int(projected < floor)
                               if adaptive else prefs[key])
        if not adaptive or projected < 1:
            ranking[key] = value
    priorities = sorted(ranking, key=lambda k: (-ranking[k], k))[:view["max_priorities"]]
    rd = budget["rd"] * spend if priorities or not scores else 0
    roadmap = {k: 1 / len(priorities) for k in priorities} if rd else {}
    reasons.append("Prioritise eligibility and competitive gaps" if adaptive else "Follow aggregate preferences")
    return dict(price=price, marketing=budget["marketing"] * spend, rd=rd,
                roadmap=roadmap, rationale=". ".join(reasons))


def model_adapter(complete):
    """Adapt a text-in/text-out completion function without a provider SDK."""
    def decide(view):
        prompt = (
            "You are the CEO of the company in this JSON briefing. Grow recurring revenue "
            "while staying solvent. Return only a JSON object with price, marketing, rd "
            "(monthly USD numbers), roadmap (positive capability shares summing to 1, "
            "empty if no rd or no capabilities), rationale (1-500 characters). Respect "
            "price_range, max_priorities and monthly_limit for marketing plus rd. "
            "Optionally include targeting, a map of segment IDs to marketing shares summing to one. "
            "Your plan lasts three months. Releases are keyed by due month.\n"
            + json.dumps(view, allow_nan=False))
        if view.get("scoring") == "magnitude":
            prompt = ("Insolvency scores zero. Survival earns 25 plus 35 for normalised profit, "
                      "20 for fractional MRR growth and 20 for final subscriber share. "
                      "Divide profit by starting MRR times months. Transform profit ratio and "
                      "growth using 0.5 + 0.5*x/(1+abs(x)). " + prompt)
        elif view.get("scoring") == "classic":
            prompt = ("Survival earns 25 plus up to 25 each for profit, relative MRR growth "
                      "and subscriber share by fraction of rivals beaten, ties half. " + prompt)
        if view.get("economics"):
            prompt = ("Monthly R&D first pays maintenance_fraction times rd_scale and outstanding "
                      "technical debt. Unpaid work degrades quality and adds support costs. "
                      "Satisfaction affects renewals and marketing saturates. " + prompt)
        return json.loads(complete(prompt))
    return decide


def command_model(executable):
    def complete(prompt):
        result = subprocess.run([executable], input=prompt, capture_output=True,
                                text=True, timeout=120, check=True)
        return result.stdout
    return model_adapter(complete)


class Quarterly:
    def __init__(self, engine, ceos, replay=None):
        if engine.month or set(ceos) - set(engine.companies):
            raise ValueError("Start at month zero with known companies")
        self.engine = engine
        self.ceos = dict(ceos)
        self.replay = replay
        self.log = []
        self.plans = {}
        self.history = {}

    def decide(self):
        e = self.engine
        budgets = e.baseline_decisions()
        if e.month % 3 == 0 and len(self.log) == e.month // 3:
            views = {i: briefing(e, i, b) for i, b in budgets.items()}
            quarter = e.month // 3 + 1
            if self.replay is not None:
                if len(self.replay) < quarter or not isinstance(self.replay[quarter-1], dict):
                    raise ValueError(f"Missing plans for quarter {quarter}")
                saved = self.replay[quarter-1]
                if set(saved) != set(views):
                    raise ValueError("Replay must match active companies")
            plans, record = {}, {}
            for i, view in views.items():
                view["previous_quarter"] = deepcopy(self.history.get(i))
                plan = (saved[i] if self.replay is not None else
                        self.ceos.get(i, scripted)(deepcopy(view)))
                try:
                    plans[i] = validate(view, plan)
                except ValueError as exc:
                    raise ValueError(f"Quarter {quarter}, {i}: {exc}") from exc
                record[i] = deepcopy(plan)
            self.plans = plans
            self.log.append(record)
            self.history = {i: dict(plan=plan, opening_cash=views[i]["own"]["cash"],
                                    opening_customers=views[i]["own_customers"])
                            for i, plan in record.items()}
        decisions = {}
        for i in budgets:
            plan = self.plans[i]
            available = max(0, e.state[i].cash - e.companies[i].fixed_cost)
            total = plan.rd + plan.marketing
            factor = min(1, available / total) if total else 1
            decisions[i] = replace(plan, marketing=plan.marketing * factor, rd=plan.rd * factor)
        return decisions
