"""Shared-market engineering portfolios, with sequential releases and a finite continuation."""
from dataclasses import replace
from random import Random

from . import ledger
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
               plans=PLANS, vendor_impact={}, minimum_gain=0)
RIVALS = {"quickbooks": "automation", "xero": "accountants", "sage": "international"}


def validate(c, *, catalog=PROJECTS, vendors=None):
    optional = {"vendor_impact", "minimum_gain"}
    if not isinstance(c, dict) or set(c) | optional != set(DEFAULT):
        raise ValueError("Use the complete engineering template")
    finite(c.get("minimum_gain", 0), "minimum_gain")
    overrides = c.get("vendor_impact", {})
    if not isinstance(overrides, dict) or set(overrides) - (vendors or (set(RIVALS) | {"fiskl"})):
        raise ValueError("Unknown vendor")
    for changes in overrides.values():
        if not isinstance(changes, dict) or set(changes) - set(catalog):
            raise ValueError("Unknown project")
        for project, factor in changes.items():
            finite(factor, project, 0, 3)
    for k in ("seniors", "juniors", "designers", "release_lag", "tail_months"):
        if type(c[k]) is not int or not (0 if k in ("juniors", "tail_months") else 1) <= c[k] <= 60:
            raise ValueError(f"Invalid {k}")
    for k in ("maintenance", "interruption", "review_share", "junior_weight", "monthly_discount"):
        finite(c[k], k, 0, .99 if k != "junior_weight" else 1)
    if not c["review_share"]:
        raise ValueError("Reserve senior review capacity")
    finite(c["referrals"], "referrals", 0, 1)
    if not isinstance(c["impact"], dict) or set(c["impact"]) != set(catalog):
        raise ValueError("Supply impact for every project")
    for key, multiplier in c["impact"].items():
        finite(multiplier, key, 0, 3)
    if not isinstance(c["plans"], dict) or (vendors is None and set(c["plans"]) != set(PLANS)):
        raise ValueError("Use all five plan names")
    for plan in c["plans"].values():
        if (not isinstance(plan, list) or (not plan and vendors is None) or any(x not in tuple(catalog) for x in plan)
                or len(set(plan)) != len(plan)):
            raise ValueError("Use an ordered list of distinct project IDs")


class Team:
    def __init__(self, config, plan, seed, seat, catalog=PROJECTS):
        self.catalog = catalog
        self.c = config
        self.queue = list(plan)
        self.original = list(plan)
        self.started = {}
        self.completed = {}
        self.rng = Random(f"capacity/{seed}/{seat}")
        self.remaining = None
        self.pending = []
        self.roadmap = ["reporting", "bank_feeds", "tax", "invoicing", "automation", "collaboration", "multicurrency", "reporting"]
        self.shared = False
        self.conversion = 0
        self.launches = []
        self.idle = 0
        self.dropped = []

    def month(self, m, state, effects, funded=True):
        for due, project in self.pending:
            if due == m:
                increments = self.catalog[project][3] if project in self.catalog else {project: .025}
                for key, delta in increments.items():
                    gain = delta*effects.get(project, 1)
                    if key == "conversion":
                        self.conversion += gain
                    else:
                        state.capabilities[key] = min(1, state.capabilities[key]+gain)
                self.launches.append((m, project))
        c = self.c
        availability = (1-c["maintenance"])*(1-self.rng.uniform(0, c["interruption"]))
        if m > 60:
            return  # Only scheduled launches can land during continuation.
        if m > 12 and not self.shared:
            keep = int(self.remaining is not None)
            self.dropped.extend(self.queue[keep:])
            self.queue = self.queue[:keep]
        if m > 12 and self.remaining is None and not self.shared:
            self.queue = self.roadmap.copy()
            self.shared = True
        if not self.queue and funded:
            self.idle += 1
        if not self.queue or not funded:
            return
        if self.remaining is None:
            if not self.shared:
                self.started[self.queue[0]] = m
            self.remaining = [12, 2, 2] if self.shared else list(self.catalog[self.queue[0]][:3])
        review = c["seniors"]*c["review_share"]
        capacity = (c["seniors"]-review+c["juniors"]*c["junior_weight"], review, c["designers"])
        residual = (need-supply*availability*funded for need, supply in zip(self.remaining, capacity))
        self.remaining = [x if x > 1e-10 else 0 for x in residual]
        if not any(self.remaining):
            if not self.shared:
                self.completed[self.queue[0]] = m
            self.pending.append((m+c["release_lag"], self.queue.pop(0)))
            self.remaining = None


    def milestones(self, horizon):
        live = {k: m for m, k in self.launches if k in self.original}
        record = {}
        for label, month in (("12", 12), ("60", 60), ("end", horizon)):
            for status, dates in (("started", self.started), ("completed", self.completed), ("live", live)):
                record[status+label] = ", ".join(k for k in self.original if dates.get(k, horizon+1) <= month)
            record["unreleased"+label] = ", ".join(k for k in self.original if live.get(k, horizon+1) > month)
        return record


def funding(engine, seat, spend):
    """Fraction of normal feature capacity left after upkeep and accumulated debt."""
    company = engine.companies[seat]
    econ = engine.scenario.economics
    upkeep = econ.maintenance_fraction * company.rd_scale if econ else 0
    due = upkeep + engine.state[seat].technical_debt
    normal = company.rd - upkeep
    return min(1., max(0., spend-due)/normal) if normal > 0 else 0.


