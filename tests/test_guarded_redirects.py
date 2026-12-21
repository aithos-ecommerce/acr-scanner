"""Guarded redirects, without any network (#24).

The transport stub bypasses the guard in Fetcher._request, so these tests
stub the session instead: the guard still walks the redirect chain by hand,
and public_host is stubbed so no DNS lookup happens either.
"""
from acr_scanner import fetch
from acr_scanner.fetch import Fetcher
from fakesite import FakeResponse


class FakeSession:
    """A requests.Session stand-in serving a queue of recorded responses."""

    def __init__(self, responses):
        self.headers = {}
        self.cookies = []
        self.responses = list(responses)
        self.calls = []

    def get(self, url, headers=None, timeout=None, allow_redirects=True, stream=False):
        self.calls.append(url)
        assert allow_redirects is False  # the guard follows hops itself
        assert stream is True
        if len(self.responses) > 1:
            return self.responses.pop(0)
        return self.responses[0]


def guarded(monkeypatch, responses, site="example.com", private=()):
    monkeypatch.setattr(fetch, "public_host", lambda host: host not in private)
    session = FakeSession(responses)
    fetcher = Fetcher(guard=True, site=site, session=session,
                      sleep=lambda s: None, clock=lambda: 1000.0)
    return fetcher, session


def redirect(url, location, status=301):
    return FakeResponse(url, status, {"location": location}, "")


def ok(url, body="<html>ok</html>"):
    return FakeResponse(url, 200, {"content-type": "text/html"}, body)


def test_same_site_redirect_is_followed(monkeypatch):
    fetcher, session = guarded(monkeypatch, [
        redirect("https://example.com/old", "/final"),
        ok("https://example.com/final"),
    ])
    res = fetcher.get("https://example.com/old", session=True)
    assert res["status"] == 200
    assert res["final"] == "https://example.com/final"
    assert session.calls == ["https://example.com/old", "https://example.com/final"]
    assert fetcher.log[0]["redirects"] == [301]


def test_www_and_subdomain_redirects_are_followed(monkeypatch):
    fetcher, session = guarded(monkeypatch, [
        redirect("https://example.com/old", "https://www.example.com/final", 302),
        redirect("https://www.example.com/final", "https://shop.example.com/final", 302),
        ok("https://shop.example.com/final"),
    ])
    res = fetcher.get("https://example.com/old", session=True)
    assert res["status"] == 200
    assert res["final"] == "https://shop.example.com/final"
    assert len(session.calls) == 3
    assert fetcher.log[0]["redirects"] == [302, 302]


def test_off_site_redirect_is_refused(monkeypatch):
    fetcher, session = guarded(monkeypatch, [
        redirect("https://example.com/old", "https://other.example.net/final"),
        ok("https://other.example.net/final"),
    ])
    res = fetcher.get("https://example.com/old", session=True)
    assert res["status"] is None
    assert "redirect to another host refused" in res["error"]
    assert session.calls == ["https://example.com/old"]  # the hop is never made


def test_redirect_to_non_public_host_is_refused(monkeypatch):
    fetcher, session = guarded(
        monkeypatch,
        [
            redirect("https://example.com/old", "https://internal.example.com/admin"),
            ok("https://internal.example.com/admin"),
        ],
        private={"internal.example.com"},
    )
    res = fetcher.get("https://example.com/old", session=True)
    assert res["status"] is None
    assert "non-public address refused" in res["error"]
    assert session.calls == ["https://example.com/old"]


def test_non_http_redirect_scheme_is_refused(monkeypatch):
    fetcher, session = guarded(monkeypatch, [
        redirect("https://example.com/old", "file:///etc/passwd"),
    ])
    res = fetcher.get("https://example.com/old", session=True)
    assert res["status"] is None
    assert "scheme refused" in res["error"]
    assert session.calls == ["https://example.com/old"]


def test_redirect_loop_stops_after_ten_hops(monkeypatch):
    fetcher, session = guarded(monkeypatch, [
        redirect("https://example.com/loop", "/loop"),
    ])
    res = fetcher.get("https://example.com/loop", session=True)
    assert res["status"] is None
    assert "too many redirects" in res["error"]
    assert len(session.calls) == 10
