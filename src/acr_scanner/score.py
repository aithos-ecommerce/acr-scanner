"""Score = a pure function of the evidence.

No network, no clock, no randomness: the same evidence and the same grid always give the same result.
The grid (weights, pillars, grade thresholds) comes from ``acr_scanner.methodology``; this module holds
only the rule that decides, from the evidence, whether each control passes.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .fetch import not_measured
from .methodology import Methodology, load as _load
from .version import __version__ as ENGINE_VERSION


def present(evidence: dict, *paths: str) -> bool:
    files = {a["path"]: a for a in evidence.get("agent_files", [])}
    return any(files.get(p, {}).get("present") for p in paths)


def robots_ai(evidence: dict, tokens: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(AI bots named in robots.txt, AI bots, or '*', disallowed from the whole site)."""
    token_set = {t.lower() for t in (tokens if tokens is not None else _load().ai_robot_tokens)}
    rules_by_agent: dict[str, set[tuple[str, str]]] = {}
    display_name: dict[str, str] = {}
    for g in (evidence.get("robots") or {}).get("groups", []) or []:
        rules = [tuple(r) for r in g.get("rules", [])]
        for a in g.get("agents", []):
            al = a.lower()
            if al in token_set or al == "*":
                rules_by_agent.setdefault(al, set()).update(rules)
                display_name.setdefault(al, "*" if al == "*" else a)
    named, blocked = [], []
    for al, rules in rules_by_agent.items():
        name = display_name[al]
        if al in token_set:
            named.append(name)
        if ("disallow", "/") in rules and ("allow", "/") not in rules:
            blocked.append(name)
    return sorted(named), sorted(blocked)


PRODUCT_FIELDS = ("price", "availability", "gtin", "sku", "mpn", "shippingDetails", "hasMerchantReturnPolicy")


def best_product(evidence: dict) -> dict | None:
    """Of the product pages fetched, the one whose structured data carries the most fields."""
    prods = [p.get("product") or {} for p in evidence.get("products", []) if p.get("is_product")]
    if not prods:
        return None
    return max(prods, key=lambda p: sum(bool(p.get(k)) for k in PRODUCT_FIELDS))


def platform_of(evidence: dict):
    """Platform: the engine writes ``platform``; older audits carry it in ``verdicts.platform``."""
    v = (evidence.get("verdicts") or {}).get("platform")
    if v is None:
        v = evidence.get("platform")
    return (v or [None])[0]


# Where each control reads its evidence: the agent files it looks at (by path), and the other parts of the evidence.
CONTROL_SOURCES = {
    "ucp": ["/.well-known/ucp"], "checkout": ["/.well-known/ucp"], "payments": ["/.well-known/ucp"],
    "agent_api": ["/.well-known/ucp", "/api/mcp", "/.well-known/mcp.json", "/.well-known/mcp"],
    "a2a": ["/.well-known/agent-card.json", "/.well-known/agent.json"],
    "acp": ["/.well-known/acp.json"],
    "signatures": ["/.well-known/ucp", "/.well-known/http-message-signatures-directory"],
    "llms": ["/llms.txt"], "llms_full": ["/llms-full.txt"], "agents_md": ["/agents.md"],
    "webmcp": ["home"], "reachable": ["home"],
    "robots": ["robots"], "robots_ai": ["robots"], "robots_open": ["robots"],
    "product_ld": ["products"], "price": ["products"], "stock": ["products"], "identifier": ["products"],
    "policies": ["products"],
}


def _source_unmeasured(evidence: dict, src: str, files: dict) -> bool:
    if src == "home":
        h = evidence.get("home") or {}
        return not_measured(h.get("status"), h.get("error"))
    if src == "robots":
        r = evidence.get("robots") or {}
        return not_measured(r.get("status"), r.get("error"))
    if src == "products":
        if any(p.get("is_product") for p in evidence.get("products", []) or []):
            return False
        ps = evidence.get("product_search")
        if ps is not None:  # engine >= 0.1.1 records the search
            return bool(ps.get("not_measured"))
        # older evidence: product pages are looked for after the agent files; if those were cut short, so was the search
        return any(str(x.get("error") or "").startswith("non tenté") for x in evidence.get("agent_files", []) or [])
    if src.startswith("ua_"):
        tests = [t for t in evidence.get("ua_tests", []) or [] if t.get("page") == "accueil" and t.get("ua") == src[3:]]
        return not tests or not_measured(tests[0].get("status"), tests[0].get("error"))
    x = files.get(src)
    return x is not None and not_measured(x.get("status"), x.get("error"))


def unmeasured(evidence: dict, checks: dict[str, bool] | None = None, grid: Methodology | None = None) -> list[str]:
    """Controls that fail only because their evidence was never measured: a request not tried (time or request
    budget), a network error, a 429 or a 5xx gateway answer. Such a failure is not an absence: the score of an
    evidence with unmeasured controls is incomplete and should not be published as the store's score.
    A control that passes is always measured."""
    grid = grid or _load()
    checks = checks if checks is not None else evaluate(evidence, grid)
    files = {a.get("path"): a for a in evidence.get("agent_files", []) or []}
    if not files and (evidence.get("home") or {}).get("status") == 200:
        files = None  # agent files never collected at all
    out = []
    for key, ok in checks.items():
        if ok:
            continue
        srcs = CONTROL_SOURCES.get(key) or ([key] if key.startswith("ua_") else [])
        if files is None and any(s.startswith("/") for s in srcs):
            out.append(key)
            continue
        if any(_source_unmeasured(evidence, s, files or {}) for s in srcs):
            out.append(key)
    return out


