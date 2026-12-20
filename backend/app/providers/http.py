"""One polite httpx client per host: 8 s timeout, rate limit, 2 retries with backoff on 429/5xx/timeouts."""

import asyncio
import random

import httpx

from ..cache import RateLimiter

RETRIES = 2
BROWSER = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
}


class HttpSource:
    backoff = 0.5

    def __init__(self, per_second: float, burst: int = 1, headers: dict[str, str] | None = None) -> None:
        self.http = httpx.AsyncClient(timeout=8, follow_redirects=True, headers={**BROWSER, **(headers or {})})
        self._limit = RateLimiter(per_second, burst)

    async def fetch(self, url: str, **kw) -> httpx.Response:
        for attempt in range(RETRIES + 1):
            await self._limit.acquire()
            try:
                r = await self.http.get(url, **kw)
                if r.status_code != 429 and r.status_code < 500:
                    return r
            except httpx.TransportError:
                if attempt == RETRIES:
                    raise
            else:
                if attempt == RETRIES:
                    r.raise_for_status()
            await asyncio.sleep(self.backoff * 2**attempt * (1 + random.random()))
        raise AssertionError("unreachable")

    async def close(self) -> None:
        await self.http.aclose()
