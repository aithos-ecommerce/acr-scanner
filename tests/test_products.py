from bs4 import BeautifulSoup

from acr_scanner.products import microdata_items, product_summary, types_of


def items_for(body):
    return microdata_items(BeautifulSoup(body, "html.parser"))


def test_microdata_product_reads_offer_and_nested_brand():
    items = items_for(
        '<div itemscope itemtype="https://schema.org/Product">'
        '<span itemprop="name">Blue mug</span>'
        '<span itemprop="brand" itemscope itemtype="https://schema.org/Brand">'
        '<span itemprop="name">Mugs Inc.</span></span>'
        '<div itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
        '<meta itemprop="price" content="24.00"><meta itemprop="priceCurrency" content="USD">'
        '</div></div>'
    )
    assert items[0]["@type"] == "Product"
    assert items[0]["name"] == "Blue mug"
    assert items[0]["brand"] == {"@type": "Brand", "name": "Mugs Inc."}
    assert items[0]["offers"] == {"@type": "Offer", "price": "24.00", "priceCurrency": "USD"}


def test_microdata_product_keeps_repeated_properties_as_a_list():
    items = items_for(
        '<div itemscope itemtype="https://schema.org/Product">'
        '<span itemprop="name">Blue mug</span><span itemprop="category">Kitchen</span>'
        '<span itemprop="category">Ceramics</span></div>'
    )
    assert items[0]["category"] == ["Kitchen", "Ceramics"]


def test_microdata_items_ignores_nested_items_as_top_level_items():
    items = items_for(
        '<div itemscope itemtype="https://schema.org/Product">'
        '<span itemprop="name">Blue mug</span>'
        '<div itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
        '<span itemprop="price">12.00</span></div></div>'
    )
    assert len(items) == 1
    assert items[0]["name"] == "Blue mug"


def test_microdata_items_returns_empty_for_pages_without_itemscope():
    assert items_for("<p>Not a product page</p>") == []


def test_product_summary_returns_false_for_non_product_microdata():
    html = (
        '<ol itemscope itemtype="https://schema.org/BreadcrumbList">'
        '<li itemprop="itemListElement" itemscope itemtype="https://schema.org/ListItem">'
        '<span itemprop="name">Home</span></li></ol>'
    )
    summary = product_summary(html, "https://example.com/breadcrumbs")
    assert summary["is_product"] is False


def test_types_of_normalizes_schema_prefixes_in_lists_only():
    values = ["Product", "http://schema.org/Thing", "https://schema.org/ProductGroup", "schema:IndividualProduct",
              "https://example.org/Product", "https://schema.org.example/Product", "other:Product"]
    assert types_of({"@type": values}) == ["Product", "Thing", "ProductGroup", "IndividualProduct",
                                           "https://example.org/Product", "https://schema.org.example/Product", "other:Product"]
    assert values[1] == "http://schema.org/Thing"
    assert types_of({"@type": "https://example.org/Product"}) == ["https://example.org/Product"]
    assert types_of({"@type": "Product"}) == ["Product"]
    assert types_of({}) == []
