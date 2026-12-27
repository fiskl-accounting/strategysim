"""Fixed opportunity pools with expected client counts and whole practice departures."""
from dataclasses import dataclass
from random import Random

from .distribution import Deal
from .business import active_ranges, describe
from .engine import finite

PLANS = ("direct", "accountant", "hybrid", "assisted", "tooling", "hybrid_tools", "adaptive")


@dataclass(frozen=True)
class ChannelDeal(Deal):
    optional_counts = ("businesses", "firms", "clients_per_firm")
    # Zero preserves the shared list price of old studies.
    partner_list_price: float = 0

    def __post_init__(self):
        super().__post_init__()
        if self.firms and not self.clients_per_firm:
            raise ValueError("Active partners require customers per partner")
        if not self.businesses and not self.firms:
            raise ValueError("Enable at least one channel")


@dataclass(frozen=True)
class Funnel:
    direct_activation: float
    partner_activation: float
    direct_payment: float
    partner_payment: float
    trial_months: int
    early_loss: float
    involuntary_share: float
    friction: float
    blackout: list
    slots: int
    assisted_slots: int
    team_fee: float
    tool_cost: float
    activation_lift: float
    friction_reduction: float
    months_saved: int

    def __post_init__(self):
        for k, v in vars(self).items():
            if k == "blackout":
                if type(v) is not list or any(type(m) is not int or not 1 <= m <= 12 for m in v):
                    raise ValueError("Expected calendar months in blackout")
            elif k in ("slots", "assisted_slots", "months_saved", "trial_months"):
                if type(v) is not int or v < 0:
                    raise ValueError(f"Invalid {k}")
            else:
                finite(v, k, maximum=float("inf") if k.endswith(("fee", "cost")) else 1)


def validate(design, *, fixed_reach=True):
    if set(design)-{"business"} != {"deal", "funnel", "budget", "markets", "seed", "ranges"}:
        raise ValueError("Unexpected or missing design fields")
    if fixed_reach and ("business" in design or "partner_list_price" in design["deal"]):
        raise ValueError("Use examples.investment for business profiles")
    factory = Deal if fixed_reach else ChannelDeal
    d, f = factory(**design["deal"]), Funnel(**design["funnel"])
    if not fixed_reach:
        describe(design)
    if fixed_reach and d.businesses != d.firms*d.clients_per_firm:
        raise ValueError("Match potential reach across routes")
    if d.direct_investment or d.portal_investment:
        raise ValueError("Use tool_cost for project spend")
    if type(design["markets"]) is not int or design["markets"] < 1 or type(design["seed"]) is not int:
        raise ValueError("Expected positive market count and integer seed")
    finite(design["budget"], "budget", .01)
    for key, bounds in design["ranges"].items():
        if key not in ("uptake", "discount", "firm_exit", "commission", "slots",
                       "direct_activation", "partner_activation", "direct_payment",
                       "partner_payment", "friction", "early_loss", "direct_churn", "partner_churn"):
            raise ValueError(f"Unsupported range {key}")
        lo, hi = bounds
        for v in (lo, hi):
            if key == "slots":
                if type(v) is not int or v < 0:
                    raise ValueError("Invalid slots range")
            else:
                finite(v, key, maximum=1)
        if lo > hi:
            raise ValueError(f"Reversed range {key}")
    if f.trial_months >= d.months:
        raise ValueError("Allow at least one billing month")
    if not fixed_reach:
        return d, f
    half = d.firms//2
    hybrid = half*d.firm_cac+(d.firms-half)*d.clients_per_firm*d.direct_cac
    if d.firms < 3 or d.months < 7:
        raise ValueError("The adaptive pilot needs at least three firms and seven months")
    if design["budget"] < max(d.businesses*d.direct_cac, max(d.firms*d.firm_cac, hybrid)+f.tool_cost):
        raise ValueError("Acquisition and project ceiling cannot fund the fixed cohorts")
    return d, f


def market(design, index):
    seed = design["seed"]+index
    rng = Random(seed)
    deal, funnel = design["deal"].copy(), design["funnel"].copy()
    draws = {}
    for k, bounds in sorted(active_ranges(design).items()):
        draws[k] = (rng.randint if k == "slots" else rng.uniform)(*bounds)
        (deal if k in deal else funnel)[k] = draws[k]
    d = ChannelDeal(**deal)
    # Same practice IDs see the same sequence of shocks by tenure across policies.
    shocks = Random(f"practice/{seed}")
    lives = [next((age for age in range(1, d.months) if shocks.random() < d.firm_exit),
                  d.months) for _ in range(d.firms)]
    return d, Funnel(**funnel), lives, draws


