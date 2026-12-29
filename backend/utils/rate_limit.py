"""Tiny in-memory sliding-window rate limiter (no extra dependency).

Suitable for a single-process academic deployment. For multi-process production
deployments swap in Redis-backed rate limiting.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from functools import wraps

from flask import current_app, request

from backend.utils.errors import ApiError

_LOCK = threading.Lock()
_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def _client_key(scope: str, identity: str | None = None) -> str:
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
    return f"{scope}:{identity or ip}"


def check_rate_limit(scope: str, limit: int, window_seconds: int, identity: str | None = None) -> None:
    if not current_app.config.get("RATE_LIMIT_ENABLED", True):
        return
    key = _client_key(scope, identity)
    now = time.monotonic()
    with _LOCK:
        bucket = _BUCKETS[key]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
            raise ApiError(429, "Too many requests. Please slow down and try again shortly.", "RATE_LIMITED", {"retry_after_seconds": retry_after})
        bucket.append(now)


def rate_limit(limit: int, window_seconds: int, scope: str = ""):
    """Decorator limiting requests per client IP for a scope."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            check_rate_limit(scope or fn.__name__, limit, window_seconds)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def reset_rate_limits() -> None:
    with _LOCK:
        _BUCKETS.clear()
