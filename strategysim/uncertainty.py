"""Matched experiment definitions and deterministic sampling of economic inputs."""
from copy import deepcopy
from math import exp, log
from random import Random

from . import engineering as eng
from .engine import Scenario, finite


def sample(rng, spec):
    if not isinstance(spec, list) or len(spec) != 3:
        raise ValueError("Use [distribution, low, high]")
    distribution, low, high = spec
    finite(low, "lower bound", -float("inf"))
    finite(high, "upper bound", low)
    if distribution == "uniform":
        return rng.uniform(low, high)
    if distribution == "log" and low > 0:
        return exp(rng.uniform(log(low), log(high)))
    if distribution == "integer" and type(low) is type(high) is int:
        return rng.randint(low, high)
    raise ValueError(f"Invalid distribution {spec}")


def targets(node, path):
    """Resolve existing numeric leaves only. Lists are addressed by entity ID."""
    key, *rest = path
    if isinstance(node, list):
        node = {item["id"]: item for item in node}
    if not isinstance(node, dict) or (key != "*" and key not in node):
        raise ValueError(f"Unknown input {key}")
    for name in node if key == "*" else [key]:
        if rest:
            yield from targets(node[name], rest)
        else:
            finite(node[name], name, -float("inf"))
            yield node, name


def draw(design, index):
    model = deepcopy(design["model"])
    rng = Random(f"{design['stream']}/{index}")
    params = {}
    for item in design["inputs"]:
        value = sample(rng, item["range"])
        if "floor" in item:
            value = max(value, item["floor"])
        params[item["name"]] = value
        for node, key in targets(model, item["path"].split(".")):
            node[key] = node[key]*value if item.get("multiply") else value
    if design["preferences"]:
        for segment in model["scenario"]["segments"]:
            weights = segment["preferences"]
            for k in weights:
                factor = sample(rng, design["preferences"])
                params[f"preference.{segment['id']}.{k}"] = factor
                weights[k] *= factor
            total = sum(weights.values())
            segment["preferences"] = {k: v/total for k, v in weights.items()}
    return model, params


def prepare(model, legacy):
    scenario = deepcopy(model["scenario"])
    catalog = {}
    for k, p in model["projects"].items():
        finite(p["scale"], "project scale", 1e-10)
        for work in p["effort"]:
            finite(work, "effort")
        for delta in p["effects"].values():
            finite(delta, "project effect")
        catalog[k] = (*[v*p["scale"] for v in p["effort"]], p["effects"])
    cfg = eng.DEFAULT | model["team"] | dict(plans=model["plans"], impact=model["impact"])
    companies = {c["id"]: c for c in scenario["companies"]}
    for seat, payroll in model["payroll"].items():
        finite(payroll, "monthly payroll")
        companies[seat]["fixed_cost"] += payroll
    eng.validate(cfg, catalog=catalog, vendors=set(companies))
    response = model["response"]
    for key in ("discount_month", "imitation_lag"):
        if type(response[key]) is not int or response[key] < 1:
            raise ValueError(f"Expected positive integer {key}")
    finite(response["imitation"], "imitation", 0, 1)
    finite(response["price_cut"], "price_cut", 0, .99)
    finite(model["rival_scale"], "rival_scale", 1, 100)
    eng.validate(eng.DEFAULT | model["rival_team"])
    size = max(1, round(model["rival_scale"]))
    rival = eng.DEFAULT | model["rival_team"]
    rival = rival | {k: rival[k]*size for k in ("seniors", "juniors", "designers")}
    rules = dict(focal=model["focal"], catalog=catalog, rivals=model["rivals"],
                 legacy_stream=legacy, rival_team=rival, **model["response"])
    return scenario, cfg, rules


def simulate(design, index):
    seed = design["start"] + index
    model, params = draw(design, index)
    scenario, cfg, rules = prepare(model, design["legacy_stream"])
    values = []
    for plan in cfg["plans"]:
        rows, _ = eng.match(scenario, cfg, plan, seed, experiment=rules)
        values.append(rows[rules["focal"]])
    return dict(seed=seed, **params), values


def check_keys(obj, names, label):
    if not isinstance(obj, dict) or set(obj) != set(names.split()):
        raise ValueError(f"Expected {label} fields {names}")


