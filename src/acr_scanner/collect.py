"""Collect the evidence of the 25 controls on one store.

The evidence is a JSON object whose keys are a strict subset of the audit.json the index has written since
October 2026, so every past audit can be rescored by the same function. Collection order and rules follow the
audit pipeline (rescoring the index's stored audits gives its published scores exactly).
"""
from __future__ import annotations

import os
import re
import socket
from urllib.parse import urlparse


from . import agentfiles, platform, products
from .fetch import Fetcher, is_html, not_measured, now_iso
from .methodology import load as load_methodology
from .robots import parse_robots, robots_evidence
from .version import EVIDENCE_SCHEMA, __version__


def normalize_domain(domain: str) -> str:
    return re.sub(r"^(https?://)?", "", domain.strip(), flags=re.I).split("/")[0].split("?")[0].lower()


def fetch_home(f: Fetcher, d: str) -> dict:
    """GET the homepage as a browser: www. first (unless given), then the bare domain."""
    home = None
    for base in (f"https://www.{d}/" if not d.startswith("www.") else f"https://{d}/", f"https://{d}/"):
        home = f.get(base, label="accueil", scored=True)
        if home.get("status"):
            break
    return home


def home_evidence(f: Fetcher, home: dict) -> dict:
    base = home.get("final")
    return {"url": base, "status": home.get("status"), "challenge": f.log[-1].get("challenge"),
            "server": home.get("headers", {}).get("server", ""), "bytes": len(home.get("text", "")),
            "cookies": home.get("cookies", []), "error": home.get("error")}


def fetch_robots(f: Fetcher, root: str):
    rb = f.get(root + "/robots.txt", label="robots.txt", scored=True)
    text = rb.get("text", "") if rb.get("status") == 200 and not is_html(rb.get("text"), rb.get("ctype")) else ""
    ev = {"status": rb.get("status"), "bytes": len(text)}
    if text:
        ev.update(robots_evidence(text))
    return ev, text


def ua_tests_home(f: Fetcher, base: str, home_ev: dict, uas: list[str]) -> list[dict]:
    tests = [{"page": "accueil", "ua": "browser", "status": home_ev["status"], "challenge": home_ev["challenge"],
              "bytes": home_ev["bytes"], "server": home_ev["server"]}]
    for ua in uas:
        r = f.get(base, ua=ua, label=f"test UA {ua}", keep_body=True, session=False, max_bytes=400_000, scored=True)
        tests.append({"page": "accueil", "ua": ua, "status": r.get("status"), "challenge": f.log[-1].get("challenge"),
                      "bytes": f.log[-1].get("bytes"), "server": f.log[-1].get("server"), "error": r.get("error")})
    return tests


def fetch_agent_files(f: Fetcher, root: str, paths=agentfiles.AGENT_FILES, keep=None):
    """Agent files, each read like the audits read it. keep(path, text) receives the bodies worth keeping."""
    files, ucp_text = [], None
    for path, proto, means in paths:
        r = f.get(root + path, label=f"fichier agent {path}", scored=True)
        txt, ct, st = r.get("text", ""), r.get("ctype", ""), r.get("status")
        present, kind, preview, kept = agentfiles.read_agent_file(path, st, txt, ct)
        if kept:
            if keep:
                keep(path, txt[:200_000])
            if path == "/.well-known/ucp":
                ucp_text = txt[:200_000]
        files.append({"path": path, "protocol": proto, "means": means, "status": st, "ctype": ct[:60],
                      "present": present, "kind": kind, "preview": preview,
                      "challenge": f.log[-1].get("challenge"), "error": r.get("error")})
    return files, ucp_text


def find_products(f: Fetcher, home_text: str, base: str, root: str, host: str, sitemaps: list[str],
                  given=None, want=2, max_tries=8, stats: dict | None = None):
    """Product pages (up to ``want``). ``stats`` (optional dict) receives the search record kept in the evidence
    as ``product_search``: pages tried, and how many of those answers say nothing (not tried, error, 429, 5xx)."""
    n0 = len(f.log)
    cands = list(given or [])
    if not cands:
        cands = products.candidate_product_links(home_text, base, host)
    if len(cands) < 4:
        cands = products.sitemap_product_links(f, sitemaps, root, host) + cands
    if len(cands) < 2:
        cands += products.slug_like_links(home_text, base, host)
    found, tried = [], 0
    for u in cands:
        if len(found) >= want or tried >= max_tries:
            break
        tried += 1
        r = f.get(u, label="page produit ?", scored=True)
        if r.get("status") != 200:
            continue
        ps = products.product_summary(r.get("text", ""), r.get("final", u))
        if ps["is_product"]:
            ps["status"] = r.get("status")
            ps["_html"] = r.get("text", "")
            found.append(ps)
    if stats is not None:
        logs = f.log[n0:]
        stats.update(candidates=len(cands), tried=tried, found=len(found),
                     not_measured=sum(1 for x in logs if not_measured(x.get("status"), x.get("error"))))
    return found


