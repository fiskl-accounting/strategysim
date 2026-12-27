"""Annual operating flows by vendor, including switches and insolvencies."""
from .engine import OUTSIDE


def annual():
    return dict(revenue=0., costs=0., marketing=0., rd=0., operating_profit=0.,
                direct=0., referrals=0., switch_in=0., switch_out=0.,
                involuntary=0., departures=0., closure=0.)


def accumulate(book, monthly, flows):
    for row in monthly:
        totals = book[row["company"]]
        for key in ("revenue", "costs", "marketing", "rd"):
            totals[key] += row[key]
        totals["operating_profit"] += row["profit"]
    for flow in flows:
        src, dst = flow["from"], flow["to"]
        if src == dst:
            continue
        count = flow["customers"]
        reason = flow["reason"]
        if src == OUTSIDE:
            book[dst]["referrals" if reason == "referral" else "direct"] += count
        elif dst == OUTSIDE:
            key = {"insolvency": "closure", "involuntary_churn": "involuntary"}.get(reason, "departures")
            book[src][key] += count
        else:
            book[src]["switch_out"] += count
            book[dst]["switch_in"] += count
