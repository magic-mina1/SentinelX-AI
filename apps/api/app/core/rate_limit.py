"""In-memory fixed-window rate limiting for API endpoints and login attempts."""

import threading
import time
from collections import defaultdict

from fastapi import Request

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import resolve_client_ip


class RateLimiter:
    """Thread-safe fixed-window counter keyed by an arbitrary string."""

    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def hit(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Record a hit and return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = [stamp for stamp in self._hits[key] if stamp > cutoff]
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                self._hits[key] = bucket
                return False, retry_after
            bucket.append(now)
            self._hits[key] = bucket
            return True, 0

    def count(self, key: str, *, window_seconds: int) -> int:
        """Return the number of hits in the current window without recording one."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = [stamp for stamp in self._hits.get(key, []) if stamp > cutoff]
            self._hits[key] = bucket
            return len(bucket)

    def reset(self, key: str | None = None) -> None:
        """Clear one key or all keys (primarily for tests)."""
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


def get_limiter(request: Request) -> RateLimiter:
    """Return the per-application limiter, creating one lazily if needed."""
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        limiter = RateLimiter()
        request.app.state.rate_limiter = limiter
    return limiter


def enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    limit: int,
    window_seconds: int,
    key_suffix: str = "",
    settings: Settings | None = None,
) -> None:
    """Raise a 429 AppError when the caller exceeds the configured quota."""
    cfg = settings or get_settings()
    if not cfg.rate_limit_enabled:
        return
    ip = resolve_client_ip(request, cfg)
    suffix = f":{key_suffix}" if key_suffix else ""
    key = f"{scope}:{ip}{suffix}"
    allowed, retry_after = get_limiter(request).hit(
        key, limit=limit, window_seconds=window_seconds
    )
    if not allowed:
        raise AppError(
            status_code=429,
            code="RATE_LIMITED",
            message="Too many requests. Please retry later.",
            details=[{"retry_after_seconds": retry_after}],
        )
