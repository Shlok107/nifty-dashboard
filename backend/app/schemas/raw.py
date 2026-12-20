"""Normalised provider payloads: what providers return and analytics consume."""

from datetime import date, datetime

from pydantic import BaseModel, Field


class Bars(BaseModel):
    """Columnar OHLCV. `t` is epoch seconds of the bar start."""

    t: list[int] = Field(default_factory=list)
    o: list[float] = Field(default_factory=list)
    h: list[float] = Field(default_factory=list)
    l: list[float] = Field(default_factory=list)  # noqa: E741
    c: list[float] = Field(default_factory=list)
    v: list[float] = Field(default_factory=list)

    def __len__(self) -> int:
        return len(self.t)

    def slice(self, start: int | None, stop: int | None = None) -> "Bars":
        return Bars(**{k: getattr(self, k)[start:stop] for k in "tohlcv"})


class BarSet(BaseModel):
    bars: dict[str, Bars]


class IndexRow(BaseModel):
    last: float
    prev_close: float
    open: float | None = None
    high: float | None = None
    low: float | None = None
    year_high: float | None = None
    year_low: float | None = None
    pe: float | None = None
    pb: float | None = None
    div_yield: float | None = None
    advances: int | None = None
    declines: int | None = None
    unchanged: int | None = None
    week_ago: float | None = None
    month_ago: float | None = None


class Indices(BaseModel):
    rows: dict[str, IndexRow]


class Turnover(BaseModel):
    turnover_cr: float
    volume: float


class OptionSide(BaseModel):
    oi: float = 0
    oi_change: float = 0
    volume: float = 0
    iv: float | None = None
    ltp: float | None = None


class ChainRow(BaseModel):
    strike: float
    ce: OptionSide = Field(default_factory=OptionSide)
    pe: OptionSide = Field(default_factory=OptionSide)


class OptionChain(BaseModel):
    expiry: date
    spot: float
    rows: list[ChainRow]


class Expiries(BaseModel):
    dates: list[date]


class CashFlows(BaseModel):
    day: date
    fii_net: float
    dii_net: float


class FiiFutures(BaseModel):
    day: date
    long: float
    short: float


class FuturesQuote(BaseModel):
    ltp: float
    expiry: date
    estimated: bool = False


class GiftNifty(BaseModel):
    last: float
    change_pct: float | None = None
    traded_at: datetime


class RawNews(BaseModel):
    title: str
    link: str | None = None
    source: str
    region: str
    time_ist: datetime
    date_only: bool = False  # the feed gave a date without a time


class NewsBatch(BaseModel):
    items: list[RawNews]
