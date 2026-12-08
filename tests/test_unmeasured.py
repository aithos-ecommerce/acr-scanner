"""Engine 0.1.1: a request not tried, failed, rate-limited (429) or answered by a 5xx gateway never counts as an absence."""
import copy
import json
from pathlib import Path

from acr_scanner import scan, score
from acr_scanner.fetch import NOT_TRIED_BUDGET
from fakesite import FakeSite, fetcher
from test_scan import H, J, T, HOME, PRODUCT, ROBOTS, UCP, good_store


def test_complete_store_has_nothing_unmeasured():
    s = score(scan("mugs.example", fetcher=fetcher(good_store())))
    assert s.complete and s.unmeasured == []
    assert s.to_dict()["complete"] is True


def test_time_budget_never_cuts_scored_requests():
    """The 2026-12-05 failure: a 26 s budget used up by the homepage tests left UCP and product pages « non tenté »."""
    site = good_store()
    f = fetcher(site, budget=0.001)  # spent after the first request
    ev = scan("mugs.example", fetcher=f)
    s = score(ev)
    assert s.checks["ucp"] and s.checks["product_ld"] and s.total == 84
    assert s.complete
    assert ev["product_search"]["found"] == 2 and ev["product_search"]["not_measured"] == 0


def test_429_is_retried_once_then_unmeasured():
    base = "https://www.mugs.example"
    calls = {"n": 0}

    def limited(ua):
        calls["n"] += 1
        return 429, {**J, "Retry-After": "3"}, {"error": "slow down"}

    routes = dict(good_store().routes)
    routes[base + "/.well-known/ucp"] = limited
    f = fetcher(FakeSite(routes))
    ev = scan("mugs.example", fetcher=f)
    assert calls["n"] == 2  # one retry
    s = score(ev)
    assert not s.checks["ucp"]
    assert {"ucp", "checkout", "payments", "signatures"} <= set(s.unmeasured)
    assert "agent_api" not in s.unmeasured or not s.checks["agent_api"]
    assert not s.complete


def test_429_then_answer_is_measured():
    base = "https://www.mugs.example"
    state = {"n": 0}

    def flaky(ua):
        state["n"] += 1
        return (429, J, {}) if state["n"] == 1 else (200, J, UCP)

    routes = dict(good_store().routes)
    routes[base + "/.well-known/ucp"] = flaky
    s = score(scan("mugs.example", fetcher=fetcher(FakeSite(routes))))
    assert s.checks["ucp"] and s.complete


def test_genuine_404_is_an_absence():
    routes = {k: v for k, v in good_store().routes.items() if not k.endswith("/.well-known/ucp")}
    s = score(scan("mugs.example", fetcher=fetcher(FakeSite(routes))))
    assert not s.checks["ucp"] and "ucp" not in s.unmeasured


def test_network_error_on_product_pages_is_unmeasured():
    import requests
    routes = dict(good_store().routes)
    for u in list(routes):
        if "/products/" in u:
            routes[u] = requests.ConnectionError("reset")
    ev = scan("mugs.example", fetcher=fetcher(FakeSite(routes)))
    s = score(ev)
    assert not s.checks["product_ld"]
    assert {"product_ld", "price", "stock", "identifier", "policies"} <= set(s.unmeasured)


def test_store_without_products_is_measured():
    routes = {k: v for k, v in good_store().routes.items() if "/products/" not in k}
    s = score(scan("mugs.example", fetcher=fetcher(FakeSite(routes))))
    assert not s.checks["product_ld"] and "product_ld" not in s.unmeasured


def test_legacy_evidence_cut_by_the_time_budget():
    """An audit stored before 0.1.1 (no product_search): agent files « non tenté » flag UCP and product data."""
    ev = scan("mugs.example", fetcher=fetcher(good_store()))
    old = copy.deepcopy(ev)
    old.pop("product_search")
    old["products"] = []
    old["ucp"] = {}
    for x in old["agent_files"]:
        x.update(status=None, present=False, error=NOT_TRIED_BUDGET)
    s = score(old)
    assert s.total < score(ev).total
    assert {"ucp", "checkout", "payments", "llms", "product_ld", "price"} <= set(s.unmeasured)
    # the total itself is unchanged by the rule (parity with the published scores)
    assert s.as_tuple()[0] == s.total


def test_ua_not_tried_is_unmeasured():
    ev = scan("mugs.example", fetcher=fetcher(good_store()))
    for t in ev["ua_tests"]:
        if t["ua"] == "Perplexity-User":
            t.update(status=None, error=NOT_TRIED_BUDGET)
    s = score(ev)
    assert not s.checks["ua_Perplexity-User"] and "ua_Perplexity-User" in s.unmeasured
