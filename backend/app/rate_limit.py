"""IP-level rate limiting for authentication endpoints (ADR-0038).

Per-account lockout already exists (5 failures, ADR-0011); this adds the
missing per-client cap against credential stuffing across many accounts
and against abusing the mailer (register / resend / forgot).

In-memory sliding window: the API runs as a single uvicorn process, so
state is process-local and resets on restart (acceptable: it is a brake,
not an audit log). Counters never touch the database.

Client identity: the socket peer, unless `TRUST_PROXY_HEADERS=true`, in
which case the `X-Real-IP` set by our nginx (`$remote_addr`, overwritten
for every request) is used. Only enable it when the API port is reachable
exclusively through that proxy (prod binds 127.0.0.1).
"""
import os
import threading
import time
from collections import deque
from typing import Callable

from fastapi import HTTPException, Request

_MAX_KEYS = 50_000  # hard cap so a flood of distinct keys cannot grow memory

_lock = threading.Lock()
_hits: dict[str, deque] = {}


def reset() -> None:
    """Forget all counters (tests)."""
    with _lock:
        _hits.clear()


def enabled() -> bool:
    return os.environ.get("RATE_LIMIT_ENABLED", "true").strip().lower() \
        not in ("0", "false", "no", "off")


def client_ip(request: Request) -> str:
    if os.environ.get("TRUST_PROXY_HEADERS", "").strip().lower() == "true":
        real = request.headers.get("x-real-ip", "").strip()
        if real:
            return real
    return request.client.host if request.client else "unknown"


def _prune(now: float) -> None:
    for key in [k for k, q in _hits.items() if not q or q[-1] <= now]:
        del _hits[key]


def check(key: str, limit: int, window_s: int, now: float | None = None) -> int:
    """Record one hit for `key`. Returns 0 when allowed, otherwise the
    seconds until the oldest hit leaves the window (rejected hits are not
    recorded, so a blocked client recovers on schedule)."""
    now = time.monotonic() if now is None else now
    with _lock:
        q = _hits.get(key)
        if q is None:
            if len(_hits) >= _MAX_KEYS:
                _prune(now)
            q = _hits.setdefault(key, deque())
        while q and q[0] <= now - window_s:
            q.popleft()
        if len(q) >= limit:
            return max(1, int(q[0] + window_s - now) + 1)
        q.append(now)
        return 0


def _reject(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail="请求过于频繁，请稍后再试",
        headers={"Retry-After": str(retry_after)})


def limit_by_ip(bucket: str, limit: int,
                window_s: int) -> Callable[[Request], None]:
    """FastAPI dependency: at most `limit` calls per `window_s` per client."""
    def dependency(request: Request) -> None:
        if not enabled():
            return
        wait = check(f"{bucket}:ip:{client_ip(request)}", limit, window_s)
        if wait:
            raise _reject(wait)
    return dependency


def limit_target(bucket: str, target: str, limit: int, window_s: int) -> None:
    """Cap mail sent to one address regardless of source IP (email bombing).
    Call from the handler once the target is known; answers 429 only after
    the cap, so account existence still never leaks (the key is the raw
    requested address, not an account lookup)."""
    if not enabled():
        return
    wait = check(f"{bucket}:to:{target.strip().lower()}", limit, window_s)
    if wait:
        raise _reject(wait)