class Cohort:
    def __init__(self, start, count, ids, d, f, tools):
        self.start, self.count, self.ids = start, count, ids
        self.partner = bool(ids)
        self.ramp = max(1, d.migration_months-(f.months_saved if tools else 0))
        self.queue = self.paying = self.new = 0.
        self.pending = [0.] * f.trial_months
        self.firms = len(ids)
        self.total = 0.

    def advance(self, month, d, lives):
        age = month-self.start
        exits = 0
        if self.partner and age:
            exits = (sum(lives[i] == age for i in self.ids) if lives is not None
                     else self.firms*d.firm_exit)
        lost = exits/self.firms if self.firms else 0
        self.firms -= exits
        self.lost = self.paying*lost
        self.pending_lost = (self.queue+sum(self.pending))*lost
        self.paying *= 1-lost
        self.new *= 1-lost
        self.pending = [x*(1-lost) for x in self.pending]
        self.queue *= 1-lost
        self.unscheduled_lost = exits*d.clients_per_firm*d.uptake*max(0, 1-age/self.ramp)
        if self.partner and age < self.ramp:
            self.queue += self.firms*d.clients_per_firm*d.uptake/self.ramp
        elif not self.partner and not age:
            self.queue = self.count
        self.exits = exits

    def bill(self, month, d, f, fraction, tools, fee, rate=None):
        p = self.partner
        first = month == self.start
        cac = (len(self.ids)*d.firm_cac if p else self.count*d.direct_cac) if first else 0
        trials = self.queue*(fraction if p else 1)
        self.queue -= trials
        friction = max(0, f.friction-(f.friction_reduction if tools else 0)) if p else 0
        activation = f.partner_activation if p else f.direct_activation
        activated = trials*(1-friction)*min(1, activation+(f.activation_lift if tools else 0))
        self.pending.append(activated)
        matured = self.pending.pop(0)
        added = matured*(f.partner_payment if p else f.direct_payment)
        early = self.new*f.early_loss
        churn = (self.paying-early)*(d.partner_churn if p else d.direct_churn)
        self.paying += added-early-churn
        self.new = added
        price = getattr(d, "partner_list_price", 0) if p else 0
        price = rate["list_price"] if rate else (price or d.monthly_price)
        listed = self.paying*price
        revenue = listed*(1-d.discount if p else 1)
        delivery = self.paying*rate["unit_expense"] if rate else 0
        service = self.paying*(d.partner_service if p else d.direct_service)
        migration = trials*d.migration_cost if p else 0
        commission = revenue*d.commission if p else 0
        support = self.firms*d.firm_support
        project = f.tool_cost if tools and first and p else 0
        net = revenue-delivery-service-migration-commission-support-fee-cac-project
        self.total += net
        return dict(month=month, start=self.start, channel="partner" if p else "direct",
                    reach=self.count if first else 0, firms=self.firms, exits=self.exits,
                    lost_with_firm=self.lost, pending_lost=self.pending_lost, queue=self.queue,
                    unscheduled_lost=self.unscheduled_lost,
                    trials=trials, activated=activated, pending=sum(self.pending), matured=matured,
                    added=added, early_loss=early, involuntary=churn*f.involuntary_share,
                    preventable=churn*(1-f.involuntary_share), paying=self.paying,
                    list_revenue=listed, discount_value=listed-revenue, delivery=delivery,
                    consumed=self.paying*rate["units"] if rate else 0,
                    revenue=revenue, service=service, migration=migration, commission=commission,
                    support=support, team=fee, acquisition=cac, project=project, net=net)


def simulate(d, f, plan, lives=None):
    if plan not in PLANS or (lives is not None and len(lives) != d.firms):
        raise ValueError("Unknown plan or wrong number of practice lifetimes")
    cohorts, rows = [], []
    tools = plan in ("tooling", "hybrid_tools")
    pilot = max(1, d.firms//5)
    def sign(month, direct, firms, offset=0):
        if direct:
            cohorts.append(Cohort(month, direct, [], d, f, tools))
        if firms:
            cohorts.append(Cohort(month, firms*d.clients_per_firm,
                                  range(offset, offset+firms), d, f, tools))

    firms = {"direct": 0, "hybrid": d.firms//2, "hybrid_tools": d.firms//2}.get(plan, d.firms)
    adaptive = plan == "adaptive" and d.firms >= 2 and d.months >= 7
    if adaptive:
        sign(1, pilot*d.clients_per_firm, pilot)
    else:
        sign(1, d.businesses-firms*d.clients_per_firm, firms)
    for m in range(1, d.months+1):
        if adaptive and m == 7:
            # Equal pilot reach. Only realised cash flows through month six are visible.
            rest = d.firms-2*pilot
            partner = cohorts[1].total > cohorts[0].total
            sign(m, 0 if partner else rest*d.clients_per_firm, rest if partner else 0, pilot)
        for c in cohorts:
            c.advance(m, d, lives)
        queue = sum(c.queue for c in cohorts if c.partner)
        closed = (m-1)%12+1 in f.blackout
        staffed = plan == "assisted" and closed and queue > 0 and f.assisted_slots > 0
        slots = f.assisted_slots if staffed else (0 if closed else f.slots)
        fraction = min(1, slots/queue) if queue else 0
        for c in cohorts:
            fee = f.team_fee*c.queue/queue if staffed and c.partner else 0
            rows.append(c.bill(m, d, f, fraction, tools, fee) | dict(staffed=staffed and c.partner))
    return rows
