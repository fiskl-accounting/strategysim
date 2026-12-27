"""Shared-market engineering portfolios, with sequential releases and a finite continuation."""
from dataclasses import replace
from random import Random

from .engine import Decision, Engine, Scenario, finite

# Each project consumes equivalent developer, senior review and design months.
# The review pool is reserved before assigning implementation capacity.
PROJECTS = {
    "practice_portal": (10, 1.5, 2.5, {"collaboration": .10}),
    "bulk_migration": (12, 2, 2, {"collaboration": .06, "bank_feeds": .04}),
    "auto_coding": (12, 2.5, 1.5, {"automation": .09}),
    "reconciliation": (11, 2, 2, {"automation": .05, "bank_feeds": .05}),
    "foreign_currency": (9, 1.5, 2, {"multicurrency": .07}),
    "cross_border_tax": (13, 2.5, 1, {"tax": .08, "reporting": .025}),
    "trial_activation": (9, 1, 3, {"conversion": .055}),
    "import_wizard": (11, 2, 3, {"conversion": .035, "bank_feeds": .035}),
}
PLANS = dict(balanced=["practice_portal", "auto_coding"],
             accountants=["practice_portal", "bulk_migration"],
             automation=["auto_coding", "reconciliation"],
             international=["foreign_currency", "cross_border_tax"],
             acquisition=["trial_activation", "import_wizard"])
DEFAULT = dict(seniors=3, juniors=2, designers=1, junior_weight=.55, maintenance=.30,
               review_share=.22, interruption=.20, release_lag=1, monthly_discount=.01,
               tail_months=24, referrals=.02, impact={name: 1 for name in PROJECTS},
               plans=PLANS)
RIVALS = {"quickbooks": "automation", "xero": "accountants", "sage": "international"}


def validate(c):
    if not isinstance(c, dict) or set(c) != set(DEFAULT):
        raise ValueError("Use the complete engineering template")
    for k in ("seniors", "juniors", "designers", "release_lag", "tail_months"):
        if type(c[k]) is not int or not (0 if k in ("juniors", "tail_months") else 1) <= c[k] <= 60:
            raise ValueError(f"Invalid {k}")
    for k in ("maintenance", "interruption", "review_share", "junior_weight", "monthly_discount"):
        finite(c[k], k, 0, .99 if k != "junior_weight" else 1)
    if not c["review_share"]:
        raise ValueError("Reserve senior review capacity")
    finite(c["referrals"], "referrals", 0, 1)
    if not isinstance(c["impact"], dict) or set(c["impact"]) != set(PROJECTS):
        raise ValueError("Supply impact for every project")
    for key, multiplier in c["impact"].items():
        finite(multiplier, key, 0, 3)
    if not isinstance(c["plans"], dict) or set(c["plans"]) != set(PLANS):
        raise ValueError("Use all five plan names")
    for plan in c["plans"].values():
        if (not isinstance(plan, list) or not plan or any(x not in tuple(PROJECTS) for x in plan)
                or len(set(plan)) != len(plan)):
            raise ValueError("Use a nonempty ordered list of distinct project IDs")


class Team:
    def __init__(self, config, plan, seed, seat):
        self.c = config
        self.queue = list(plan)
        self.rng = Random(f"capacity/{seed}/{seat}")
        self.remaining = None
        self.pending = []
        self.roadmap = ["reporting", "bank_feeds", "tax", "invoicing", "automation", "collaboration", "multicurrency", "reporting"]
        self.shared = False
        self.conversion = 0
        self.launches = []

    def month(self, m, state, effects, funded=True):
        for due, project in self.pending:
            if due == m:
                increments = PROJECTS[project][3] if project in PROJECTS else {project: .025}
                for key, delta in increments.items():
                    gain = delta*effects.get(project, 1)
                    if key == "conversion":
                        self.conversion += gain
                    else:
                        state.capabilities[key] = min(1, state.capabilities[key]+gain)
                self.launches.append((m, project))
        c = self.c
        availability = (1-c["maintenance"])*(1-self.rng.uniform(0, c["interruption"]))
        if m > 12 and self.remaining is None and not self.shared:
            self.queue = self.roadmap.copy()
            self.shared = True
        if not self.queue or not funded:
            return
        if self.remaining is None:
            self.remaining = [12, 2, 2] if self.shared else list(PROJECTS[self.queue[0]][:3])
        review = c["seniors"]*c["review_share"]
        capacity = (c["seniors"]-review+c["juniors"]*c["junior_weight"], review, c["designers"])
        self.remaining = [max(0, need-supply*availability)
                          for need, supply in zip(self.remaining, capacity)]
        if not any(self.remaining):
            self.pending.append((m+c["release_lag"], self.queue.pop(0)))
            self.remaining = None


