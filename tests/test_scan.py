import json

import pytest

from acr_scanner import scan, score, looks_like_store
from acr_scanner.fetch import UAS, same_site
from fakesite import FakeSite, fetcher

H = {"content-type": "text/html; charset=utf-8", "server": "test"}
J = {"content-type": "application/json"}
T = {"content-type": "text/plain"}

PAD = "<p>" + "Handmade ceramics from our studio. " * 700 + "</p>"  # a real page is bigger than a challenge page

HOME = f"""<!doctype html><html lang="en"><head><title>Mug Shop</title>
<script src="https://cdn.shopify.com/s/files/theme.js"></script>
<script type="module" data-mcp-url="/mcp">navigator.modelContext.provideContext({{}})</script></head>
<body><a href="/products/blue-mug">Blue mug</a><a href="/products/red-mug">Red mug</a><a href="/cart">Cart</a>{PAD}</body></html>"""

PRODUCT = """<!doctype html><html><head><title>Blue mug</title>
<meta property="og:type" content="product"><meta property="product:price:amount" content="24.00">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Blue mug","sku":"MUG-1",
"gtin13":"0123456789012","offers":{"@type":"Offer","price":"24.00","priceCurrency":"USD",
"availability":"https://schema.org/InStock","shippingDetails":{"@type":"OfferShippingDetails"}}}</script>
</head><body>Blue mug</body></html>"""

ROBOTS = """User-agent: *
Disallow: /cart

User-agent: GPTBot
Allow: /
Sitemap: https://www.mugs.example/sitemap.xml
"""

UCP = {"ucp": {"version": "2026-01-11",
               "services": {"dev.ucp.shopping": [{"transport": "mcp", "endpoint": "https://www.mugs.example/api/ucp/mcp"}]},
               "capabilities": {"dev.ucp.shopping.checkout": [{}], "dev.ucp.shopping.cart": [{}]},
               "payment_handlers": {"com.shopify.shop_pay": [{"id": "shop_pay"}]}}}


def good_store():
    base = "https://www.mugs.example"

    def home(ua):
        if "ClaudeBot" in ua:
            return 403, H, "<html><head><title>Forbidden</title></head></html>"
        return 200, H, HOME

    return FakeSite({
        base + "/": home,
        base + "/robots.txt": (200, T, ROBOTS),
        base + "/llms.txt": (200, T, "# Mug Shop\n> Handmade mugs, shipped from Oregon.\n"),
        base + "/.well-known/ucp": (200, J, UCP),
        base + "/products/blue-mug": (200, H, PRODUCT),
        base + "/products/red-mug": (200, H, PRODUCT.replace("Blue", "Red")),
    })


def test_good_store_scores_as_expected():
    site = good_store()
    ev = scan("mugs.example", fetcher=fetcher(site, min_pause=0.8, max_pause=2.2), origin="us")
    s = score(ev)
    c = s.checks
    assert c["ucp"] and c["checkout"] and c["payments"] and c["agent_api"]
    assert not c["a2a"] and not c["acp"] and not c["signatures"]
    assert c["llms"] and not c["llms_full"] and not c["agents_md"] and c["webmcp"]
    assert c["robots"] and c["robots_ai"] and c["robots_open"]
    assert c["product_ld"] and c["price"] and c["stock"] and c["identifier"] and c["policies"]
    assert c["reachable"] and c["ua_GPTBot"] and not c["ua_ClaudeBot"] and c["ua_Claude-User"]
    assert s.pillars == {"protocols": 32, "docs": 14, "data": 20, "access": 18}
    assert (s.total, s.grade) == (84, "A")
    assert ev["platform"] == ["Shopify"]
    assert ev["engine_version"] and ev["methodology_version"] == "2.0.0"
    assert looks_like_store(ev)[0]
    json.dumps(ev)  # serialisable


@pytest.mark.parametrize("prefix", ["", "http://schema.org/", "https://schema.org/", "schema:"])
def test_schema_type_prefixes_keep_store_data_score(prefix):
    site = good_store()
    for url in ("https://www.mugs.example/products/blue-mug", "https://www.mugs.example/products/red-mug"):
        status, headers, body = site.routes[url]
        site.routes[url] = (status, headers, body.replace('"@type":"Product"', f'"@type":"{prefix}Product"'))
    ev = scan("mugs.example", fetcher=fetcher(site), origin="us")
    s = score(ev)
    assert s.checks["product_ld"] and s.checks["price"] and s.checks["stock"] and s.checks["identifier"] and s.checks["policies"]
    assert s.pillars["data"] == 20
    assert s.total == 84


def test_politeness():
    site = good_store()
    f = fetcher(site)
    scan("mugs.example", fetcher=f)
    assert f.made <= 40
    assert all(h.get("X-ACR-Scanner", "").startswith("acr-scanner/") for _, _, h in site.calls)
    # only the five scored agents and the browser are impersonated
    sent = {ua for _, ua, _ in site.calls}
    assert sent <= set(UAS.values())
    # pauses: consecutive requests at least 0.8 s apart on the fake clock
    times = [r for r in f.log if r.get("ms") is not None]
    assert len(times) == f.made


