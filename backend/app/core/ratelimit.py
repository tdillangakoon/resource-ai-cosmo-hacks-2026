"""In-memory sliding-window rate limiter. Per process: fine for one Render instance, not for several."""

import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request, status

from app.core.config import get_settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float) -> int:
        """Returns 0 if allowed, otherwise seconds until the caller may retry."""
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 20000:  # crude memory guard
                self._hits = defaultdict(
                    deque, {k: v for k, v in self._hits.items() if v and v[-1] > now - window}
                )
            q = self._hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window - (now - q[0])) + 1)
            q.append(now)
            return 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def _enforce(key: str, limit: int, window: int) -> None:
    if not get_settings().rate_limit_enabled:
        return
    retry = limiter.check(key, limit, window)
    if retry:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests, slow down",
            headers={"Retry-After": str(retry)},
        )


def rate_limit(name: str, limit: int, window: int = 60):
    """Per client IP. Run uvicorn with --proxy-headers so this sees the real client behind Render."""

    def dep(request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        _enforce(f"{name}:{ip}", limit, window)

    return dep


def rate_limit_user(name: str, limit: int, window: int = 60):
    """Per logged-in user."""
    from app.core.deps import get_current_user  # local import avoids a cycle

    def dep(user=Depends(get_current_user)) -> None:
        _enforce(f"{name}:{user.id}", limit, window)

    return dep
