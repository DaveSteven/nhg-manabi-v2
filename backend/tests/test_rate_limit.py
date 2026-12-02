"""IP-level auth rate limiting (ADR-0038). No database needed."""
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app import rate_limit


def _app(limit=3, window=60):
    app = FastAPI()

    @app.post("/x", dependencies=[Depends(rate_limit.limit_by_ip("t", limit, window))])
    def x() -> dict:
        return {"ok": True}

    @app.post("/mail")
    def mail(email: str) -> dict:
        rate_limit.limit_target("m", email, 2, 60)
        return {"ok": True}
    return TestClient(app)


def test_window_allows_up_to_limit_then_429_with_retry_after():
    c = _app(limit=3)
    assert [c.post("/x").status_code for _ in range(3)] == [200, 200, 200]
    r = c.post("/x")
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert r.json()["detail"] == "请求过于频繁，请稍后再试"


def test_window_slides_and_rejected_hits_are_not_recorded():
    assert rate_limit.check("k", 2, 10, now=0) == 0
    assert rate_limit.check("k", 2, 10, now=1) == 0
    wait = rate_limit.check("k", 2, 10, now=2)
    assert wait == 9                        # oldest hit (t=0) leaves at t=10
    assert rate_limit.check("k", 2, 10, now=3) > 0   # still blocked, not extended
    assert rate_limit.check("k", 2, 10, now=10.5) == 0  # t=0 expired, one slot


def test_buckets_and_clients_are_independent():
    assert rate_limit.check("a:ip:1.1.1.1", 1, 60, now=0) == 0
    assert rate_limit.check("a:ip:2.2.2.2", 1, 60, now=0) == 0
    assert rate_limit.check("b:ip:1.1.1.1", 1, 60, now=0) == 0
    assert rate_limit.check("a:ip:1.1.1.1", 1, 60, now=1) > 0


def test_proxy_header_only_trusted_when_enabled(monkeypatch):
    c = _app(limit=1)
    monkeypatch.delenv("TRUST_PROXY_HEADERS", raising=False)
    # Untrusted: spoofed X-Real-IP cannot dodge the limit.
    assert c.post("/x", headers={"x-real-ip": "9.9.9.1"}).status_code == 200
    assert c.post("/x", headers={"x-real-ip": "9.9.9.2"}).status_code == 429
    rate_limit.reset()
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    assert c.post("/x", headers={"x-real-ip": "9.9.9.1"}).status_code == 200
    assert c.post("/x", headers={"x-real-ip": "9.9.9.2"}).status_code == 200
    assert c.post("/x", headers={"x-real-ip": "9.9.9.1"}).status_code == 429


def test_per_address_mail_cap_ignores_case_and_source(monkeypatch):
    c = _app()
    assert c.post("/mail?email=A@b.com").status_code == 200
    assert c.post("/mail?email=a@B.com").status_code == 200
    assert c.post("/mail?email=a@b.com").status_code == 429
    assert c.post("/mail?email=other@b.com").status_code == 200


def test_can_be_disabled(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    c = _app(limit=1)
    assert all(c.post("/x").status_code == 200 for _ in range(5))


def test_key_table_is_bounded(monkeypatch):
    monkeypatch.setattr(rate_limit, "_MAX_KEYS", 5)
    for i in range(5):
        rate_limit.check(f"k{i}", 1, 10, now=0)
    rate_limit.check("new", 1, 10, now=100)  # expired entries pruned
    assert len(rate_limit._hits) <= 5


def test_real_auth_routes_carry_the_ip_limit():
    """Wiring check on the real app: every credential / mail / token route
    declares the IP limit dependency."""
    from app.api.admin_auth import router as admin_router
    from app.api.auth_student import router as student_router
    routes = {r.path: r for router in (student_router, admin_router)
              for r in router.routes}
    for p in ("/api/auth/login", "/api/auth/register", "/api/auth/forgot-password",
              "/api/auth/resend-verification", "/api/auth/verify-email",
              "/api/auth/reset-password", "/api/admin/auth/login"):
        quals = [d.dependency.__qualname__ for d in routes[p].dependencies]
        assert any("limit_by_ip" in q for q in quals), p
