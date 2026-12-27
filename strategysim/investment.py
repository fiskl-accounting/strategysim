"""Capacity-limited first-year projects and incremental economics on matched customer pools."""
from dataclasses import dataclass, replace
from random import Random

from .customers import Cohort
from .engine import finite

PROJECTS = ("activation", "migration")
PLANS = {"hold": (), "activation": ("activation",), "migration": ("migration",),
         "activation_first": PROJECTS, "migration_first": PROJECTS[::-1], "parallel": PROJECTS}


@dataclass(frozen=True)
class Team:
    senior: float
    junior: float
    design: float
    senior_pay: float
    junior_pay: float
    design_pay: float
    mentoring: float
    junior_output: float
    design_per_unit: float
    maintenance_share: float
    base_upkeep: float
    release_upkeep: float
    debt_drag: float
    build_expense_per_unit: float
    monthly_release_cost: float

    def __post_init__(self):
        for k, v in vars(self).items():
            finite(v, k, maximum=1 if k == "maintenance_share" else float("inf"))
        if not self.mentoring or not self.design_per_unit:
            raise ValueError("Supervision and design requirements must be positive")

    @property
    def payroll(self):
        return self.senior*self.senior_pay+self.junior*self.junior_pay+self.design*self.design_pay

    @property
    def capacity(self):
        supervised = min(self.junior, self.senior/self.mentoring)
        return min(self.design/self.design_per_unit,
                   self.senior+supervised*(self.junior_output-self.mentoring))


def validate(spec):
    if set(spec) != {"team", "projects", "correlation", "effort_multiplier", "migration_saving",
                     "extra_slots", "rival", "materiality"} or set(spec["projects"]) != set(PROJECTS):
        raise ValueError("Unexpected or missing investment fields")
    Team(**spec["team"])
    finite(spec["correlation"], "correlation", maximum=1)
    finite(spec["extra_slots"], "extra_slots")
    finite(spec["materiality"], "materiality")
    rival = spec["rival"]
    if set(rival) != {"budget", "cost_per_unit", "lag", "erosion"}:
        raise ValueError("Invalid rival")
    for key in ("budget", "cost_per_unit", "erosion"):
        finite(rival[key], key, maximum=1 if key == "erosion" else float("inf"))
    if type(rival["lag"]) is not int or rival["lag"] < 1:
        raise ValueError("Invalid imitation lag")
    for name, p in spec["projects"].items():
        if set(p) != {"proof", "build", "success", "lift"}:
            raise ValueError(f"Invalid project {name}")
        for k in ("proof", "build"):
            finite(p[k], k, minimum=.001)
        finite(p["success"], "success", maximum=1)
    for key, bounds in [("effort", spec["effort_multiplier"]), ("saving", spec["migration_saving"]),
                        *((k, p["lift"]) for k, p in spec["projects"].items())]:
        lo, hi = bounds
        finite(lo, key, minimum=.001 if key == "effort" else 0)
        finite(hi, key, minimum=lo, maximum=float("inf") if key == "effort" else 1)


def draw(spec, seed):
    rng = Random(f"product/{seed}")
    shared = rng.random() < spec["correlation"]
    common = rng.random()
    result = dict(saving=rng.uniform(*spec["migration_saving"]))
    for name in PROJECTS:
        p = spec["projects"][name]
        u = rng.random()
        result[name+"_ok"] = (common if shared else u) < p["success"]
        result[name+"_lift"] = rng.uniform(*p["lift"])
        result[name+"_effort"] = rng.uniform(*spec["effort_multiplier"])
    return result


