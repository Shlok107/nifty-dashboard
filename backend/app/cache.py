"""Small shared pieces: TTL cache, per-host rate limiter, atomic file writes."""

import asyncio
import os
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


def atomic_write(path: Path, text: str) -> None:
    """Readers see the old file or the new one, never half of each."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class TTLCache:
    """Expiry uses wall-clock time, so entries also age while the laptop sleeps."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[datetime, Any]] = {}

    def get(self, key: str, now: datetime) -> Any | None:
        hit = self._items.get(key)
        return hit[1] if hit and now < hit[0] else None

    def put(self, key: str, value: Any, ttl: float, now: datetime) -> None:
        self._items[key] = (now + timedelta(seconds=ttl), value)


class RateLimiter:
    """Token bucket. `acquire` waits until a request is allowed."""

    def __init__(self, per_second: float, burst: int = 1) -> None:
        self._rate, self._burst = per_second, burst
        self._tokens, self._at = float(burst), time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            self._tokens = min(self._burst, self._tokens + (now - self._at) * self._rate)
            self._at = now
            if self._tokens < 1:
                await asyncio.sleep((1 - self._tokens) / self._rate)
                self._tokens, self._at = 1.0, time.monotonic()
            self._tokens -= 1