def match(raw, config, plan, seed):
    validate(config)
    scenario = Scenario.from_dict(raw)
    # Common shocks and segment mix within each seed, independent of the chosen plan.
    rng = Random(seed)
    segments = []
    for seg in scenario.segments:
        changes = dict(outside=seg.outside*rng.uniform(.65, 1.35),
                       quality_sensitivity=seg.quality_sensitivity*rng.uniform(.75, 1.25))
        if seg.id != "accounting_firms":
            changes.update(referral_source="accounting_firms", referral_capability="collaboration",
                           referrals_per_account=config["referrals"]*rng.uniform(.5, 1.5)/4)
        segments.append(replace(seg, **changes))
    effects = {k: config["impact"][k]*rng.uniform(.55, 1.45) for k in PROJECTS}
    engine = Engine(replace(scenario, segments=tuple(segments), rd_efficiency=0), seed)
    teams, result = {}, {}
    scenario_company = dict(engine.companies)
    for seat in engine.companies:
        projects = config["plans"][plan] if seat == "fiskl" else PLANS[RIVALS[seat]]
        teams[seat] = Team(config if seat == "fiskl" else DEFAULT, projects, seed, seat)
        result[seat] = dict(seed=seed, plan=plan, company=seat, cash_pv=0., terminal=0.,
                            profit=0., year1=0., mrr12=0., mrr60=0., survived=True)
    rate = config["monthly_discount"]
    yearly = []
    for m in range(1, 61+config["tail_months"]):
        # Reallocate marketing quarterly towards segments with a relative product advantage.
        if m % 3 == 1 and m <= 60:
            targets = {}
            for i in engine.companies:
                weights = {}
                for s in engine.segments:
                    rival = max((engine.product_fit(j, s) for j in engine.companies
                                 if j != i and engine.state[j].active), default=0)
                    weights[s] = max(.2, 1+3*(engine.product_fit(i, s)-rival))
                targets[i] = {s: w/sum(weights.values()) for s, w in weights.items()}
        commands = {}
        for i, budget in engine.baseline_decisions().items():
            company = engine.companies[i]
            team = teams[i]
            team.month(m, engine.state[i], effects, m <= 60 and budget.rd >= company.rd)
            # Conversion improves effective reach at fixed spend, without changing price.
            engine.companies[i] = replace(company, awareness={
                k: v*(1+team.conversion) for k, v in scenario_company[i].awareness.items()})
            commands[i] = Decision(company.price, budget.marketing, budget.rd, targeting=targets[i])
        monthly, _, _ = engine.step(commands)
        for row in monthly:
            i = row["company"]
            r = result[i]
            profit = row["profit"]
            if m <= 60:
                r["profit"] += profit
                r["cash_pv"] += profit/(1+rate)**m
                r["survived"] = row["active"]
                if m <= 12:
                    r["year1"] += profit
                if m in (12, 60):
                    r[f"mrr{m}"] = row["mrr"]
                if m % 12 == 0:
                    yearly.append(dict(seed=seed, plan=plan, company=i, year=m//12,
                                       profit_to_date=r["profit"], mrr=row["mrr"], cash=row["cash"]))
            else:
                r["terminal"] += profit/(1+rate)**(m-60)
    for i, r in result.items():
        r["terminal_pv"] = r["terminal"]/(1+rate)**60
        r["value"] = r["cash_pv"]+r["terminal_pv"]
        r["launches"] = ", ".join(f"M{m} {k}" for m, k in teams[i].launches)
        r["released12"] = sum(m <= 12 for m, _ in teams[i].launches)
    return result, yearly


class Delivery:
    """Continuous CEO roadmaps. Partial work persists by capability between quarters."""
    def __init__(self, seed, seat):
        self.rng = Random(f"capacity/{seed}/{seat}")
        self.progress = {}

    def fund(self, engine, seat, decision):
        state = engine.state[seat]
        c = DEFAULT
        review = c["review_share"]*c["seniors"]
        capacity = min((c["seniors"]-review+c["juniors"]*c["junior_weight"])/10,
                       review/2, c["designers"]/2)
        fraction = min(1, state.feature_rd/9000)
        capacity *= fraction*(1-c["maintenance"])*(1-self.rng.uniform(0, c["interruption"]))
        delay = engine.scenario.rd_delay
        for key, share in (decision.rd_allocation or {}).items():
            self.progress[key] = self.progress.get(key, 0)+capacity*share
            if self.progress[key] >= 1:
                state.releases[engine.month+delay][key] += .065
                self.progress[key] -= 1


def continuation(engine, months):
    """Value the installed position under the same continuation rule for each seat."""
    from copy import deepcopy
    tail = deepcopy(engine)
    rate = DEFAULT["monthly_discount"]
    totals = {seat: dict(cash_pv=0., terminal=0.) for seat in engine.companies}
    for row in months:
        totals[row["company"]]["cash_pv"] += row["profit"]/(1+rate)**row["month"]
    for step in range(1, DEFAULT["tail_months"]+1):
        # Keep last prices, regular marketing and payroll. Only queued releases ship.
        rows, _, _ = tail.step(tail.baseline_decisions())
        for row in rows:
            totals[row["company"]]["terminal"] += row["profit"]/(1+rate)**step
    for row in totals.values():
        row["terminal_pv"] = row["terminal"]/(1+rate)**engine.month
        row["value"] = row["cash_pv"]+row["terminal_pv"]
    return totals
