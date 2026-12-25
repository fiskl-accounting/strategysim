"""Small linear CEO policy fitted offline by simulation search."""
from statistics import mean


def policy(weights):
    price, reaction, development, cash, floors, gaps = weights

    def decide(view):
        own = view["own"]
        rivals = [r for r in view["competitors"].values() if r["active"]]
        base = view["opening_price"]
        market = mean(r["price"] for r in rivals) if rivals else base
        low, high = view["price_range"]
        target = min(high, max(low, base * (1 + .2 * price) + reaction * (market - base)))
        budget = view["monthly_limit"]
        reserve = 3 * view["own_fixed_cost"]
        if own["cash"] < reserve:
            budget *= (1 + cash) / 2
        scores = {}
        for key, current in own["capabilities"].items():
            projected = current + sum(r[key] for r in own["releases"].values())
            if projected >= 1:
                continue
            demand = sum(p[key] for p in view["preferences"].values())
            blocked = sum(r["minimum_capabilities"].get(key, 0) > projected
                          for r in view["market_rules"].values())
            leader = max((r["capabilities"][key] for r in rivals), default=projected)
            scores[key] = demand + floors * blocked + gaps * (leader - projected)
        top = sorted(scores, key=lambda k: (-scores[k], k))[:view["max_priorities"]]
        rd = budget * (1 + development) / 2 if top or not own["capabilities"] else 0
        return dict(price=target, marketing=budget-rd, rd=rd,
                    roadmap={k: 1/len(top) for k in top} if rd else {},
                    rationale=f"Price against rival mean {market:.2f}. Rank investment by demand, thresholds and rival gaps.")
    return decide

# First highest-scoring candidate from python -m examples.train_ceo
trained = policy((-0.884, 0.0149, -0.925, -0.1327, -0.8603, -0.8186))

# Same training search under v0.5 economics and magnitude scoring.
retrained = policy((0.3524, -0.892, 0.7991, 0.5599, 0.749, 0.5957))
