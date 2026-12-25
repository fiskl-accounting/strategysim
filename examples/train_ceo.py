"""Train a small policy by random search in self-contained simulation trials."""
import argparse
import random
from statistics import mean

from examples.arena import arena
from strategysim.engine import Scenario
from strategysim.quarterly import scripted
from strategysim.tournament import match


def train(trials=24, *, current=False):
    from strategysim.learned import policy
    scenario = Scenario.from_dict(arena(legacy=not current))
    rng = random.Random(7)
    best = None
    for _ in range(trials):
        weights = [round(rng.uniform(-1, 1), 4) for _ in range(6)]
        lineup = {"seat1": ("candidate", policy(weights)), "seat2": ("adaptive", scripted),
                  "seat3": ("steady", lambda v: scripted(v, False))}
        scores = []
        for seed in (11, 12):
            rows, _, _ = match(scenario, lineup, seed, 12, scoring="magnitude" if current else "classic")
            scores.append(rows[0]["points"])
        if best is None or mean(scores) > best[0]:
            best = mean(scores), weights
    return best


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", action="store_true")
    print(train(current=parser.parse_args().current))
