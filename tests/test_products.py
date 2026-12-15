from bs4 import BeautifulSoup

from acr_scanner.products import jsonld_blocks


def blocks_for(raw):
    html = f'<script type="application/ld+json">{raw}</script>'
    return jsonld_blocks(BeautifulSoup(html, "html.parser"))


def test_jsonld_blocks_unwraps_line_comment_cdata():
    assert blocks_for('//<[CDATA[{"@type":"Product"}//]]>') == [{"@type": "Product"}]


def test_jsonld_blocks_unwraps_block_comment_cdata():
    assert blocks_for('/*<[CDATA[*/{"@type":"Product"}/*]]>*/') == [{"@type": "Product"}]


def test_jsonld_blocks_keeps_invalid_json_invalid():
    assert blocks_for('//<[CDATA[{"@type":}]//]]>')[0]["_unparsable"]
