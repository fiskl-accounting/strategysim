"""Monthly USD list revenue and delivery cost per paying account."""
from math import isclose

from .engine import finite


def charge(quantity, tiers, mode):
    """Inclusive upper bounds. None is the final open-ended band."""
    lower, cost = 0, 0.
    for upper, rate in tiers:
        if upper is None or quantity <= upper:
            return quantity*rate if mode == "volume" else cost+(quantity-lower)*rate
        cost += (upper-lower)*rate
        lower = upper
    raise ValueError("Missing open-ended tier")


def quote(rule):
    if not isinstance(rule, dict):
        raise ValueError("Each pricing channel needs a model and account mix")
    rule = rule.copy()
    unit = rule.pop("unit", "units")
    if not isinstance(unit, str) or not unit.strip() or len(unit)>48 or not unit.isprintable() or any(c in unit for c in "|<>"):
        raise ValueError("Invalid unit label")
    model = rule.get("model")
    required = {"model", "mix", "unit_cost"}
    if model in ("usage", "per_seat"):
        required.add("unit_price")
    elif model == "tiered":
        required.update(("tiers", "mode"))
    elif model == "hybrid":
        required.update(("base", "included", "unit_price"))
    else:
        raise ValueError("Choose per_seat, usage, tiered or hybrid")
    if set(rule) != required:
        raise ValueError(f"Expected {sorted(required)} for {model}")
    for key in required & {"base", "included", "unit_cost", "unit_price"}:
        finite(rule[key], key)
    if model == "tiered":
        tiers = rule["tiers"]
        if rule["mode"] not in ("graduated", "volume") or not isinstance(tiers, list) or not tiers:
            raise ValueError("Choose graduated or volume pricing with at least one tier")
        last = 0
        for i, band in enumerate(tiers):
            if not isinstance(band, list) or len(band) != 2:
                raise ValueError("Expected [upper bound, unit price]")
            upper, rate = band
            finite(rate, "tier price")
            if i == len(tiers)-1:
                if upper is not None:
                    raise ValueError("Final tier must end in null")
            elif finite(upper, "tier bound") <= last:
                raise ValueError("Tier bounds must increase")
            last = upper
    if not isinstance(rule["mix"], list) or not rule["mix"]:
        raise ValueError("Supply a monthly account mix")
    units = billed = variable = weights = 0.
    for pair in rule["mix"]:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Expected [monthly units per account, account share]")
        quantity, share = pair
        finite(quantity, "quantity")
        finite(share, "share", maximum=1)
        if share == 0 or (model == "per_seat" and (type(quantity) is not int or quantity < 1)):
            raise ValueError("Use positive shares and whole positive seat counts")
        overage = max(0, quantity-rule.get("included", 0))
        amount = (charge(quantity, tiers, rule["mode"]) if model == "tiered"
                  else overage*rule["unit_price"])
        variable += amount*share
        billed += overage*share
        units += quantity*share
        weights += share
    if not isclose(weights, 1, abs_tol=1e-10):
        raise ValueError("Account shares must sum to one")
    base = rule.get("base", 0)
    return dict(model=model, unit=unit, units=units, metered_units=billed, base=base, variable=variable,
                list_price=finite(base+variable, "monthly list price"),
                unit_expense=finite(units*rule["unit_cost"], "delivery cost"))


def quotes(pricing, channels):
    if pricing == "flat":
        return {}
    if not isinstance(pricing, dict) or set(pricing) != set(channels):
        raise ValueError("Use flat or give one pricing object per active channel")
    return {channel: quote(pricing[channel]) for channel in channels}
