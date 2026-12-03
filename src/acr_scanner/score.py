"""Score = a pure function of the evidence.

No network, no clock, no randomness: the same evidence and the same grid always give the same result.
The grid (weights, pillars, grade thresholds) comes from ``acr_scanner.methodology``; this module holds
only the rule that decides, from the evidence, whether each control passes.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .methodology import Methodology, load as _load
from .version import __version__ as ENGINE_VERSION


def present(evidence: dict, *paths: str) -> bool:
    files = {a["path"]: a for a in evidence.get("agent_files", [])}
    return any(files.get(p, {}).get("present") for p in paths)


def robots_ai(evidence: dict, tokens: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(AI bots named in robots.txt, AI bots, or '*', disallowed from the whole site)."""
    tokens = tokens if tokens is not None else _load().ai_robot_tokens
    named, blocked = set(), set()
    for g in (evidence.get("robots") or {}).get("groups", []) or []:
        rules = [tuple(r) for r in g.get("rules", [])]
        full_block = ("disallow", "/") in rules and ("allow", "/") not in rules
        for a in g.get("agents", []):
            al = a.lower()
            if al in tokens:
                named.add(a)
                if full_block:
                    blocked.add(a)
            elif al == "*" and full_block:
                blocked.add("*")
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

    def as_tuple(self):
        return self.total, self.pillars, self.checks, self.details

    def to_dict(self) -> dict:
        return {"score": self.total, "grade": self.grade, "pillars": self.pillars, "checks": self.checks,
                **self.details, "methodology_version": self.methodology_version, "engine_version": self.engine_version}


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
                 checks=checks, details=details_of(evidence, grid), methodology_version=grid.version)


def score_tuple(evidence: dict, grid: Methodology | None = None):
    """Drop-in for build_data.score(): (total, pillars, checks, details)."""
    return score(evidence, grid).as_tuple()


def grade(total: int, grid: Methodology | None = None) -> str:
    return (grid or _load()).grade(total)
