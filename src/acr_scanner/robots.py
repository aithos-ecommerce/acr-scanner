"""robots.txt as written: groups of user agents and their allow/disallow rules."""
from __future__ import annotations

MAX_RULES_KEPT = 60  # rules stored per group in the evidence (the score reads the stored rules)


def parse_robots(text: str):
    """(groups, sitemaps, content signals, other directives). Groups: {"agents": [...], "rules": [(kind, path)]}."""
    text = text.lstrip("\ufeff")
    groups, cur, last_was_ua = [], None, False
    sitemaps, signals, other = [], [], []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if raw.strip().lower().startswith("# content-signal") or raw.lower().startswith("content-signal"):
            signals.append(raw.strip().lstrip("# ").strip())
        if not line or ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        kl = k.lower()
        if kl == "user-agent":
            if not last_was_ua or cur is None:
                cur = {"agents": [], "rules": []}
                groups.append(cur)
            cur["agents"].append(v)
            last_was_ua = True
            continue
        last_was_ua = False
        if kl in ("allow", "disallow") and cur is not None:
            cur["rules"].append((kl, v))
        elif kl == "sitemap":
            sitemaps.append(v)
        elif kl == "content-signal":
            signals.append(f"{k}: {v}")
        elif cur is not None:
            other.append(f"{k}: {v}")
            if kl == "crawl-delay":
                cur.setdefault("other", []).append(f"{k}: {v}")
    return groups, sitemaps, signals, other


def robots_evidence(text: str) -> dict:
    """The part of the robots.txt reading that the score needs, as the audits have always stored it."""
    groups, sitemaps, signals, _ = parse_robots(text)
    return {"groups": [{"agents": g["agents"], "rules": g["rules"][:MAX_RULES_KEPT], "n_rules": len(g["rules"])} for g in groups],
            "sitemaps": sitemaps, "content_signals": signals}
