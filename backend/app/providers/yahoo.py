"""Yahoo Finance through yfinance. NSE prices there run about 15 minutes late."""

import asyncio
from datetime import time
from pathlib import Path

import pandas as pd
import yfinance as yf

from ..clock import at, now
from ..schemas.raw import Bars, BarSet
from .base import Fetched, Unavailable

NOTE = "Yahoo data, about 15 min delayed"
COLUMNS = {"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"}


def parse_frame(df: pd.DataFrame, daily: bool) -> dict[str, Bars]:
    """Columns are (ticker, field). Symbols without rows are left out."""
    out: dict[str, Bars] = {}
    for symbol in df.columns.get_level_values(0).unique():
        part = df[symbol].dropna(subset=["Open", "High", "Low", "Close"])
        if daily:
            part = part[part.index.day_of_week < 5]  # currencies get a stray Sunday bar
            stamps = [int(at(d.date(), time()).timestamp()) for d in part.index]
        else:
            stamps = [int(t.timestamp()) for t in part.index]
        if stamps:
            out[symbol] = Bars(t=stamps, **{k: part[c].fillna(0).astype(float).tolist() for k, c in COLUMNS.items()})
    return out


class Yahoo:
    def __init__(self, data_dir: Path) -> None:
        yf.set_tz_cache_location(str(data_dir / "yfinance"))  # its default is the home folder
        self._lock = asyncio.Lock()  # yf.download keeps its results in module globals

    async def _download(self, symbols: list[str], period: str, interval: str) -> dict[str, Bars]:
        async with self._lock:
            df = await asyncio.to_thread(
                yf.download,
                symbols,
                period=period,
                interval=interval,
                group_by="ticker",
                auto_adjust=False,
                progress=False,
                threads=8,
                timeout=8,
            )
        if df is None or df.empty:
            raise Unavailable(f"no {interval} data")
        return parse_frame(df, daily=interval == "1d")

    async def daily(self, symbols: list[str]) -> Fetched[BarSet]:
        index, *rest = symbols
        bars = await self._download([index], "max", "1d")
        bars |= await self._download(rest, "1y", "1d")
        return self._result(bars, index)

    async def intraday(self, symbols: list[str], period: str) -> Fetched[BarSet]:
        return self._result(await self._download(symbols, period, "5m"), symbols[0])

    @staticmethod
    def _result(bars: dict[str, Bars], first: str) -> Fetched[BarSet]:
        if len(bars.get(first) or ()) < 2:
            raise Unavailable(f"{first} missing")
        stamp = now()
        return Fetched(BarSet(bars=bars), as_of=stamp, source="yahoo", fetched_at=stamp, note=NOTE)
