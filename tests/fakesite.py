"""A recorded store served without any network: url -> (status, headers, body)."""
import json


class FakeResponse:
    def __init__(self, url, status, headers, body, history=()):
        self.url, self.status_code, self.headers = url, status, {k.lower(): v for k, v in headers.items()}
        self.headers = CaseInsensitive(self.headers)
        self._body = body.encode("utf-8") if isinstance(body, str) else body
        self.history = list(history)
        self.encoding = "utf-8"

    def iter_content(self, n):
        for i in range(0, len(self._body), n):
            yield self._body[i:i + n]

    def close(self):
        pass


class CaseInsensitive(dict):
    def get(self, k, default=None):
        return super().get(k.lower(), default)

    def __getitem__(self, k):
        return super().__getitem__(k.lower())


class FakeSite:
    """routes: {url: (status, headers, body)} or {url: callable(ua) -> (status, headers, body)}; unknown -> 404."""

    def __init__(self, routes, redirects=None):
        self.routes, self.redirects, self.calls = routes, redirects or {}, []

    def __call__(self, url, headers, timeout, session):
        ua = headers.get("User-Agent", "")
        self.calls.append((url, ua, dict(headers)))
        history = []
        while url in self.redirects:
            history.append(FakeResponse(url, 301, {"location": self.redirects[url]}, ""))
            url = self.redirects[url]
        r = self.routes.get(url)
        if r is None:
            return FakeResponse(url, 404, {"content-type": "text/html"}, "<html><head><title>Not found</title></head></html>", history)
        if isinstance(r, Exception):
            raise r
        if callable(r):
            r = r(ua)
        status, hdrs, body = r
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        return FakeResponse(url, status, hdrs, body, history)


def fetcher(site, **kw):
    from acr_scanner.fetch import Fetcher
    clock = {"t": 1000.0}

    def sleep(s):
        clock["t"] += s

    def now():
        clock["t"] += 0.01
        return clock["t"]

    return Fetcher(transport=site, sleep=sleep, clock=now, **kw)
