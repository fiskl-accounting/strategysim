"""Illustrative terminal value at the end of the decision horizon."""
from dataclasses import replace

COST = 30000
SLOTS = 40
DELAY = 3
MONTHS = 12
RATE = .01


def brief(rows, available, bought):
    facts = []
    for i in range(0, len(rows), 3):
        q = rows[i:i+3]
        facts.append(dict(quarter=i//3+1, **{
            k: sum(r[k] for r in q) for k in ("signed_firms", "signed_direct",
                "activated_direct", "activated_managed", "direct_spend", "firm_spend", "investment")}))
    return dict(verified_quarters=facts, upgrade_cost=COST, added_monthly_slots=SLOTS,
                delay_months=DELAY, purchased_month=bought,
                can_invest=bought is None and available >= COST,
                terminal_months=MONTHS, monthly_discount=RATE)


def capacity(limits, month, bought):
    if bought is None or month < bought+DELAY:
        return limits
    return replace(limits, onboarding_slots=limits.onboarding_slots+SLOTS)


def score(d, limits, rows, tail):
    """Attribute future margin from the opening book, then the residual to pipeline."""
    end = rows[-1]
    direct, managed, firms = end["direct"], end["managed"], end["firms"]
    retained = pipeline = 0.
    for i, row in enumerate(tail, 1):
        direct *= 1-d.direct_churn
        managed *= (1-d.partner_churn)*(1-d.firm_exit)
        firms *= 1-d.firm_exit
        base = (direct*(d.monthly_price-d.direct_service)
                + managed*(d.monthly_price*(1-d.discount)*(1-d.commission)-d.partner_service)
                - firms*d.firm_support)
        retained += base/(1+RATE)**i
        pipeline += (row["operating"]-base)/(1+RATE)**i
    return dict(retained_value=retained, pipeline_value=pipeline, terminal_value=retained+pipeline,
                value_score=end["cash"]-limits.budget+retained+pipeline,
                onboarding_investment=sum(r.get("investment", 0) for r in rows))