def platform_blob(home: dict, prods: list[dict]) -> str:
    return "\n".join([home.get("text", ""), "\n".join(f"{k}: {v}" for k, v in home.get("headers", {}).items()
                                                      if not k.lower().startswith("content-security-policy")),
                      " ".join(home.get("cookies", []))] + [p.get("_html", "") for p in prods])


def scan(domain: str, *, origin: str = "", fetcher: Fetcher | None = None, product_urls=None, raw_dir=None,
         measured_from: str = "", **fetch_options) -> dict:
    """Collect the evidence for one store. Returns the evidence dict (JSON-serialisable).

    origin: free label of where the scan ran (country code such as "us" or "fr").
    raw_dir: optional folder where the bodies read are kept (home.html, robots.txt, agent files, product pages).
    fetch_options: passed to Fetcher (min_pause, max_pause, timeout, budget, max_requests, honest_ua, guard).
    """
    grid = load_methodology()
    d = normalize_domain(domain)
    f = fetcher or Fetcher(site=d, **fetch_options)
    if not f.site:
        f.site = d

    def keep(name, text):
        if raw_dir:
            os.makedirs(raw_dir, exist_ok=True)
            with open(os.path.join(raw_dir, name), "w", encoding="utf-8") as fh:
                fh.write(text)

    E = {"evidence_schema": EVIDENCE_SCHEMA, "engine": "acr-scanner", "engine_version": __version__,
         "methodology_version": grid.version, "domain": d, "started": now_iso(),
         "origin_country": (origin or "").upper(), "measured_from": measured_from or (origin or ""),
         "host": socket.gethostname()}

    # 1. homepage
    home = fetch_home(f, d)
    if not home.get("status"):
        f.dead = True
        E["unreachable"] = home.get("error", "")
    base = home.get("final") or f"https://{d}/"
    host = urlparse(base).netloc
    root = f"{urlparse(base).scheme}://{host}"
    E["home"] = home_evidence(f, {**home, "final": base})
    keep("home.html", home.get("text", ""))

    # 2. robots.txt
    E["robots"], robots_text = fetch_robots(f, root)
    keep("robots.txt", robots_text or f"# HTTP {E['robots']['status']}")

    # 3. homepage user-agent tests (the five scored agents)
    E["ua_tests"] = ua_tests_home(f, base, E["home"], grid.scored_user_agents)

    # 4. agent files and protocols
    E["agent_files"], ucp_text = fetch_agent_files(f, root, keep=lambda p, t: keep("agentfile" + p.replace("/", "_"), t))
    home_ok = home.get("status") == 200 and not E["home"].get("challenge")
    w = agentfiles.webmcp_entry(home.get("text", "") if home_ok else "")
    if w:
        E["agent_files"].append(w)
    E["ucp"] = agentfiles.ucp_details(ucp_text)

    # 5. product pages
    sitemaps = parse_robots(robots_text)[1] if robots_text else []
    E["product_search"] = {}
    prods = find_products(f, home.get("text", ""), base, root, host, sitemaps, given=product_urls,
                          stats=E["product_search"])
    for i, p in enumerate(prods, 1):
        keep(f"product{i}.html", p.get("_html", ""))
    E["products"] = [{k: v for k, v in p.items() if k != "_html"} for p in prods]

    # 6. platform (only the e-commerce platform rows of the fingerprint table)
    E["platform"] = platform.detect(platform_blob(home, prods))

    E["finished"] = now_iso()
    E["requests"] = f.made
    E["request_log"] = [{k: r.get(k) for k in ("t", "url", "ua", "label", "status", "ms", "error", "challenge", "redirects")}
                        for r in f.log]
    return E


def looks_like_store(evidence: dict) -> tuple[bool, str]:
    """Is this a shop? Product data, a recognised commerce platform, or product pages found."""
    if any(p.get("is_product") for p in evidence.get("products", [])):
        return True, "product pages found"
    if (evidence.get("ucp") or {}).get("capabilities"):
        return True, "UCP profile"
    plats = evidence.get("platform") or (evidence.get("verdicts") or {}).get("platform") or []
    if platform.is_commerce_platform(plats):
        return True, "commerce platform: " + ", ".join(plats)
    return False, "no product page, no commerce platform"
