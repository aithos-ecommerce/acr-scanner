"""Polite HTTP: GET only, one host at a time, a random pause between two requests, a request budget.

Every request names the tool in an ``X-ACR-Scanner`` header. The browser profile keeps a regular browser
User-Agent because the "Homepage reachable" control measures what an ordinary browser is served; pass
``honest_ua=True`` to send every request under the tool's own User-Agent instead.

``guard=True`` (used by the online service) refuses hosts that resolve to private, loopback, link-local or
reserved addresses, follows redirects by hand and refuses any hop that leaves the scanned site.
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import random
import re
import socket
import time
from urllib.parse import urljoin, urlparse

import requests

from .version import TOOL_URL, __version__

BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
TOOL_UA = f"acr-scanner/{__version__} (+{TOOL_URL})"
TOOL_HEADER = f"acr-scanner/{__version__} (+{TOOL_URL})"

# The five user agents of the "Access" pillar. Strings as published by each vendor.
UAS = {
    "browser": BROWSER_UA,
    "GPTBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.3; +https://openai.com/gptbot)",
    "ChatGPT-User": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot",
    "ClaudeBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
    "Claude-User": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-User/1.0; +Claude-User@anthropic.com)",
    "Perplexity-User": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user)",
}

CHALLENGE = [
    ("Cloudflare challenge", r"cf-chl|challenge-platform|Just a moment\.\.\.|<title>\s*Un instant|cf_chl_opt|Attention Required! \| Cloudflare"),
    ("DataDome", r"captcha-delivery\.com|geo\.captcha-delivery|datadome"),
    ("Akamai block", r"Access Denied.{0,400}Reference #|errors\.edgesuite\.net"),
    ("Imperva / Incapsula", r"Incapsula incident|_Incapsula_Resource|Request unsuccessful\. Incapsula"),
    ("HUMAN / PerimeterX", r"px-captcha|Press & Hold|perimeterx"),
    ("Kasada", r"x-kpsdk|/ips\.js|KPSDK"),
    ("AWS WAF", r"aws-waf-token|awswaf|challenge\.js.{0,80}awswaf"),
    ("Sucuri", r"Sucuri WebSite Firewall|sucuri\.net/"),
    ("Vercel challenge", r"Vercel Security Checkpoint|x-vercel-mitigated"),
    ("Distinct captcha", r"captcha\.distinct\.ro"),
    ("Anubis (preuve de travail JS)", r"Making sure you.re not a bot|anubis_challenge|techaro|within\.website/x/cmd/anubis"),
    ("Generic bot wall", r"are you a robot|verify you are human|bot detection|unusual traffic"),
]
# vendor snippets that also sit inside normal pages: only a challenge when the page itself is small
WEAK_CHALLENGE = ("DataDome", "Generic bot wall", "HUMAN / PerimeterX", "Kasada", "AWS WAF",
                  "Cloudflare challenge", "Imperva / Incapsula")

NOT_TRIED_BUDGET = "non tenté : budget de temps dépassé (site lent)"
NOT_TRIED_DEAD = "non tenté : site injoignable"
NOT_TRIED_REQUESTS = "non tenté : budget de requêtes atteint"

# Answers that say nothing about the store's content: the request was refused for load, or failed on the way.
# Since 0.1.1 they never count as an absence (score.unmeasured); a scored request that gets one is retried once.
RETRY_STATUSES = (429, 502, 503, 504)
RETRY_WAIT_DEFAULT, RETRY_WAIT_MAX = 8.0, 30.0


def not_measured(status, error="") -> bool:
    """True when a request result tells nothing about the store: not tried, network error, 429 or 5xx gateway."""
    return status is None or status in RETRY_STATUSES or str(error or "").startswith("non tenté")


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def detect_challenge(status, text, headers):
    blob = (text[:200_000] if text else "") + "\n" + "\n".join(f"{k}: {v}" for k, v in (headers or {}).items())
    hits = [name for name, pat in CHALLENGE if re.search(pat, blob, re.I | re.S)]
    if headers and str(headers.get("cf-mitigated", "")).lower() == "challenge":
        hits.append("Cloudflare challenge")
    if status in (403, 429, 503) and not hits:
        hits.append(f"HTTP {status}")
    # a normal page that merely loads datadome/recaptcha JS is not a challenge
    if status == 200 and re.search(r"Making sure you.re not a bot|<title>\s*(Just a moment|Un instant)|captcha\.distinct\.ro", text or "", re.I):
        hits.append("page de défi servie en HTTP 200")
    if status == 200 and len(text or "") > 20_000:
        hits = [h for h in hits if h not in WEAK_CHALLENGE]
    return sorted(set(hits))


def is_html(text, ctype=""):
    t = (text or "").lstrip()[:300].lower()
    return "text/html" in (ctype or "").lower() or t.startswith("<!doctype") or t.startswith("<html") or "<head" in t


class Refused(Exception):
    """A request the guard will not make (private address, off-site redirect)."""


def public_host(host: str) -> bool:
    """True when every address the host resolves to is a public unicast address."""
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return True  # unresolvable: let the request fail as a network error, which is data
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        if not ip.is_global or ip.is_multicast:
            return False
    return True


def same_site(host: str, site: str) -> bool:
    """host belongs to the scanned site: the site itself, its www. form, or one of its subdomains."""
    host, base = host.lower().rstrip("."), site.lower().rstrip(".").removeprefix("www.")
    return host == base or host.endswith("." + base)


class Fetcher:
    """GET only, one site at a time, random pause between two requests."""

    def __init__(self, min_pause=0.8, max_pause=2.2, timeout=20, budget=0.0, max_requests=40,
                 honest_ua=False, guard=False, site="", session=None, transport=None, sleep=time.sleep,
                 clock=time.time):
        self.min_pause, self.max_pause = min_pause, max_pause
        self.timeout = timeout
        self.budget = budget              # seconds; 0 = none. Past it, unscored requests are recorded « non tenté »
        self.max_requests = max_requests  # 0 = none
        self.honest_ua = honest_ua
        self.guard = guard
        self.site = site
        self.sleep, self.clock = sleep, clock
        self.log: list[dict] = []
        self.last = 0.0
        self.dead = False
        self.t_start = clock()
        self.s = session or requests.Session()
        self._get = transport  # tests: callable(url, headers, timeout, session) -> response-like
        self.s.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "X-ACR-Scanner": TOOL_HEADER,
        })
        # user-agent tests go out like a bare client: only the User-Agent and the tool's own header
        self.extra_headers = {"X-ACR-Scanner": TOOL_HEADER}

    @property
    def made(self) -> int:
        return sum(1 for r in self.log if not str(r.get("error") or "").startswith("non tenté"))

    def ua_string(self, ua):
        if self.honest_ua and ua == "browser":
            return TOOL_UA
        return UAS.get(ua, ua)

    def _skip(self, url, ua, label, why):
        rec = {"t": now_iso(), "url": url, "ua": ua, "label": label, "status": None, "error": why}
        self.log.append(rec)
        return {"status": None, "error": why, "text": "", "headers": {}, "cookies": [], "final": url, "ctype": "",
                "content": b""}

    def _request(self, url, headers, session):
        if self._get:
            return self._get(url, headers={**self.s.headers, **headers} if session else headers,
                             timeout=self.timeout, session=session)
        getter = self.s.get if session else requests.get
        if not self.guard:
            return getter(url, headers=headers, timeout=self.timeout, allow_redirects=True, stream=True)
        # guarded: one hop at a time, every hop checked
        history, cur = [], url
        for _ in range(10):
            host = urlparse(cur).hostname or ""
            if urlparse(cur).scheme not in ("http", "https"):
                raise Refused(f"scheme refused: {cur[:80]}")
            if self.site and not same_site(host, self.site):
                raise Refused(f"redirect to another host refused: {host}")
            if not public_host(host):
                raise Refused(f"non-public address refused: {host}")
            r = getter(cur, headers=headers, timeout=self.timeout, allow_redirects=False, stream=True)
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                history.append(r)
                cur = urljoin(cur, r.headers["location"])
                r.close()
                continue
            r.history = history
            return r
        raise Refused("too many redirects")

    def get(self, url, ua="browser", label="", timeout=None, keep_body=True, max_bytes=3_000_000, session=True,
            scored=False):
        """scored=True: the answer decides a control of the grid. The time budget does not apply to it (a slow
        site is measured, not guessed), and a 429 or 5xx gateway answer is retried once after a wait."""
        res = self._get_once(url, ua, label, keep_body, max_bytes, session, scored)
        if scored and res.get("status") in RETRY_STATUSES and not self.dead:
            try:
                h = {k.lower(): v for k, v in (res.get("headers") or {}).items()}
                wait = float(h.get("retry-after") or RETRY_WAIT_DEFAULT)
            except (TypeError, ValueError):
                wait = RETRY_WAIT_DEFAULT
            self.sleep(min(max(wait, 1.0), RETRY_WAIT_MAX))
            res = self._get_once(url, ua, label + " (2e essai)", keep_body, max_bytes, session, scored)
        return res

    def _get_once(self, url, ua, label, keep_body, max_bytes, session, scored):
        over = self.budget and not scored and self.clock() - self.t_start > self.budget
        if self.dead:
            return self._skip(url, ua, label, NOT_TRIED_DEAD)
        if over:
            return self._skip(url, ua, label, NOT_TRIED_BUDGET)
        if self.max_requests and self.made >= self.max_requests:
            return self._skip(url, ua, label, NOT_TRIED_REQUESTS)
        wait = self.last + random.uniform(self.min_pause, self.max_pause) - self.clock()
        if wait > 0:
            self.sleep(wait)
        t0 = self.clock()
        rec = {"t": now_iso(), "url": url, "ua": ua, "label": label}
        headers = {"User-Agent": self.ua_string(ua)}
        if not session:
            headers.update(self.extra_headers)
        try:
            r = self._request(url, headers, session)
            body = b""
            for chunk in r.iter_content(65536):
                body += chunk
                if len(body) > max_bytes:
                    break
            enc = r.encoding if "charset" in r.headers.get("content-type", "").lower() else "utf-8"
            text = body.decode(enc or "utf-8", "ignore") if body else ""
            rec.update(status=r.status_code, final=r.url, ms=int((self.clock() - t0) * 1000),
                       bytes=len(body), ctype=r.headers.get("content-type", ""),
                       server=r.headers.get("server", ""),
                       redirects=[h.status_code for h in r.history])
            rec["challenge"] = detect_challenge(r.status_code, text, r.headers)
            cookies = [c.name for c in self.s.cookies] if session and not self._get else []
            res = {"status": r.status_code, "final": r.url, "headers": dict(r.headers), "content": body,
                   "cookies": cookies, "text": text if keep_body else "", "ctype": rec["ctype"]}
        except Exception as e:  # network errors are data too
            rec.update(status=None, error=f"{type(e).__name__}: {str(e)[:160]}", ms=int((self.clock() - t0) * 1000))
            res = {"status": None, "error": rec["error"], "text": "", "headers": {}, "cookies": [], "final": url,
                   "ctype": "", "content": b""}
        self.last = self.clock()
        self.log.append(rec)
        return res