def schedule(spec, sample, plan, months):
    team = Team(**spec["team"])
    rival = spec["rival"]
    funds = rival["budget"]
    debt = 0.
    queue = list(PLANS[plan])
    tasks = {p: [spec["projects"][p][k]*sample[p+"_effort"] for k in ("proof", "build")]
             for p in queue}
    live, copied = {}, set()
    for month in range(1, months+1):
        copied_cost = 0.
        for p, start in live.items():
            cost = sum(spec["projects"][p][k] for k in ("proof", "build"))*rival["cost_per_unit"]
            if p not in copied and month-start >= rival["lag"] and funds >= cost:
                funds -= cost
                copied_cost += cost
                copied.add(p)
        capacity = team.capacity/(1+team.debt_drag*debt)
        need = team.base_upkeep+len(live)*team.release_upkeep
        upkeep = min(need+debt, capacity*team.maintenance_share)
        debt = max(0., debt+need-upkeep)
        available = capacity-upkeep if month <= 12 else 0.
        work = {p: 0. for p in PROJECTS}
        failed, finished = [], []
        # Monthly allocation. A failed proof stops its lane for this month.
        lanes = queue[:] if plan == "parallel" else queue[:1]
        for p in lanes:
            left = available/len(lanes)
            while left > 1e-10 and tasks[p]:
                amount = min(left, tasks[p][0])
                left -= amount
                work[p] += amount
                tasks[p][0] -= amount
                if tasks[p][0] > 1e-10:
                    break
                tasks[p].pop(0)
                if tasks[p] and not sample[p+"_ok"]:
                    failed.append(p)
                    queue.remove(p)
                    break
                if not tasks[p]:
                    queue.remove(p)
                    finished.append(p)
        row = dict(month=month, capacity=capacity, upkeep=upkeep, debt=debt,
                   payroll=team.payroll, rival_cost=copied_cost, failed=",".join(failed),
                   completed=",".join(finished), unfinished=",".join(queue),
                   build_cost=sum(work.values())*team.build_expense_per_unit,
                   running_cost=len(live)*team.monthly_release_cost)
        for p in PROJECTS:
            row[p+"_work"] = work[p]
            row[p] = (1-rival["erosion"] if p in copied else 1.) if p in live else 0.
            row[p+"_live"] = p in live
        yield row
        live.update({p: month+1 for p in finished})


BILLING = ("list_revenue", "discount_value", "revenue", "delivery", "service", "commission", "support")


def simulate(d, f, lives, spec, sample, plan, rates=None):
    """Four quarterly waves, same channel opportunities for every plan."""
    rates = rates or {}
    cohorts = []
    for row in schedule(spec, sample, plan, d.months):
        m = row["month"]
        a, b = row["activation"], row["migration"]
        # Rival copying affects conversion advantage, never internal labour savings.
        active = row["migration_live"]
        terms = replace(d, migration_cost=d.migration_cost*(1-sample["saving"]*active))
        funnel = replace(f, direct_activation=min(1, f.direct_activation+a*sample["activation_lift"]),
                         partner_activation=min(1, f.partner_activation+b*sample["migration_lift"]),
                         friction=max(0, f.friction-active*f.friction_reduction))
        if m in (1, 4, 7, 10):
            i = (m-1)//3
            n = (i+1)*d.businesses//4-i*d.businesses//4
            ids = range(i*d.firms//4, (i+1)*d.firms//4)
            if n:
                cohorts.append(Cohort(m, n, [], d, f, False))
            if ids:
                cohorts.append(Cohort(m, len(ids)*d.clients_per_firm, ids, d, f, active))
        for c in cohorts:
            c.advance(m, d, lives)
        queue = sum(c.queue for c in cohorts if c.partner)
        slots = 0 if (m-1)%12+1 in f.blackout else f.slots+active*spec["extra_slots"]
        share = min(1, slots/queue) if queue else 0
        row.update(dict.fromkeys(BILLING, 0.))
        row.update(direct_units=0., partner_units=0., direct=0., partner=0., direct_added=0., partner_added=0., paying=0.,
                   migration_spend=0., trials=0., acquisition=0.)
        for c in cohorts:
            channel = "partner" if c.partner else "direct"
            r = c.bill(m, terms, funnel, share, False, 0, rates.get(channel))
            for key in BILLING:
                row[key] += r[key]
            row[channel+"_units"] += r["consumed"]
            row[r["channel"]] += r["net"]
            row[r["channel"]+"_added"] += r["added"]
            row["paying"] += r["paying"]
            row["migration_spend"] += r["migration"]
            row["trials"] += r["trials"]
            row["acquisition"] += r["acquisition"]
        row["net"] = row["direct"]+row["partner"]-row["payroll"]-row["build_cost"]-row["running_cost"]
        yield row