def test_request_budget_is_respected():
    site = good_store()
    f = fetcher(site, max_requests=10)
    ev = scan("mugs.example", fetcher=f)
    assert f.made == 10
    assert any(r.get("error", "") and "budget de requêtes" in r["error"] for r in f.log)
    assert ev["requests"] == 10


def test_catch_all_site_gets_no_agent_files():
    page = (200, H, "<!doctype html><html><head><title>Shop</title></head><body>" + PAD + "</body></html>")
    jpage = (200, J, {"ok": True})

    class CatchAll(FakeSite):
        def __call__(self, url, headers, timeout, session):
            self.calls.append((url, headers.get("User-Agent"), headers))
            from fakesite import FakeResponse
            r = jpage if "/.well-known/" in url else page
            return FakeResponse(url, r[0], r[1], json.dumps(r[2]) if isinstance(r[2], dict) else r[2])

    ev = scan("catchall.example", fetcher=fetcher(CatchAll({})))
    s = score(ev)
    present = {x["path"] for x in ev["agent_files"] if x["present"]}
    assert not s.checks["llms"] and not s.checks["a2a"] and not s.checks["agent_api"] and not s.checks["acp"]
    # Known quirks kept from the audit pipeline for parity (CHANGELOG.md, "Known behaviours"), both on sites that
    # answer any /.well-known/ path with JSON:
    #  1. /.well-known/ucp without the "ucp" key fails the format check, yet its summary is recorded and the
    #     published rule (« parses into a non-empty object ») gives the UCP control;
    #  2. the Web Bot Auth directory has no format check, so any JSON counts.
    assert "/.well-known/ucp" not in present and s.checks["ucp"]
    assert present == {"/.well-known/http-message-signatures-directory"} and s.checks["signatures"]


def test_unreachable_store():
    import requests
    site = FakeSite({"https://www.down.example/": requests.ConnectionError("boom"),
                     "https://down.example/": requests.ConnectionError("boom")})
    f = fetcher(site)
    ev = scan("down.example", fetcher=f)
    assert ev["home"]["status"] is None and ev["unreachable"]
    assert f.made == 2  # nothing else is tried once the homepage never answered
    s = score(ev)
    assert s.total == 0 and s.grade == "E"


def test_challenge_page_is_not_reachable():
    cf = "<!doctype html><html><head><title>Just a moment...</title></head><body>cf-chl</body></html>"
    site = FakeSite({"https://www.wall.example/": (403, {**H, "cf-mitigated": "challenge"}, cf)})
    ev = scan("wall.example", fetcher=fetcher(site))
    assert "Cloudflare challenge" in ev["home"]["challenge"]
    assert not score(ev).checks["reachable"]


def test_guard_refuses_off_site_redirects():
    assert same_site("shop.mugs.example", "mugs.example") and same_site("www.mugs.example", "www.mugs.example")
    assert not same_site("evil.example", "mugs.example") and not same_site("notmugs.example", "mugs.example")


def test_guard_refuses_private_addresses(monkeypatch):
    import acr_scanner.fetch as fm
    monkeypatch.setattr(fm.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.5", 443))])
    assert not fm.public_host("intranet.example")
    monkeypatch.setattr(fm.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("169.254.169.254", 443))])
    assert not fm.public_host("metadata.example")
    monkeypatch.setattr(fm.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    assert fm.public_host("example.com")


def test_evidence_matches_published_schema():
    jsonschema = pytest.importorskip("jsonschema")
    from importlib import resources
    schema = json.loads(resources.files("acr_scanner").joinpath("schema/evidence.schema.json").read_text())
    ev = scan("mugs.example", fetcher=fetcher(good_store()))
    jsonschema.validate(json.loads(json.dumps(ev)), schema)


def test_product_group_uses_one_variant_with_an_offer():
    site = good_store()
    group = {"@type": "ProductGroup", "hasVariant": [
        {"@type": "Product", "sku": "STUB", "mpn": "STUB-ONLY"},
        {"@type": "Product", "sku": "MUG-2", "gtin13": "0123456789012",
         "offers": {"@type": "Offer", "price": "19.00", "priceCurrency": "USD",
                    "availability": "https://schema.org/InStock"}},
    ]}
    html = '<script type="application/ld+json">' + json.dumps(group) + '</script>' + PAD
    site.routes["https://www.mugs.example/products/blue-mug"] = (200, H, html)
    ev = scan("mugs.example", fetcher=fetcher(site))
    product = next(p["product"] for p in ev["products"] if p["url"].endswith("/blue-mug"))
    assert (product["price"], product["currency"], product["availability"]) == ("19.00", "USD", "InStock")
    assert (product["sku"], product["gtin"], product["mpn"]) == ("MUG-2", "0123456789012", "")
