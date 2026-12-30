import threading
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable

from fastapi import Request

from app.config import Settings, get_settings
from app.core.errors import RateLimitError

# --- Rate Limiter ---


class SlidingWindowRateLimiter:
    """In-memory bounded O(1) LRU sliding-window rate limiter."""

    _SWEEP_THRESHOLD = 4096
    _MAX_BUCKETS = 16384

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        sweep_threshold: int = _SWEEP_THRESHOLD,
        max_buckets: int = _MAX_BUCKETS,
    ) -> None:
        self._clock = clock
        self._sweep_threshold = max(1, sweep_threshold)
        self._max_buckets = max(1, max_buckets)
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()
        self._max_window: int = 0
        self._last_sweep: float = clock()

    def _sweep_locked(self, now: float, sweep_cutoff: float) -> None:
        """Evict buckets that are empty or whose newest entry has expired."""
        stale_keys = [
            bucket_key
            for bucket_key, entries in self._buckets.items()
            if not entries or entries[-1] <= sweep_cutoff
        ]
        for bucket_key in stale_keys:
            del self._buckets[bucket_key]
        self._last_sweep = now

    def check(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int,
        max_buckets: int | None = None,
    ) -> None:
        """Record a request under key or raise 429 if the sliding window limit is reached."""
        now = self._clock()
        cutoff = now - window_seconds
        effective_cap = max(1, max_buckets) if max_buckets is not None else self._max_buckets
        with self._lock:
            if window_seconds > self._max_window:
                self._max_window = window_seconds
            if (
                len(self._buckets) >= self._sweep_threshold
                or now - self._last_sweep >= self._max_window
            ):
                self._sweep_locked(now, now - self._max_window)

            entries = self._buckets.get(key)
            if entries is None:
                if len(self._buckets) >= effective_cap:
                    self._sweep_locked(now, now - self._max_window)
                while len(self._buckets) >= effective_cap:
                    self._buckets.popitem(last=False)
                entries = deque()
            else:
                self._buckets.move_to_end(key)

            while entries and entries[0] <= cutoff:
                entries.popleft()
            if len(entries) >= limit:
                if not entries:
                    self._buckets.pop(key, None)
                raise RateLimitError(
                    "rate_limit_exceeded",
                    "Too many requests. Please try again later.",
                )
            entries.append(now)
            self._buckets[key] = entries

    def reset(self) -> None:
        """Clear all tracked rate-limit windows."""
        with self._lock:
            self._buckets.clear()
            self._max_window = 0
            self._last_sweep = self._clock()


# --- Auth Rate-Limit Helpers ---


_auth_rate_limiter = SlidingWindowRateLimiter()


def reset_auth_rate_limiter() -> None:
    """Reset the shared auth rate limiter state."""
    _auth_rate_limiter.reset()


def get_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP, trusting X-Forwarded-For only from configured trusted proxies."""
    peer_ip = request.client.host if request.client and request.client.host else "unknown"
    trusted_proxies = settings.trusted_proxies
    if peer_ip not in trusted_proxies:
        return peer_ip

    xff_headers = request.headers.getlist("x-forwarded-for")
    if not xff_headers:
        return peer_ip

    hops = [
        part.strip() for header_val in xff_headers for part in header_val.split(",") if part.strip()
    ]
    if not hops:
        return peer_ip

    for hop in reversed(hops):
        if hop not in trusted_proxies:
            return hop
    return hops[0]


def rate_limit_auth(bucket: str) -> Callable[[Request], Awaitable[None]]:
    """Build a FastAPI dependency enforcing IP-based sliding-window auth rate limiting."""

    async def _enforce(request: Request) -> None:
        settings = get_settings()
        if not settings.auth_rate_limit_enabled:
            return
        client_ip = get_client_ip(request, settings)
        _auth_rate_limiter.check(
            f"{bucket}:ip:{client_ip}",
            limit=settings.auth_login_rate_limit,
            window_seconds=settings.auth_rate_limit_window_seconds,
            max_buckets=settings.rate_limit_max_buckets,
        )

    return _enforce


def enforce_email_rate_limit(bucket: str, canonical_email: str, settings: Settings) -> None:
    """Enforce per-email sliding-window auth rate limiting when enabled."""
    if not settings.auth_rate_limit_enabled:
        return
    _auth_rate_limiter.check(
        f"{bucket}:email:{canonical_email}",
        limit=settings.auth_login_rate_limit,
        window_seconds=settings.auth_rate_limit_window_seconds,
        max_buckets=settings.rate_limit_max_buckets,
    )
