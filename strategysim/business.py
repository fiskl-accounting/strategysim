"""User-facing language and optional channels for flat subscription studies."""
from .engine import finite

TERMS = dict(direct="direct prospects", partner="partners", customers="accounts",
             activation="Trial activation", migration="Partner onboarding",
             hold="No new build", parallel="Both in parallel")
CHANNELS = {"direct": "businesses", "partner": "firms"}
PROJECT = {"direct": "activation", "partner": "migration"}
RANGES = {"direct": {"direct_activation", "direct_payment", "direct_churn"},
          "partner": {"uptake", "discount", "firm_exit", "commission", "slots", "friction",
                      "partner_activation", "partner_payment", "partner_churn"}}


def setup(name, channels, terms=None, pricing="flat"):
    if pricing != "flat":
        raise ValueError("Unsupported pricing model. Only flat monthly subscriptions are supported. "
                         "Seat expansion, usage and tiered revenue require separate models.")
    if (not isinstance(channels, list) or not channels or not set(channels) <= CHANNELS.keys()
            or len(set(channels)) != len(channels)):
        raise ValueError("Choose direct, partner or both exactly once")
    if terms is None:
        terms = {}
    if not isinstance(terms, dict) or set(terms)-TERMS.keys():
        raise ValueError("Unknown terminology. See docs/saas.md")
    labels = TERMS | terms
    for value in [name, *labels.values()]:
        if (not isinstance(value, str) or not value.strip() or len(value) > 96
                or not value.isprintable() or any(c in value for c in "|<>[]")
                or value.lstrip().startswith(("=", "+", "-", "@"))):
            raise ValueError("Use short, printable business names and labels")
    if len(set(labels.values())) != len(labels):
        raise ValueError("Use distinct terms")
    return dict(name=name, channels=channels, terms=labels, pricing=pricing)


def routes(design):
    return [k for k, field in CHANNELS.items() if design["deal"][field] > 0]


def describe(design):
    raw = design.get("business", {})
    if set(raw)-{"name", "terms", "pricing", "applied", "targets"}:
        raise ValueError("Unknown business metadata")
    data = setup(raw.get("name", "Subscription business"), routes(design),
                 raw.get("terms"), raw.get("pricing", "flat"))
    for k in ("applied", "targets"):
        if k in raw:
            finite(raw[k], k)
            data[k] = raw[k]
    return data


def prepare(design, business):
    """Set channel volumes and pricing once at initialisation."""
    for c, field in CHANNELS.items():
        if c not in business["channels"]:
            design["deal"][field] = 0
    design["funnel"]["blackout"] = []
    design["deal"]["partner_list_price"] = design["deal"]["monthly_price"]


def active_ranges(design):
    excluded = set()
    for channel in CHANNELS:
        if not design["deal"][CHANNELS[channel]]:
            excluded.update(RANGES[channel])
    return {k: v for k, v in design["ranges"].items() if k not in excluded}


def plan_labels(terms):
    return terms | {"activation_first": terms["activation"]+" then "+terms["migration"],
                    "migration_first": terms["migration"]+" then "+terms["activation"]}
