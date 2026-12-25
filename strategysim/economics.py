"""Optional monthly maintenance, customer experience and finite marketing reach."""
from dataclasses import dataclass
from math import isfinite, log1p


@dataclass(frozen=True)
class Economics:
    brand_update: float = 0
    marketing_cap: float = 2.0
    maintenance_fraction: float = .25
    decay: float = .006
    support_rate: float = .02
    satisfaction_update: float = .25
    renewal_sensitivity: float = 2.0

    def __post_init__(self):
        for name, value in vars(self).items():
            limit = 100 if name in ("marketing_cap", "renewal_sensitivity") else 1
            if type(value) not in (float, int) or not isfinite(value) or not 0 <= value <= limit:
                raise ValueError(f"Invalid economics.{name}")
        if self.marketing_cap == 0:
            raise ValueError("marketing_cap must be positive")

    def marketing(self, spend, scale):
        # Harmonic saturation preserves the old initial slope at zero.
        return log1p(spend / (scale + spend / self.marketing_cap))

    def maintain(self, state, rd, scale):
        due = self.maintenance_fraction * scale + state.technical_debt
        paid = min(rd, due)
        state.technical_debt = due - paid
        burden = state.technical_debt / (scale + state.technical_debt)
        factor = 1 - self.decay * burden
        state.quality *= factor
        for key in state.capabilities:
            state.capabilities[key] *= factor
        return rd - paid, burden

    def satisfaction(self, previous, fit, price, reference, burden):
        experience = fit * min(1, reference / price) * (1 - burden)
        return previous + self.satisfaction_update * (experience - previous)
