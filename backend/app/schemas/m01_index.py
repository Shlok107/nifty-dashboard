from typing import Literal

from pydantic import BaseModel

Timeframe = Literal["1D", "1W", "1M", "6M", "1Y", "MAX"]


class Range(BaseModel):
    low: float
    high: float
    position: float  # 0..1, where the last price sits in the range


class IndexStats(BaseModel):
    symbol: str
    ltp: float
    prev_close: float
    change: float
    change_pct: float
    futures_ltp: float
    futures_basis: float
    futures_expiry: str
    futures_estimated: bool
    day: Range
    week: Range
    week_change_pct: float | None  # this calendar week against the last close before it
    year: Range
    advances: int | None
    declines: int | None
    unchanged: int | None
    ad_ratio: float | None
    turnover_cr: float | None
    turnover_avg_cr: float | None
    turnover_ratio: float | None
    volume_ratio: float | None  # latest full-day volume / 20-day average


class Candle(BaseModel):
    time: int  # epoch seconds
    open: float
    high: float
    low: float
    close: float
    volume: float
    ema20: float | None = None
    ema50: float | None = None
    ema200: float | None = None
    bb_upper: float | None = None
    bb_mid: float | None = None
    bb_lower: float | None = None
