"""RSS headlines. Titles are plain text and links must be http(s) before anything else sees them."""

import asyncio
import html
import logging
import re
from calendar import timegm
from datetime import datetime, timedelta, timezone

import feedparser

from ..clock import IST
from ..schemas.raw import NewsBatch, RawNews
from .base import Fetched, Unavailable
from .http import HttpSource

log = logging.getLogger(__name__)
MAX_AGE = timedelta(days=10)
PER_FEED = 25


def parse_time(entry: dict) -> tuple[datetime, bool] | None:
    """Returns (IST time, date only?). RBI omits the zone and means IST; SEBI sends "18 Dec, 2026 +0530"."""
    text = (entry.get("published") or entry.get("updated") or "").strip()
    if m := re.fullmatch(r"(\d{1,2}) (\w{3}),? (\d{4})(?: [+-]\d{4})?", text):
        return datetime.strptime(" ".join(m.groups()), "%d %b %Y").replace(tzinfo=IST), True
    if m := re.fullmatch(r"(?:\w{3}, )?(\d{1,2} \w{3} \d{4} \d{2}:\d{2}:\d{2})", text):
        return datetime.strptime(m[1], "%d %b %Y %H:%M:%S").replace(tzinfo=IST), False
    parsed = entry.get("published_parsed") if "published" in entry else entry.get("updated_parsed")
    if not parsed:
        return None
    return datetime.fromtimestamp(timegm(parsed), timezone.utc).astimezone(IST), False


def clean(title: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", title)).split())


def parse_feed(content: bytes, name: str, region: str, now: datetime) -> list[RawNews]:
    out = []
    for e in feedparser.parse(content).entries:
        source = clean((e.get("source") or {}).get("title") or name)
        # Google News repeats the publisher at the end of the title
        when, title = parse_time(e), clean(e.get("title", "")).removesuffix(f" - {source}")
        if not when or not title or not now - MAX_AGE <= when[0] <= now + timedelta(hours=1):
            continue
        link = e.get("link", "")
        out.append(
            RawNews(
                title=title[:300],
                link=link if link.startswith(("https://", "http://")) else None,
                source=source,
                region=region,
                time_ist=when[0],
                date_only=when[1],
            )
        )
    return sorted(out, key=lambda i: i.time_ist, reverse=True)[:PER_FEED]


class Rss:
    def __init__(self, feeds: list[dict[str, str]]) -> None:
        self.feeds = feeds
        self.src = HttpSource(per_second=10, burst=10)

    async def _one(self, feed: dict[str, str], now: datetime) -> list[RawNews]:
        r = await self.src.fetch(feed["url"])
        r.raise_for_status()
        return await asyncio.to_thread(parse_feed, r.content, feed["name"], feed["region"], now)

    async def news(self, now: datetime) -> Fetched[NewsBatch]:
        results = await asyncio.gather(*(self._one(f, now) for f in self.feeds), return_exceptions=True)
        items, failed = [], []
        for feed, r in zip(self.feeds, results, strict=True):
            if isinstance(r, BaseException):
                log.warning("feed %s failed: %s", feed["name"], type(r).__name__)
                failed.append(feed["name"])
            else:
                items += r
        if not items:
            raise Unavailable("no feed returned news")
        note = f"Feeds not reachable: {', '.join(failed)}" if failed else None
        return Fetched(NewsBatch(items=items), as_of=now, source="rss", fetched_at=now, note=note)

    async def close(self) -> None:
        await self.src.close()
