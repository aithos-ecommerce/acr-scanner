"""JSON-LD collection on recorded product pages, including legacy CDATA wrappers."""

import json

import pytest
from bs4 import BeautifulSoup

from acr_scanner.products import jsonld_blocks, product_summary
from fakesite import FakeSite, fetcher

URL = "https://mugs.example/products/blue-mug"
PRODUCT = {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": "Blue mug //<![CDATA[ //]]> /*<![CDATA[*/ /*]]>*/",
    "sku": "MUG-1",
    "offers": {
        "@type": "Offer",
        "price": "24.00",
        "priceCurrency": "USD",
        "availability": "https://schema.org/InStock",
    },
}

WRAPPERS = [
    ("", ""),
    ("//<![CDATA[", "//]]>"),
    ("/*<![CDATA[*/", "/*]]>*/"),
]


def recorded_product(raw, opening, closing):
    body = (
        "<html><head><title>Blue mug</title>"
        '<script type="application/ld+json">'
        f"\n  {opening}\n{raw}\n{closing}\n  "
        "</script></head><body>Blue mug</body></html>"
    )
    site = FakeSite({URL: (200, {"content-type": "text/html; charset=utf-8"}, body)})
    response = fetcher(site).get(URL)
    assert response["status"] == 200
    assert [call[0] for call in site.calls] == [URL]
    return response["text"]


@pytest.mark.parametrize("opening,closing", WRAPPERS, ids=["plain", "line-comments", "block-comments"])
def test_jsonld_product_with_cdata(opening, closing):
    page = recorded_product(json.dumps(PRODUCT), opening, closing)
    assert jsonld_blocks(BeautifulSoup(page, "html.parser")) == [PRODUCT]
    summary = product_summary(page, URL)
    assert summary["is_product"] is True
    assert summary["jsonld_types"] == ["Product"]
    assert summary["product"]["name"] == PRODUCT["name"]
    assert summary["product"]["sku"] == "MUG-1"
    assert summary["product"]["price"] == "24.00"
    assert summary["product"]["currency"] == "USD"
    assert summary["product"]["availability"] == "InStock"


@pytest.mark.parametrize("opening,closing", WRAPPERS, ids=["plain", "line-comments", "block-comments"])
@pytest.mark.parametrize("raw", [
    '{"@type":"Product","name":"Blue mug",}',
    "{'@type':'Product','name':'Blue mug'}",
], ids=["trailing-comma", "single-quotes"])
def test_jsonld_cdata_does_not_repair_invalid_json(raw, opening, closing):
    page = recorded_product(raw, opening, closing)
    blocks = jsonld_blocks(BeautifulSoup(page, "html.parser"))
    assert len(blocks) == 1
    assert "_unparsable" in blocks[0]
    summary = product_summary(page, URL)
    assert summary["is_product"] is False
    assert summary["jsonld_types"] == []
    assert "product" not in summary
