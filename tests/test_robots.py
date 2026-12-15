from acr_scanner.score import robots_ai


def evidence(rules):
    return {"robots": {"groups": [{"agents": ["GPTBot"], "rules": rules}]}}


def test_robots_ai_treats_disallow_wildcard_as_whole_site():
    assert robots_ai(evidence([("disallow", "/*")]), tokens=["gptbot"]) == (["GPTBot"], ["GPTBot"])


def test_robots_ai_treats_allow_wildcard_as_whole_site():
    assert robots_ai(evidence([("disallow", "/*"), ("allow", "/*")]), tokens=["gptbot"]) == (["GPTBot"], [])
