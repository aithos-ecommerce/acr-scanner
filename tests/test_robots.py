from acr_scanner.robots import parse_robots


def test_parse_robots_ignores_a_leading_utf8_bom():
    groups, _, _, _ = parse_robots("\ufeffUser-agent: GPTBot\nDisallow: /private")
    assert groups == [{"agents": ["GPTBot"], "rules": [("disallow", "/private")]}]
