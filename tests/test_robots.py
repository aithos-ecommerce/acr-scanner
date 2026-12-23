import pytest

from acr_scanner.robots import parse_robots


@pytest.mark.parametrize("prefix", ["", "\ufeff"])
def test_first_group_blocks_gptbot(prefix):
    groups, _, _, _ = parse_robots(prefix + "User-agent: GPTBot\nDisallow: /\n")
    assert groups == [{"agents": ["GPTBot"], "rules": [("disallow", "/")]}]


def test_leading_bom_before_content_signal():
    _, _, signals, _ = parse_robots("\ufeff# Content-Signal: ai-train=no\n")
    assert signals == ["Content-Signal: ai-train=no"]


def test_bom_inside_rule_is_preserved():
    groups, _, _, _ = parse_robots("User-agent: GPTBot\nDisallow: /a\ufeffb\n")
    assert groups[0]["rules"] == [("disallow", "/a\ufeffb")]


def test_only_one_leading_bom_is_removed():
    groups, _, _, _ = parse_robots("\ufeff\ufeffUser-agent: GPTBot\nDisallow: /\n")
    assert groups == []