def market(raw, config, catalog, seed, legacy):
    scenario = Scenario.from_dict(raw)
    # Common shocks and segment mix within each seed, independent of the chosen plan.
    rng = Random(seed if legacy else f"params/{seed}")
    segments = []
    practices = any(s.id == "accounting_firms" for s in scenario.segments)
    weights = {}
    for seg in scenario.segments:
        changes = dict(outside=seg.outside*rng.uniform(.65, 1.35),
                       quality_sensitivity=seg.quality_sensitivity*rng.uniform(.75, 1.25))
        if practices and seg.id != "accounting_firms":
            weights[seg.id] = rng.uniform(.5, 1.5)
        segments.append(replace(seg, **changes))
    if weights:
        # Historical comparison alone preserves the former four-way denominator.
        divisor = 4 if legacy else sum(weights.values())
        segments = [
            replace(seg, referral_source="accounting_firms", referral_capability="collaboration",
                    referrals_per_account=config["referrals"]*weights[seg.id]/divisor)
            if seg.id in weights else seg for seg in segments
        ]
    effects = {k: config["impact"][k]*rng.uniform(.55, 1.45) for k in catalog}
    engine = Engine(replace(scenario, segments=tuple(segments), rd_efficiency=0), seed)
    return scenario, effects, engine


def match(raw, config, plan, seed, *, experiment=None):
    if experiment is None:
        validate(config)
    options = experiment or {}
    focal = options.get("focal", "fiskl")
    catalog = options.get("catalog", PROJECTS)
    rivals = options.get("rivals", {k: PLANS[v] for k, v in RIVALS.items()})
    copies = {}
    imitation = options.get("imitation", 0)
    scenario, effects, engine = market(raw, config, catalog, seed, options.get("legacy_stream"))
    teams, result, execution = {}, {}, {}
    scenario_company = dict(engine.companies)
    for seat in engine.companies:
        factors = config.get("vendor_impact", {}).get(seat, {})
        execution[seat] = {k: v*factors.get(k, 1) for k, v in effects.items()}
        projects = config["plans"][plan] if seat == focal else rivals[seat]
        staffing = config if seat == focal else options.get("rival_team", DEFAULT)
        teams[seat] = Team(staffing, projects, seed, seat, catalog)
        teams[seat].roadmap = [k for k in teams[seat].roadmap if k in scenario.capability_names]
        result[seat] = dict(seed=seed, plan=plan, company=seat, cash_pv=0., terminal=0.,
                            profit=0., year1=0., mrr12=0., mrr60=0., survived=True, failure_month=None,
                            marketing=0., additions=0., exits=0., exposure=0., max_debt=0.,
                            constrained_months=0)
    rate = config["monthly_discount"]
    yearly = []
    book = {i: ledger.annual() for i in result}
    opening = {i: sum(c.customers.values()) for i, c in engine.companies.items()}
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
        for key, delta in copies.pop(m, []):
            for seat, state in engine.state.items():
                if seat != focal:
                    state.capabilities[key] = min(1, state.capabilities[key]+delta)
        commands = {}
        for i, budget in engine.baseline_decisions().items():
            company = engine.companies[i]
            team = teams[i]
            fraction = funding(engine, i, budget.rd)
            if m <= 60 and fraction < 1:
                result[i]["constrained_months"] += 1
            capabilities = engine.state[i].capabilities
            before = capabilities.copy() if imitation and i == focal else {}
            team.month(m, engine.state[i], execution[i], fraction)
            for key, previous in before.items():
                if capabilities[key] > previous:
                    due = m + options["imitation_lag"]
                    copies.setdefault(due, []).append((key, (capabilities[key]-previous)*imitation))
            # Conversion improves effective reach at fixed spend, without changing price.
            engine.companies[i] = replace(company, awareness={
                k: min(1., v*(1+team.conversion)) for k, v in scenario_company[i].awareness.items()})
            price = company.price
            if i != focal and m >= options.get("discount_month", 13):
                price *= 1-options.get("price_cut", 0)
            commands[i] = Decision(price, budget.marketing, budget.rd, targeting=targets[i])
        monthly, _, flows = engine.step(commands)
        if m <= 60:
            ledger.accumulate(book, monthly, flows)
        for row in monthly:
            i = row["company"]
            r = result[i]
            profit = row["profit"]
            if m <= 60:
                r["profit"] += profit
                r["cash_pv"] += profit/(1+rate)**m
                r["survived"] = row["active"]
                if not row["active"]:
                    r["failure_month"] = m
                r["marketing"] += row["marketing"]
                r["additions"] += row["acquired"]
                r["exits"] += row["lost"]
                r["exposure"] += row["opening_customers"]
                r["max_debt"] = max(r["max_debt"], row.get("technical_debt", 0))
                if m <= 12:
                    r["year1"] += profit
                if m in (12, 60):
                    r[f"mrr{m}"] = row["mrr"]
            else:
                r["terminal"] += profit/(1+rate)**(m-60)
        if m <= 60 and m % 12 == 0:
            for i, r in result.items():
                state = engine.state[i]
                closing = sum(h[i] for h in engine.holdings.values())
                yearly.append(dict(seed=seed, plan=plan, company=i, year=m//12,
                                   profit_to_date=r["profit"], mrr=engine.mrr(i) if state.active else 0,
                                   cash=state.cash, active=state.active,
                                   opening=opening[i], closing=closing, **book[i]))
                opening[i] = closing
                book[i] = ledger.annual()
    for i, r in result.items():
        team = teams[i]
        r["idle_months"] = team.idle
        r["dropped"] = ", ".join(team.dropped)
        r.update(team.milestones(60+config["tail_months"]))
        r["unreleased"] = r["unreleasedend"]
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
