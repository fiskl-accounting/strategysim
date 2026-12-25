"""Build a standalone interactive report from a distribution run."""
import argparse
import json
from pathlib import Path

from strategysim.distribution import Deal, cohort, summary, thresholds, sensitivity


def build(d):
    def series(case, channel):
        rows = cohort(case, channel)
        s = summary(rows)
        return dict(**s, path=[-s["acquisition"]-s["investment"]] + [r["cumulative"] for r in rows])

    grid = [dict(ramp=case.migration_months, uptake=case.uptake, discount=case.discount,
                 **series(case, "partner"), **thresholds(case)) for case in sensitivity(d)]
    data = dict(d=vars(d), direct=series(d, "direct"), grid=grid)
    return Path(__file__).with_suffix(".html").read_text(encoding="utf-8").replace(
        "__DATA__", json.dumps(data, allow_nan=False).replace("<", "\\u003c"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    inputs = json.loads((args.folder / "assumptions.json").read_text())
    (args.folder / "distribution.html").write_text(build(Deal(**inputs)), encoding="utf-8")
