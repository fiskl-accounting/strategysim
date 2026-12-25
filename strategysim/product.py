"""Capability scores and customer preferences. No industry-specific rules."""
from math import fsum, isclose, isfinite


def validate_vector(values, keys, label, *, shares=False):
    if not isinstance(values, dict) or set(values) != set(keys):
        raise ValueError(f"{label} must contain exactly {sorted(keys)}")
    for name, value in values.items():
        if type(value) not in (int, float) or not 0 <= value <= 1 or not isfinite(value):
            raise ValueError(f"{label}.{name} must be a number from 0 to 1")
    if shares and not isclose(fsum(values.values()), 1.0, rel_tol=0, abs_tol=1e-9):
        raise ValueError(f"{label} must sum to 1")


def fit(scores, preferences):
    return fsum(scores[key] * preferences[key] for key in sorted(preferences))


def allocation(keys, proposed):
    if proposed is None:
        return {key: 1 / len(keys) for key in keys}
    if not keys or not isinstance(proposed, dict) or not set(proposed) <= set(keys):
        raise ValueError("R&D allocation requires known capabilities")
    result = {key: proposed.get(key, 0) for key in keys}
    validate_vector(result, keys, "R&D allocation", shares=True)
    return result