def evaluate(evidence: dict, grid: Methodology | None = None) -> dict[str, bool]:
    """Pass or fail for each control of the grid."""
    grid = grid or _load()
    ucp = evidence.get("ucp") or {}
    caps = ucp.get("capabilities", [])
    named, blocked = robots_ai(evidence, grid.ai_robot_tokens)
    robots_ok = (evidence.get("robots") or {}).get("status") == 200
    home = evidence.get("home", {}) or {}
    ua = {t["ua"]: t.get("status") for t in evidence.get("ua_tests", []) if t.get("page") == "accueil"}
    prod = best_product(evidence)
    has_ld = bool(prod and prod.get("type"))
    rules = {
        "ucp": lambda: bool(ucp),
        "checkout": lambda: any(x.endswith("shopping.checkout") for x in caps),
        "payments": lambda: bool(ucp.get("payment_handlers")),
        "agent_api": lambda: bool(ucp.get("endpoints")) or present(evidence, "/api/mcp", "/.well-known/mcp.json", "/.well-known/mcp"),
        "a2a": lambda: present(evidence, "/.well-known/agent-card.json", "/.well-known/agent.json"),
        "acp": lambda: present(evidence, "/.well-known/acp.json"),
        "signatures": lambda: bool(ucp.get("signing_keys")) or present(evidence, "/.well-known/http-message-signatures-directory"),
        "llms": lambda: present(evidence, "/llms.txt"),
        "llms_full": lambda: present(evidence, "/llms-full.txt"),
        "agents_md": lambda: present(evidence, "/agents.md"),
        "webmcp": lambda: present(evidence, "(page) WebMCP"),
        "robots": lambda: robots_ok,
        "robots_ai": lambda: robots_ok and bool(named) and not blocked,
        "product_ld": lambda: has_ld,
        "price": lambda: has_ld and bool(prod.get("price")) and not prod.get("price_mismatch"),
        "stock": lambda: has_ld and bool(prod.get("availability")),
        "identifier": lambda: has_ld and any(prod.get(k) for k in ("gtin", "sku", "mpn")),
        "policies": lambda: has_ld and bool(prod.get("shippingDetails") or prod.get("hasMerchantReturnPolicy")),
        "reachable": lambda: home.get("status") == 200 and not home.get("challenge"),
        "robots_open": lambda: robots_ok and not blocked,
    }
    for u in grid.scored_user_agents:
        rules[f"ua_{u}"] = (lambda u=u: ua.get(u) == 200)
    out = {}
    for c in grid.controls:
        if c.key not in rules:
            raise KeyError(f"grid {grid.version} has a control the engine cannot evaluate: {c.key}")
        out[c.key] = rules[c.key]()
    return out


def details_of(evidence: dict, grid: Methodology | None = None) -> dict:
    """What the public store page shows next to the score (not scored itself)."""
    grid = grid or _load()
    ucp = evidence.get("ucp") or {}
    named, blocked = robots_ai(evidence, grid.ai_robot_tokens)
    ua = {t["ua"]: t.get("status") for t in evidence.get("ua_tests", []) if t.get("page") == "accueil"}
    prod = best_product(evidence)
    return {
        "platform": platform_of(evidence),
        "ucp_version": ucp.get("version"),
        "capabilities": ucp.get("capabilities", []),
        "payment_handlers": ucp.get("payment_handlers", []),
        "transports": ucp.get("transports", []),
        "mcp_endpoints": ucp.get("endpoints", []),
        "ai_bots_named": named,
        "ai_bots_blocked": blocked,
        "ua_status": {u: ua.get(u) for u in grid.scored_user_agents},
        "home_status": (evidence.get("home", {}) or {}).get("status"),
        "product": None if not prod else {
            k: prod.get(k) for k in ("price", "currency", "availability", "gtin", "sku", "mpn")
        } | {"shipping": bool(prod.get("shippingDetails")), "returns": bool(prod.get("hasMerchantReturnPolicy"))},
    }


@dataclass
class Score:
    total: int
    grade: str
    pillars: dict[str, int]
    checks: dict[str, bool]
    details: dict = field(default_factory=dict)
    methodology_version: str = ""
    engine_version: str = ENGINE_VERSION
    unmeasured: list = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """False when some failed control was never measured (see ``unmeasured``): the total is then a floor,
        not the store's score."""
        return not self.unmeasured

    def as_tuple(self):
        return self.total, self.pillars, self.checks, self.details

    def to_dict(self) -> dict:
        return {"score": self.total, "grade": self.grade, "pillars": self.pillars, "checks": self.checks,
                **self.details, "unmeasured": self.unmeasured, "complete": self.complete,
                "methodology_version": self.methodology_version, "engine_version": self.engine_version}


def score(evidence: dict, grid: Methodology | None = None) -> Score:
    grid = grid or _load()
    checks = evaluate(evidence, grid)
    weights = grid.checks
    pillars = Counter()
    for k, ok in checks.items():
        if ok:
            pillars[weights[k][0]] += weights[k][1]
    total = sum(pillars.values())
    return Score(total=total, grade=grid.grade(total), pillars={p: pillars.get(p, 0) for p in grid.pillar_max},
                 checks=checks, details=details_of(evidence, grid), methodology_version=grid.version,
                 unmeasured=unmeasured(evidence, checks, grid))


def score_tuple(evidence: dict, grid: Methodology | None = None):
    """Drop-in for build_data.score(): (total, pillars, checks, details)."""
    return score(evidence, grid).as_tuple()


def grade(total: int, grid: Methodology | None = None) -> str:
    return (grid or _load()).grade(total)
