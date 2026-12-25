"""Separate changes in accounting economics from changes in scoring."""
from dataclasses import replace
from statistics import mean

from examples.arena import arena
from strategysim.engine import Scenario
from strategysim.learned import trained
from strategysim.quarterly import scripted
from strategysim.tournament import match


def compare():
    base = Scenario.from_dict(arena())
    lineup = {"seat1": ("trained", trained), "seat2": ("adaptive", scripted),
              "seat3": ("steady", lambda v: scripted(v, False))}
    scenarios = {"legacy": replace(base, economics=None), "current": base,
                 "no_maintenance": replace(base, economics=replace(base.economics, maintenance_fraction=0)),
                 "no_feedback": replace(base, economics=replace(base.economics, renewal_sensitivity=0))}
    for label, scenario in scenarios.items():
        for rule in ("classic", "magnitude"):
            results = [r for seed in (42, 43, 44)
                       for r in match(scenario, lineup, seed, 12, scoring=rule)[0]]
            for name, _ in lineup.values():
                rows = [r for r in results if r["ceo"] == name]
                yield dict(economics=label, scoring=rule, ceo=name,
                           **{k: mean(r[k] for r in rows) for k in ("profit", "share", "points")})


def threshold_check():
    from strategysim.learned import retrained
    base = Scenario.from_dict(arena())
    for minimums in (True, False):
        scenario = base if minimums else replace(base, segments=tuple(
            replace(s, minimum_capabilities={}) for s in base.segments))
        for label, candidate in [("trained", trained), ("retrained", retrained)]:
            lineup = {"seat1": (label, candidate), "seat2": ("adaptive", scripted),
                      "seat3": ("steady", lambda v: scripted(v, False))}
            rows = [match(scenario, lineup, seed, 12)[0][0] for seed in (42, 43, 44)]
            yield dict(minimums=minimums, ceo=label,
                       **{k: mean(r[k] for r in rows) for k in ("profit", "share", "points")})


if __name__ == "__main__":
    for row in compare():
        print(row["economics"], row["scoring"], row["ceo"],
              f"${row['profit']:,.0f}", f"{row['share']:.2%}", f"{row['points']:.3f}")
    for row in threshold_check():
        print(row)
