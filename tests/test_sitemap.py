"""Sitemap sampling should be repeatable."""

from acr_scanner.products import sitemap_product_links
from fakesite import FakeSite, fetcher


def test_sitemap_sample_is_repeatable():
    root = "https://shop.example"
    urls = [f"{root}/products/{i}" for i in range(50)]
    xml = "<urlset>" + "".join(f"<url><loc>{url}</loc></url>" for url in urls) + "</urlset>"
    site = FakeSite({root + "/sitemap.xml": (200, {"Content-Type": "application/xml"}, xml)})

    first = sitemap_product_links(fetcher(site), [], root, "shop.example")
    second = sitemap_product_links(fetcher(site), [], root, "shop.example")

    assert first == second
    assert len(set(first)) == 10
    assert set(first) <= set(urls)
    assert set(first) - set(urls[:10])
