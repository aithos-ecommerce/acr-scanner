from acr_scanner.products import candidate_product_links, slug_like_links


HOME = """
<a href="https://mugs.example/products/blue-mug">valid</a>
<a href="https://shop.mugs.example/products/red-mug">subdomain</a>
<a href="https://notmugs.example/products/fake">look-alike</a>
"""


def test_candidate_product_links_rejects_look_alike_hosts():
    links = candidate_product_links(HOME, "https://mugs.example/", "mugs.example")
    assert links == [
        "https://mugs.example/products/blue-mug",
        "https://shop.mugs.example/products/red-mug",
    ]


def test_slug_like_links_rejects_look_alike_hosts():
    html = '<a href="https://notmugs.example/blue-handmade-ceramic-mug">fake</a>'
    assert slug_like_links(html, "https://mugs.example/", "mugs.example") == []
