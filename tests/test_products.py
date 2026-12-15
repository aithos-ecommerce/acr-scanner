from bs4 import BeautifulSoup

from acr_scanner.products import jsonld_blocks, types_of


def blocks_for(payload):
    html = f'<script type="application/ld+json">{payload}</script>'
    return jsonld_blocks(BeautifulSoup(html, "html.parser"))


def test_jsonld_blocks_follows_main_entity():
    blocks = blocks_for(
        '{"@type":"WebPage","mainEntity":{"@type":"Product","name":"Mug"}}'
    )
    assert any(block.get("@type") == "Product" for block in blocks)


def test_jsonld_blocks_does_not_follow_related_items():
    blocks = blocks_for(
        '{"@type":"WebPage","isRelatedTo":{"@type":"Product","name":"Mug"}}'
    )
    assert not any(block.get("@type") == "Product" for block in blocks)
