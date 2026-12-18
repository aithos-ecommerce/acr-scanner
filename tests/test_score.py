import copy
import json
import pathlib

import pytest

from acr_scanner import grade, methodology, score, score_tuple

FIX = pathlib.Path(__file__).parent / "fixtures"


def minimal(**over):
    ev = {"domain": "x.example", "home": {"status": 200, "challenge": []}, "robots": {"status": 404},
          "agent_files": [], "ua_tests": [], "products": [], "ucp": {}}
    ev.update(over)
    return ev


def test_grid_adds_up():
    g = methodology()
    assert sum(c.points for c in g.controls) == 100
    assert len(g.controls) == 25
    assert g.pillar_max == {"protocols": 40, "docs": 20, "data": 20, "access": 20}


@pytest.mark.parametrize("total,g", [(100, "A"), (80, "A"), (79, "B"), (60, "B"), (59, "C"), (40, "C"),
                                     (39, "D"), (20, "D"), (19, "E"), (0, "E")])
def test_grades(total, g):
    assert grade(total) == g


def test_published_scoring_json_is_derived_from_the_grid():
    """scoring.json (CC BY 4.0, published with the dataset) must equal what the engine exports."""
    published = json.loads((FIX / "scoring.json").read_text(encoding="utf-8"))
    assert methodology().scoring_json() == published


def test_reachable_only_counts_without_challenge():
    assert score(minimal()).checks["reachable"]
    assert not score(minimal(home={"status": 200, "challenge": ["Cloudflare challenge"]})).checks["reachable"]
    assert not score(minimal(home={"status": 403, "challenge": []})).checks["reachable"]


def test_robots_rules():
    groups = [{"agents": ["GPTBot"], "rules": [["disallow", "/"]]}, {"agents": ["*"], "rules": [["disallow", "/cart"]]}]
    s = score(minimal(robots={"status": 200, "groups": groups}))
    assert s.checks["robots"] and not s.checks["robots_ai"] and not s.checks["robots_open"]
    assert s.details["ai_bots_blocked"] == ["GPTBot"]
    groups = [{"agents": ["ClaudeBot"], "rules": [["allow", "/"]]}]
    s = score(minimal(robots={"status": 200, "groups": groups}))
    assert s.checks["robots_ai"] and s.checks["robots_open"]
    groups = [{"agents": ["*"], "rules": [["disallow", "/"], ["allow", "/"]]}]  # allow / cancels the full block
    assert score(minimal(robots={"status": 200, "groups": groups})).checks["robots_open"]


def test_robots_combines_groups_per_agent():
    groups = [{"agents": ["GPTBot"], "rules": [["disallow", "/"]]}, {"agents": ["GPTBot"], "rules": [["allow", "/"]]}]
    s = score(minimal(robots={"status": 200, "groups": groups}))
    assert s.checks["robots_ai"] and s.checks["robots_open"]
    assert s.details["ai_bots_named"] == ["GPTBot"] and s.details["ai_bots_blocked"] == []

    groups = [{"agents": ["GPTBot"], "rules": [["disallow", "/"]]}, {"agents": ["gptbot"], "rules": [["allow", "/"]]}]
    s = score(minimal(robots={"status": 200, "groups": groups}))
    assert s.checks["robots_ai"] and s.checks["robots_open"]
    assert s.details["ai_bots_named"] == ["GPTBot"] and s.details["ai_bots_blocked"] == []

    groups = [{"agents": ["*"], "rules": [["disallow", "/"]]}, {"agents": ["*"], "rules": [["allow", "/"]]}]
    s = score(minimal(robots={"status": 200, "groups": groups}))
    assert s.checks["robots_open"] and s.details["ai_bots_blocked"] == []

    groups = [{"agents": ["GPTBot"], "rules": [["disallow", "/"]]},
              {"agents": ["gptbot"], "rules": [["disallow", "/cart"]]}]
    s = score(minimal(robots={"status": 200, "groups": groups}))
    assert not s.checks["robots_ai"] and not s.checks["robots_open"]
    assert s.details["ai_bots_blocked"] == ["GPTBot"]

    groups = [{"agents": ["GPTBot", "ClaudeBot"], "rules": [["disallow", "/"]]},
              {"agents": ["gptbot"], "rules": [["allow", "/"]]}]
    s = score(minimal(robots={"status": 200, "groups": groups}))
    assert not s.checks["robots_ai"] and not s.checks["robots_open"]
    assert s.details["ai_bots_named"] == ["ClaudeBot", "GPTBot"]
    assert s.details["ai_bots_blocked"] == ["ClaudeBot"]


def test_best_product_page_is_measured():
    p1 = {"is_product": True, "product": {"type": ["Product"], "price": "10"}}
    p2 = {"is_product": True, "product": {"type": ["Product"], "price": "10", "availability": "InStock", "sku": "A",
                                          "hasMerchantReturnPolicy": True}}
    s = score(minimal(products=[p1, p2]))
    assert s.checks["stock"] and s.checks["identifier"] and s.checks["policies"]
    p3 = {"is_product": True, "product": {"type": ["Product"], "price": "10", "price_mismatch": True}}
    assert not score(minimal(products=[p3])).checks["price"]


def test_only_homepage_ua_tests_count():
    tests = [{"page": "produit", "ua": "GPTBot", "status": 200}, {"page": "accueil", "ua": "GPTBot", "status": 403}]
    assert not score(minimal(ua_tests=tests)).checks["ua_GPTBot"]


def test_platform_from_old_and_new_evidence():
    assert score(minimal(verdicts={"platform": ["Shopify"]})).details["platform"] == "Shopify"
    assert score(minimal(platform=["BigCommerce"])).details["platform"] == "BigCommerce"
    assert score(minimal()).details["platform"] is None


def test_score_is_pure():
    ev = minimal(ucp={"capabilities": ["dev.ucp.shopping.checkout"], "payment_handlers": ["x"]})
    before = copy.deepcopy(ev)
    a, b = score_tuple(ev), score_tuple(ev)
    assert a == b and ev == before


def test_versions_recorded():
    s = score(minimal())
    assert s.methodology_version == "2.0.0" and s.engine_version
    assert s.to_dict()["methodology_version"] == "2.0.0"