def validate(design):
    check_keys(design, "version markets start stream legacy_stream baseline preferences inputs model", "design")
    if type(design["version"]) is not int or design["version"] != 1:
        raise ValueError("Expected design version 1")
    if type(design["markets"]) is not int or not 2 <= design["markets"] <= 10000:
        raise ValueError("Choose 2–10000 markets")
    if type(design["start"]) is not int or design["start"] < 1:
        raise ValueError("Expected a positive starting seed")
    if type(design["legacy_stream"]) is not bool or not isinstance(design["stream"], str):
        raise ValueError("Invalid stream settings")
    model = design["model"]
    check_keys(model, "scenario focal payroll team plans projects impact rivals rival_team rival_scale response", "model")
    for key in ("scenario", "team", "plans", "projects", "payroll", "impact", "rivals", "rival_team"):
        if not isinstance(model[key], dict):
            raise ValueError(f"Expected an object for {key}")
    if not all(isinstance(name, str) and name.strip() for name in model["plans"]):
        raise ValueError("Use nonempty plan names")
    plans = model["plans"]
    if not isinstance(plans, dict) or len(plans) < 2 or design["baseline"] not in plans:
        raise ValueError("Choose a baseline and at least one alternative")
    scenario = Scenario.from_dict(model["scenario"])
    eng.Engine(scenario)
    vendors = {c.id for c in scenario.companies}
    focal = model["focal"]
    if set(model["payroll"]) - vendors:
        raise ValueError("Unknown payroll vendor")
    if focal not in vendors or set(model["rivals"]) != vendors - {focal}:
        raise ValueError("Assign every other company a rival queue")
    keys = set(scenario.capability_names)
    if not keys or ("accounting_firms" in {s.id for s in scenario.segments} and "collaboration" not in keys):
        raise ValueError("Engineering requires capabilities and practice referrals require collaboration")
    for k, p in model["projects"].items():
        check_keys(p, "effort effects scale", "project")
        if k in keys or not k or not isinstance(p["effort"], list) or len(p["effort"]) != 3:
            raise ValueError("Use distinct project IDs with three effort estimates")
        for v in p["effort"]:
            finite(v, "effort")
        if not isinstance(p["effects"], dict) or set(p["effects"]) - keys - {"conversion"}:
            raise ValueError("Unsupported capability")
    for q in model["rivals"].values():
        if not isinstance(q, list) or len(set(q)) != len(q) or set(q)-set(model["projects"]):
            raise ValueError("Invalid rival queue")
    team_keys = set(eng.DEFAULT)-{"plans", "impact"}
    if set(model["team"]) - team_keys or set(model["rival_team"]) - {
            "seniors", "juniors", "designers", "maintenance", "interruption",
            "review_share", "junior_weight", "release_lag"}:
        raise ValueError("Invalid team option")
    check_keys(model["response"], "imitation imitation_lag price_cut discount_month", "response")
    if not isinstance(design["inputs"], list):
        raise ValueError("Use an ordered list of inputs")
    names = {"seed"}
    for item in design["inputs"]:
        if not isinstance(item, dict) or not {"name", "path", "range"} <= set(item):
            raise ValueError("Expected name, path and range for each input")
        if set(item)-{"name", "range", "path", "multiply", "floor"} or type(item.get("multiply", False)) is not bool:
            raise ValueError("Invalid input option")
        name = item["name"]
        if not isinstance(name, str) or not name or name in names or name.startswith("preference."):
            raise ValueError("Use unique input names")
        names.add(name)
        if "floor" in item:
            finite(item["floor"], "floor", -float("inf"))
        if not isinstance(item["path"], str):
            raise ValueError("Expected a dotted input path")
        path = item["path"].split(".")
        if not list(targets(model, path)):
            raise ValueError("Input selected no parameters")
        sample(Random(0), item["range"])
    if design["preferences"] is not None:
        sample(Random(0), design["preferences"])
        if design["preferences"][1] <= 0:
            raise ValueError("Preference factors must be positive")
    prepare(model, design["legacy_stream"])
    prepare(draw(design, 0)[0], design["legacy_stream"])
