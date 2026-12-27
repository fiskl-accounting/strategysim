"""Compare two signed cohorts using monthly contribution after acquisition."""
import argparse
from dataclasses import asdict, dataclass, replace
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import mean

from . import __version__
from .__main__ import write
from .engine import finite


@dataclass(frozen=True)
class Deal:
    optional_counts = ()
    months: int
    businesses: int
    firms: int
    clients_per_firm: int
    monthly_price: float
    direct_cac: float
    firm_cac: float
    migration_cost: float
    direct_service: float
    partner_service: float
    firm_support: float
    discount: float
    commission: float
    direct_churn: float
    partner_churn: float
    firm_exit: float
    uptake: float
    migration_months: int
    portal_investment: float = 0
    direct_investment: float = 0

    def __post_init__(self):
        counts = ("months", "businesses", "firms", "clients_per_firm", "migration_months")
        rates = ("discount", "commission", "direct_churn", "partner_churn", "firm_exit", "uptake")
        for key, value in vars(self).items():
            if key in counts:
                if type(value) is not int or value < (0 if key in self.optional_counts else 1):
                    raise ValueError(f"Invalid count for {key}")
            else:
                finite(value, key, maximum=1 if key in rates else float("inf"))
        if self.monthly_price == 0:
            raise ValueError("monthly_price must be positive")


def cohort(deal, channel, *, departures=None):
    """Optional departures maps billing month to exact firm losses, replacing the hazard."""
    if channel not in ("direct", "partner"):
        raise ValueError("Unknown channel")
    partner = channel == "partner"
    if departures is not None:
        if not partner or any(type(m) is not int or not 2 <= m <= deal.months or
                              type(n) is not int or n < 0 for m, n in departures.items()):
            raise ValueError("Specify whole-firm exits from month two onwards")
        if sum(departures.values()) > deal.firms:
            raise ValueError("Too many firm exits")
    firms = deal.firms if partner else 0
    price = deal.monthly_price * (1 - deal.discount if partner else 1)
    churn = deal.partner_churn if partner else deal.direct_churn
    service = deal.partner_service if partner else deal.direct_service
    cac = firms * deal.firm_cac if partner else deal.businesses * deal.direct_cac
    investment = deal.portal_investment if partner else deal.direct_investment
    balance = -cac - investment
    clients = 0
    rows = []
    for month in range(1, deal.months + 1):
        exits = 0
        if partner and month > 1:
            exits = firms * deal.firm_exit if departures is None else departures.get(month, 0)
        lost = clients * exits / firms if firms else 0
        firms -= exits
        cancelled = (clients - lost) * churn
        if partner:
            added = (firms * deal.clients_per_firm * deal.uptake / deal.migration_months
                     if month <= deal.migration_months else 0)
        else:
            added = deal.businesses if month == 1 else 0
        clients = max(0, clients - lost - cancelled + added)
        mrr = clients * price
        commission = mrr * deal.commission if partner else 0
        migration = added * deal.migration_cost if partner else 0
        support = firms * deal.firm_support
        operating = mrr - commission - migration - support - service * clients
        balance += operating
        rows.append(dict(channel=channel, month=month, firms=firms, firm_exits=exits,
                         activated=added, lost_with_firm=lost, cancelled=cancelled,
                         paying=clients, mrr=mrr, commission=commission, migration=migration,
                         firm_support=support, service=clients*service, operating=operating,
                         acquisition=cac if month == 1 else 0, investment=investment if month == 1 else 0,
                         cumulative=balance))
    return rows


def summary(rows):
    first, last = rows[0], rows[-1]
    activated = sum(r["activated"] for r in rows)
    return dict(channel=first["channel"], acquisition=first["acquisition"],
                investment=first["investment"], activated=activated,
                effective_cac=first["acquisition"]/activated if activated else None,
                payback=next((r["month"] for r in rows if r["cumulative"] >= 0), None),
                paying=last["paying"], mrr=last["mrr"], revenue=sum(r["mrr"] for r in rows),
                contribution=last["cumulative"])


