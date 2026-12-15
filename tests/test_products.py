from acr_scanner.products import types_of


def test_types_of_normalizes_schema_org_type_forms():
    assert types_of({"@type": "Product"}) == ["Product"]
    assert types_of({"@type": "http://schema.org/Product"}) == ["Product"]
    assert types_of({"@type": "https://schema.org/Product"}) == ["Product"]
    assert types_of({"@type": "schema:Product"}) == ["Product"]


def test_types_of_normalizes_each_type_in_a_list():
    assert types_of({"@type": ["https://schema.org/Product", "schema:Offer"]}) == [
        "Product",
        "Offer",
    ]
