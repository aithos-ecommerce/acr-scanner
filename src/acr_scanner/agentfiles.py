"""Files and endpoints a store publishes for AI agents, and how to tell a real one from a catch-all page."""
from __future__ import annotations

import json
import re

# path, protocol, what it means — the files the score reads, in the order they are fetched
AGENT_FILES = [
    ("/llms.txt", "llms.txt", "résumé du site pour les LLM"),
    ("/llms-full.txt", "llms.txt", "version longue de llms.txt"),
    ("/agents.md", "agents.md", "instructions pour agents de code et d'achat"),
    ("/.well-known/ucp", "UCP (Google, Universal Commerce Protocol)", "profil marchand : services, panier, checkout, paiement"),
    ("/.well-known/agent-card.json", "A2A (Agent2Agent)", "carte d'agent du marchand"),
    ("/.well-known/agent.json", "A2A (ancienne version)", "carte d'agent du marchand"),
    ("/.well-known/mcp.json", "MCP", "découverte d'un serveur MCP"),
    ("/.well-known/mcp", "MCP", "découverte d'un serveur MCP"),
    ("/api/mcp", "MCP", "serveur MCP du catalogue"),
    ("/.well-known/acp.json", "ACP (OpenAI / Stripe), sonde", "pas de fichier standard : une réponse serait un indice"),
    ("/.well-known/http-message-signatures-directory", "Web Bot Auth", "clés de signature (côté agent, rare chez un marchand)"),
]
SCORED_PATHS = [p for p, _, _ in AGENT_FILES]


def valid_agent_file(path, text, ctype=""):
    """A file only counts when it looks like its protocol (catch-all pages and platform webservices do not)."""
    t = (text or "").strip()
    try:
        j = json.loads(t) if t[:1] in "{[" else None
    except Exception:
        j = None
    if path == "/.well-known/ucp":
        return isinstance(j, dict) and isinstance(j.get("ucp"), dict)
    if path in ("/.well-known/agent-card.json", "/.well-known/agent.json"):
        return isinstance(j, dict) and "name" in j and any(k in j for k in ("skills", "capabilities", "url", "protocolVersion"))
    if path in ("/.well-known/mcp.json", "/.well-known/mcp"):
        return isinstance(j, dict) and any(k in j for k in ("mcpServers", "servers", "mcp", "endpoint", "transport", "serverInfo"))
    if path == "/.well-known/ai-plugin.json":
        return isinstance(j, dict) and ("name_for_model" in j or "schema_version" in j)
    if path == "/.well-known/tdmrep.json":
        return isinstance(j, list) and any(isinstance(x, dict) and "tdm-reservation" in x for x in j)
    if path == "/.well-known/acp.json":
        return isinstance(j, dict) and any("acp" in k.lower() or "checkout" in k.lower() for k in j)
    if path == "/api/mcp":
        return bool(re.search(r"mcp|jsonrpc|json-rpc", t, re.I)) or "json" in (ctype or "")
    return True


def read_agent_file(path, status, text, ctype):
    """(present, kind, preview, keep_body) for one fetched agent file, as the audits decide it.

    keep_body is True when the body parsed: the audits keep it in raw/ even when it then fails the format check.
    """
    present, kind, preview, keep = False, "", "", False
    if status == 200 and text and not _is_html(text, ctype):
        if path.endswith(".json") or "/.well-known/" in path or path == "/api/mcp":
            try:
                j = json.loads(text)
                present, kind = True, "json"
                preview = json.dumps(j, ensure_ascii=False)[:600]
            except Exception:
                present, kind, preview = False, "non-JSON", text[:200]
        else:
            present, kind, preview = len(text.strip()) > 20, "texte", text[:1200]
        keep = present
    if not present and path.startswith("/api/") and status in (401, 405, 406) and valid_agent_file(path, text, ctype):
        present, kind, preview = True, "endpoint", f"HTTP {status} : le point d'accès existe (méthode POST ou authentification requise) — {text[:200]}"
    if present and kind == "json" and not valid_agent_file(path, text, ctype):
        present, kind, preview = False, "json hors format", "réponse JSON qui n'a pas le format du protocole (page fourre-tout ?) : " + text[:150]
    return present, kind, preview, keep


def _is_html(text, ctype=""):
    t = (text or "").lstrip()[:300].lower()
    return "text/html" in (ctype or "").lower() or t.startswith("<!doctype") or t.startswith("<html") or "<head" in t


def ucp_details(text):
    """Summary of a /.well-known/ucp profile. {} when there is none."""
    if text is None:
        return {}
    try:
        j = json.loads(text)
    except Exception:
        return {"parse_error": True}
    if not isinstance(j, dict):
        return {}
    u = j.get("ucp", j)
    if not isinstance(u, dict):
        return {}

    svc = u.get("services")
    if not isinstance(svc, dict):
        svc = {}
    trans = sorted({x.get("transport", "") for v in svc.values() for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)})
    eps = sorted({x.get("endpoint", "") for v in svc.values() for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict) and x.get("endpoint")})
    ph = u.get("payment_handlers") or j.get("payment_handlers") or {}
    handlers = sorted({(x.get("id") or k) for k, v in ph.items() for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)}) if isinstance(ph, dict) else []
    capabilities = u.get("capabilities") or {}
    if not isinstance(capabilities, (dict, list)):
        capabilities = []
    signing_keys = j.get("signing_keys") or []
    if not isinstance(signing_keys, list):
        signing_keys = []
    return {"version": u.get("version", ""), "services": sorted(svc), "transports": trans, "endpoints": eps[:6],
            "capabilities": sorted(capabilities), "payment_handlers": handlers,
            "signing_keys": len(signing_keys)}


WEBMCP = re.compile(r"<script[^>]*(webmcp|data-mcp-url)[^>]*>|navigator\\.modelContext", re.I)


def webmcp_entry(html_text):
    """WebMCP: a page that exposes tools to an in-browser agent (navigator.modelContext, webmcp bridge)."""
    m = WEBMCP.search(html_text or "")
    if not m:
        return None
    return {"path": "(page) WebMCP", "protocol": "WebMCP (outils MCP exposés dans la page)",
            "means": "un agent dans le navigateur peut appeler des outils du site", "status": 200,
            "ctype": "", "present": True, "kind": "script", "preview": m.group(0)[:400],
            "challenge": [], "error": None}
