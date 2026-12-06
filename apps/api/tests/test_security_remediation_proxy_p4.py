from __future__ import annotations

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from novara_core.middleware import (
    SecurityHeadersMiddleware,
    _client_key,
    auth_limiter,
)


def _make_request(client_host: str | None, x_forwarded_for: str | None = None):
    headers = {}
    if x_forwarded_for is not None:
        headers["x-forwarded-for"] = x_forwarded_for
    client = SimpleNamespace(host=client_host) if client_host is not None else None
    return SimpleNamespace(headers=headers, client=client)


def test_direct_connection_ignores_spoofed_forwarded_header(monkeypatch):
    monkeypatch.delenv("NOVARA_TRUSTED_PROXIES", raising=False)
    req = _make_request("203.0.113.50", "198.51.100.1")
    assert _client_key(req) == "203.0.113.50"


def test_untrusted_proxy_ignores_forwarded_header(monkeypatch):
    monkeypatch.setenv("NOVARA_TRUSTED_PROXIES", "10.0.0.0/8,192.168.1.10")
    req = _make_request("203.0.113.50", "198.51.100.1")
    assert _client_key(req) == "203.0.113.50"


def test_trusted_proxy_uses_forwarded_client_ip(monkeypatch):
    monkeypatch.setenv("NOVARA_TRUSTED_PROXIES", "10.0.0.0/8,127.0.0.1")
    req = _make_request("10.1.2.3", "198.51.100.25")
    assert _client_key(req) == "198.51.100.25"


def test_trusted_proxy_multiple_forwarded_ips_right_to_left(monkeypatch):
    monkeypatch.setenv("NOVARA_TRUSTED_PROXIES", "10.0.0.0/8,172.16.0.0/12")
    # Spoofed leftmost IP + real client IP + trusted intermediate proxy
    req = _make_request("10.0.0.5", "1.2.3.4, 198.51.100.77, 172.16.0.10")
    assert _client_key(req) == "198.51.100.77"


def test_spoofed_forwarded_headers_cannot_bypass_rate_limit(monkeypatch):
    monkeypatch.delenv("NOVARA_TRUSTED_PROXIES", raising=False)
    original_limit = auth_limiter.limit
    auth_limiter.configure(2)
    auth_limiter.reset()

    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)

    @app.post("/api/v1/auth/login")
    def login():
        return {"ok": True}

    try:
        client = TestClient(app)
        r1 = client.post("/api/v1/auth/login", headers={"X-Forwarded-For": "198.51.100.1"})
        r2 = client.post("/api/v1/auth/login", headers={"X-Forwarded-For": "198.51.100.2"})
        r3 = client.post("/api/v1/auth/login", headers={"X-Forwarded-For": "198.51.100.3"})

        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429
    finally:
        auth_limiter.configure(original_limit)
        auth_limiter.reset()
