"""python -m app.publish OUT_DIR: build once and save every API answer as a file, for hosting without a server.

python -m app.publish --pace: print how long to wait before the next update."""

import asyncio
import logging
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime, timedelta
from datetime import time as clock_time
from pathlib import Path
from typing import get_args

import httpx

from . import clock
from .cache import atomic_write
from .main import app
from .pipeline import Pipeline
from .providers.live import LiveSources
from .scheduler import Scheduler
from .schemas.m01_index import Timeframe
from .settings import BASE_DIR, get_settings
from .store import Store

HISTORY = BASE_DIR.parent.parent / "history.sql"  # committed, so the daily rows outlive the CI cache


def pause(now: datetime) -> str:
    """The GitHub environment whose wait timer (in minutes) sets the gap before the next update."""
    soon = now + timedelta(minutes=15)  # a long wait must not run into the pre-open session
    busy = clock.is_trading_day(now.date()) and soon.time() >= clock.PRE_OPEN and now.time() < clock_time(15, 50)
    return "wait-4" if busy else "wait-14"


def restore_history(db: Path, dump: Path) -> None:
    if dump.exists() and not db.exists():
        db.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(db)) as con, con:
            con.executescript(dump.read_text(encoding="utf-8"))


def save_history(db: Path, dump: Path) -> None:
    with closing(sqlite3.connect(db)) as con:
        atomic_write(dump, "\n".join(con.iterdump()) + "\n")


async def publish(p: Pipeline, out: Path) -> None:
    snap = await p.build()
    app.state.pipeline, app.state.scheduler, app.state.started = p, Scheduler(p), time.monotonic()
    files = {"/api/snapshot": "snapshot.json", "/api/health": "health.json"}
    files |= {f"/api/chart?tf={tf}": f"chart-{tf}.json" for tf in get_args(Timeframe)}
    options = next(m for m in snap.modules if m.key == "options")
    files |= {f"/api/options?expiry={e.date}": f"options-{e.date}.json" for e in options.data.expiries}
    files |= {f"/api/export/{m.id}.{ext}": f"export/{m.id}.{ext}" for m in snap.modules for ext in ("csv", "json")}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://app") as api:
        for url, name in files.items():
            r = await api.get(url)
            r.raise_for_status()
            atomic_write(out / "api" / name, r.text)
    for m in snap.modules:
        print(f"{m.id:2} {m.key:14} {m.meta.mode:7} {m.meta.as_of_ist:%d %b %H:%M} {'; '.join(m.meta.partial)}")


async def main(out: Path) -> None:
    s = get_settings()
    db = s.data_dir / "history.db"
    restore_history(db, HISTORY)
    live = LiveSources(s) if s.data_mode == "auto" else None
    try:
        await publish(Pipeline(s, Store(s.data_dir), live), out)
    finally:
        if live:
            await live.close()
    save_history(db, HISTORY)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if sys.argv[1] == "--pace":
        print(f"pause={pause(clock.now())}")
    else:
        asyncio.run(main(Path(sys.argv[1])))