def thresholds(d):
    """Solve for equality using linearity in uptake, CAC and investment."""
    direct = cohort(d, "direct")[-1]["cumulative"]
    partner = cohort(d, "partner")[-1]["cumulative"]
    zero = cohort(replace(d, uptake=0), "partner")[-1]["cumulative"]
    full = cohort(replace(d, uptake=1), "partner")[-1]["cumulative"]
    undiscounted = cohort(replace(d, discount=0), "partner")
    net_fees = sum(r["mrr"] for r in undiscounted) * (1 - d.commission)
    headroom = undiscounted[-1]["cumulative"] - direct
    uptake = (direct-zero)/(full-zero) if full > zero else None
    size = d.clients_per_firm * (direct-zero)/(partner-zero) if partner > zero else None
    return dict(uptake_to_match=uptake,
                clients_per_firm_to_match=max(1, ceil(round(size, 10))) if size is not None else None,
                discount_to_match=headroom/net_fees if net_fees else None,
                direct_cac_to_match=d.direct_cac+(direct-partner)/d.businesses,
                firm_cac_to_match=d.firm_cac+(partner-direct)/d.firms,
                partner_advantage=partner-direct)


def risk(d, trials, seed):
    """Sample whole firm exits. Client-level attrition stays at its expected value."""
    rng = Random(seed)
    direct = cohort(d, "direct")[-1]["cumulative"]
    # One identical firm's contribution for each possible number of billed months.
    unit = replace(d, firms=1, portal_investment=0, firm_exit=0)
    values = [r["cumulative"] for r in cohort(unit, "partner")]
    results = []
    for trial in range(trials):
        total = -d.portal_investment
        exits = 0
        for _ in range(d.firms):
            lifetime = 1
            while lifetime < d.months and rng.random() >= d.firm_exit:
                lifetime += 1
            total += values[lifetime-1]
            exits += lifetime < d.months
        results.append(dict(trial=trial, exits=exits, contribution=total, advantage=total-direct))
    return results


def sensitivity(d):
    for ramp in sorted({1, 3, 6, 12, d.migration_months}):
        for uptake in sorted({.5, .6, .7, .8, .9, 1, d.uptake}):
            for discount in sorted({0, .1, .2, .3, d.discount}):
                yield replace(d, migration_months=ramp, uptake=uptake, discount=discount)


def compare(d, trials, seed, output):
    if trials < 1:
        raise ValueError("Use at least one trial")
    direct = cohort(d, "direct")
    variants = {"base": d, "full_phased": replace(d, uptake=1),
                "full_immediate": replace(d, uptake=1, migration_months=1)}
    runs = {"direct": direct, **{k: cohort(v, "partner") for k, v in variants.items()}}
    runs["full_list_phased"] = cohort(replace(d, uptake=1, discount=0), "partner")
    runs["no_exits"] = cohort(d, "partner", departures={})
    if d.months >= 13:
        for exits in (1, 5):
            if exits <= d.firms:
                runs[f"lose_{exits}_month_13"] = cohort(d, "partner", departures={13: exits})
    summaries = [dict(case=name, **summary(rows)) for name, rows in runs.items()]
    grid = [dict(migration_months=case.migration_months, uptake=case.uptake, discount=case.discount,
                 **summary(cohort(case, "partner")), **thresholds(case)) for case in sensitivity(d)]
    draws = risk(d, trials, seed)
    values = sorted(r["contribution"] for r in draws)
    report = dict(version=__version__, seed=seed, trials=trials,
                  risk_mean=mean(values), risk_p10=values[trials//10], risk_p90=values[-1-trials//10],
                  fraction_ahead=mean(r["advantage"] > 1e-7 for r in draws), **thresholds(d))
    output.mkdir(parents=True, exist_ok=False)
    write(output/"summary.csv", summaries)
    write(output/"months.csv", [dict(case=k, **r) for k, rows in runs.items() for r in rows])
    write(output/"sensitivity.csv", grid)
    write(output/"risk.csv", draws)
    for name, data in [("assumptions", asdict(d)), ("metrics", report)]:
        (output/f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--trials", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        d = Deal(**json.loads(args.scenario.read_text(encoding="utf-8")))
        for r in compare(d, args.trials, args.seed, args.output):
            print(f"{r['case']:20} {r['paying']:8.1f} paying | USD {r['contribution']:,.0f} contribution")
    except (OSError, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
