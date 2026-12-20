"""Provider chain: live sources in order, then the last good copy, then seeded data. Tags Meta honestly."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import BaseModel

from ..cache import TTLCache, atomic_write
from ..clock import last_session_close, market_status, prev_trading_day
from ..schemas.meta import Meta, Mode
from ..schemas.snapshot import SourceHealth

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class Unavailable(Exception):
    """A source answered, but without usable data."""


@dataclass
class Fetched(Generic[T]):
    payload: T
    as_of: datetime
    source: str
    fetched_at: datetime
    note: str | None = None
    mode: Mode = "live"


Provider = tuple[str, Callable[[], Awaitable[Fetched]]]


def is_stale(as_of: datetime, now: datetime, interval: float, delay: float = 0, eod: bool = False) -> bool:
    """Open market: older than 3 intervals plus the source's own delay. Otherwise: older than the last close.
    End-of-day series (FII/DII, participant OI) are fine until the previous session's row is missing."""
    if eod:
        return as_of.date() < prev_trading_day(now.date())
    if market_status(now) == "open":
        return now - as_of > timedelta(seconds=3 * interval + delay)
    return as_of < last_session_close(now)


class ProviderChain:
    def __init__(self, data_dir: Path) -> None:
        self._cache = TTLCache()
        self._dir = data_dir / "last_good"
        self.health: dict[str, SourceHealth] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _path(self, group: str) -> Path:
        return self._dir / f"{group}.json"

    def _save(self, group: str, f: Fetched) -> None:
        body = {
            "source": f.source,
            "as_of": f.as_of.isoformat(),
            "fetched_at": f.fetched_at.isoformat(),
            "note": f.note,
            "payload": f.payload.model_dump(mode="json"),
        }
        try:
            atomic_write(self._path(group), json.dumps(body, separators=(",", ":")))
        except OSError as e:
            log.warning("could not save last good %s: %s", group, e)

    def _last_good(self, group: str, model: type[T]) -> Fetched[T] | None:
        try:
            body = json.loads(self._path(group).read_text(encoding="utf-8"))
            return Fetched(
                payload=model.model_validate(body["payload"]),
                as_of=datetime.fromisoformat(body["as_of"]),
                source="cache",
                fetched_at=datetime.fromisoformat(body["fetched_at"]),
                mode="cached",
                note=f"Last good copy from {body['source']}",
            )
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, TypeError) as e:
            log.warning("ignoring damaged last-good file for %s: %s", group, e)
            return None

    async def get(
        self,
        group: str,
        providers: Sequence[Provider],
        model: type[T],
        now: datetime,
        ttl: float,
        seed: Callable[[], Fetched[T]] | None = None,
        force: bool = False,
        keep_last_good: bool = True,
    ) -> Fetched[T]:
        # one fetch per group at a time: whoever waits here usually finds the answer in the cache
        async with self._locks.setdefault(group, asyncio.Lock()):
            return await self._fetch(group, providers, model, now, ttl, seed, force, keep_last_good)

    async def _fetch(self, group, providers, model, now, ttl, seed, force, keep_last_good) -> Fetched:
        if not force and (hit := self._cache.get(group, now)):
            return hit
        for name, call in providers:
            status = self.health.setdefault(name, SourceHealth(source=name))
            try:
                result = await call()
            except Exception as e:  # any source may fail in any way; the next one takes over
                status.last_failure = now
                status.last_error = f"{group}: {type(e).__name__}: {e}"[:200]
                log.warning("%s failed for %s: %s: %s", name, group, type(e).__name__, str(e)[:200])
                continue
            status.last_success = now
            self._cache.put(group, result, ttl, now)
            if keep_last_good:
                self._save(group, result)
            return result
        if keep_last_good and providers and (old := self._last_good(group, model)):
            return old
        if seed is None:
            raise Unavailable(group)
        return replace(seed(), mode="seeded", source="seed")


def meta_for(
    f: Fetched, now: datetime, interval: float, delay: float = 0, eod: bool = False, partial: Sequence[str] = ()
) -> Meta:
    return Meta(
        source=f.source,
        as_of_ist=f.as_of,
        is_stale=is_stale(f.as_of, now, interval, delay, eod),
        mode=f.mode,
        note=f.note,
        partial=list(partial),
    )
