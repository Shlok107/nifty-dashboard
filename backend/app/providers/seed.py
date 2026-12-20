"""Deterministic simulated data for every group. Anchored to the NSE close of 18 Dec 2026."""

import json
import math
import zlib
from datetime import date, datetime, time, timedelta
from functools import lru_cache

import numpy as np

from ..clock import IST, at, is_trading_day
from ..schemas import raw
from ..settings import FIXTURES
from .base import Fetched

SEED_DAY = date(2026, 12, 18)
SEED_AS_OF = at(SEED_DAY, time(15, 30))
NIFTY_CLOSE, YEAR_LOW, YEAR_HIGH = 25728.55, 22179.90, 26373.20
YEAR_BARS, HISTORY_BARS = 252, 1250

# (last, previous close) on 18 Dec 2026, so seeded 1-day moves look realistic
ANCHORS = {
    "^INDIAVIX": (13.39, 14.16),
    "^NSEBANK": (63909.60, 63579.75),
    "NIFTY_FIN_SERVICE.NS": (28707.20, 28552.80),
    "^CNXIT": (32692.70, 32258.30),
    "^CNXAUTO": (28396.55, 28436.25),
    "^CNXPHARMA": (31693.90, 31231.50),
    "^CNXFMCG": (49103.90, 48883.05),
    "^CNXMETAL": (11638.20, 11590.85),
    "^CNXENERGY": (36566.40, 36451.70),
    "HDFCBANK.NS": (876.45, 877.50),
    "ICICIBANK.NS": (1636.30, 1659.50),
    "RELIANCE.NS": (1246.00, 1244.00),
    "BHARTIARTL.NS": (2002.40, 2038.10),
    "LT.NS": (4324.80, 4290.00),
    "SBIN.NS": (1112.00, 1082.80),
    "AXISBANK.NS": (1405.40, 1429.70),
    "INFY.NS": (1098.90, 1095.20),
    "ITC.NS": (305.00, 304.40),
    "TCS.NS": (2540.00, 2495.10),
    "BZ=F": (87.80, 87.10),
    "CL=F": (80.69, 80.05),
    "INR=X": (92.31, 92.42),
    "DX-Y.NYB": (106.29, 106.10),
    "^TNX": (4.98, 4.95),
    "GC=F": (3677.90, 3665.00),
    "SI=F": (43.14, 42.90),
}
# last, prev, week ago, month ago, pe, pb, yield, up, down
NSE_ROWS = {
    "NIFTY MIDCAP 100": (62459.70, 62106.75, 62360.75, 61624.40, 28.05, 3.98, 0.87, 55, 44),
    "NIFTY SMALLCAP 100": (20004.20, 19839.15, 19844.25, 19468.40, 35.65, 3.90, 0.61, 61, 39),
    "NIFTY INDIA DEFENCE": (9808.55, 9760.85, 9772.25, 8990.05, 59.87, 11.47, 0.46, 14, 8),
}
INDIA_10Y = 7.24
FLOWS = [(-1850.4, 2210.7), (940.2, 610.5), (-620.8, 1480.3), (1325.6, 890.1), (4126.17, -150.79)]


def _fetched(payload, as_of: datetime = SEED_AS_OF) -> Fetched:
    return Fetched(payload=payload, as_of=as_of, source="seed", fetched_at=as_of, note="Simulated data", mode="seeded")


def _days(n: int, end: date = SEED_DAY) -> list[date]:
    out: list[date] = []
    while len(out) < n:
        if is_trading_day(end):
            out.append(end)
        end -= timedelta(days=1)
    return out[::-1]


def _epochs(days: list[date]) -> list[int]:
    return [int(at(d, time()).timestamp()) for d in days]


def _ohlcv(closes: np.ndarray, rng: np.random.Generator, vol: float) -> dict[str, np.ndarray]:
    opens = np.concatenate([[closes[0]], closes[:-1]]) * (1 + rng.normal(0, vol / 3, len(closes)))
    wick = np.abs(rng.normal(0, vol / 2, (2, len(closes))))
    return {
        "o": opens,
        "h": np.maximum(opens, closes) * (1 + wick[0]),
        "l": np.minimum(opens, closes) * (1 - wick[1]),
        "c": closes,
        "v": rng.uniform(200_000, 420_000, len(closes)),
    }


def _bars(days: list[date], cols: dict[str, np.ndarray]) -> raw.Bars:
    return raw.Bars(t=_epochs(days), **{k: np.round(v, 2).tolist() for k, v in cols.items()})


@lru_cache
def _nifty_daily() -> raw.Bars:
    """Random walk whose last 252 bars span exactly the 52-week range and end on the seed close.

    Scaling the window to 0..1 and raising it to a power keeps the order of open, high, low and close,
    pins both extremes, and leaves one free parameter to hit the final close."""
    rng = np.random.default_rng(1850)
    vol = 0.008
    cols = _ohlcv(15000 * np.exp(np.cumsum(rng.normal(0.0003, vol, HISTORY_BARS))), rng, vol)
    cut = HISTORY_BARS - YEAR_BARS
    low, high = cols["l"][cut:].min(), cols["h"][cut:].max()
    last = (cols["c"][-1] - low) / (high - low)
    power = math.log((NIFTY_CLOSE - YEAR_LOW) / (YEAR_HIGH - YEAR_LOW)) / math.log(last)
    old_join = cols["c"][cut]
    for k in "ohlc":
        unit = np.clip((cols[k][cut:] - low) / (high - low), 0, 1)
        cols[k][cut:] = YEAR_LOW + (YEAR_HIGH - YEAR_LOW) * unit**power
    for k in "ohlc":
        cols[k][:cut] *= cols["c"][cut] / old_join
    return _bars(_days(HISTORY_BARS), cols)


@lru_cache
def _anchored_daily(symbol: str) -> raw.Bars:
    last, prev = ANCHORS[symbol]
    rng = np.random.default_rng(zlib.crc32(symbol.encode()))
    vol = 0.04 if symbol == "^INDIAVIX" else 0.011
    steps = rng.normal(0.0002, vol, YEAR_BARS - 2)
    closes = np.concatenate([prev / np.exp(np.cumsum(steps))[::-1], [prev, last]])
    return _bars(_days(YEAR_BARS), _ohlcv(closes, rng, vol))


def daily() -> Fetched[raw.BarSet]:
    return _fetched(raw.BarSet(bars={"^NSEI": _nifty_daily(), **{s: _anchored_daily(s) for s in ANCHORS}}))


def intraday_from(day_bars: raw.Bars) -> raw.Bars:
    """75 five-minute bars per daily bar that start at the open, touch the low and high, and end at the close."""
    out = raw.Bars()
    for i in range(len(day_bars)):
        o, h, lo, c = (getattr(day_bars, k)[i] for k in "ohlc")
        rng = np.random.default_rng(int(day_bars.t[i]) % 2**32)
        first, second = sorted(rng.choice(np.arange(8, 67), 2, replace=False).tolist())
        a, b = (lo, h) if c >= o else (h, lo)
        path = np.interp(np.arange(76), [0, first, second, 75], [o, a, b, c])
        noise = rng.normal(0, (h - lo) * 0.03, 76)
        noise[[0, first, second, 75]] = 0
        path = np.clip(path + noise, lo, h)
        start = int(at(datetime.fromtimestamp(day_bars.t[i], IST).date(), time(9, 15)).timestamp())
        for j in range(75):
            p, q = float(path[j]), float(path[j + 1])
            out.t.append(start + j * 300)
            out.o.append(round(p, 2))
            out.c.append(round(q, 2))
            out.h.append(round(max(p, q), 2))
            out.l.append(round(min(p, q), 2))
            out.v.append(round(day_bars.v[i] / 75))
    return out


def intraday(nifty_daily: raw.Bars | None = None) -> Fetched[raw.BarSet]:
    source = nifty_daily or _nifty_daily()
    return _fetched(raw.BarSet(bars={"^NSEI": intraday_from(source.slice(-5))}))


def indices() -> Fetched[raw.Indices]:
    n = _nifty_daily()
    rows = {
        "NIFTY 50": raw.IndexRow(
            last=n.c[-1], prev_close=n.c[-2], pe=20.96, pb=3.16, div_yield=1.33, advances=32, declines=18, unchanged=0
        )
    }
    for name, (last, prev, week, month, pe, pb, dy, up, down) in NSE_ROWS.items():
        rows[name] = raw.IndexRow(
            last=last,
            prev_close=prev,
            week_ago=week,
            month_ago=month,
            pe=pe,
            pb=pb,
            div_yield=dy,
            advances=up,
            declines=down,
            unchanged=0,
        )
    return _fetched(raw.Indices(rows=rows))


def turnover() -> Fetched[raw.Turnover]:
    return _fetched(raw.Turnover(turnover_cr=46592.0, volume=409263110))


def cash_flows() -> Fetched[raw.CashFlows]:
    return _fetched(raw.CashFlows(day=SEED_DAY, fii_net=FLOWS[-1][0], dii_net=FLOWS[-1][1]))


def fii_futures() -> Fetched[raw.FiiFutures]:
    return _fetched(raw.FiiFutures(day=SEED_DAY, long=46339, short=141284))


def gift() -> Fetched[raw.GiftNifty]:
    traded = at(SEED_DAY, time(23, 30))
    return _fetched(raw.GiftNifty(last=25820, change_pct=0.12, traded_at=traded), traded)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _bs(spot: float, strike: float, years: float, iv: float, rate: float = 0.065) -> tuple[float, float]:
    d1 = (math.log(spot / strike) + (rate + iv * iv / 2) * years) / (iv * math.sqrt(years))
    d2 = d1 - iv * math.sqrt(years)
    call = spot * _norm_cdf(d1) - strike * math.exp(-rate * years) * _norm_cdf(d2)
    return call, call - spot + strike * math.exp(-rate * years)


def option_chain(spot: float, expiry: date, days: int) -> Fetched[raw.OptionChain]:
    """Strikes every 50 points within 1,500 of spot, OI peaking at round thousands, a 11-16 % IV smile."""
    atm = round(spot / 50) * 50
    rng = np.random.default_rng(1850 + expiry.toordinal() % 1000)
    rows = []
    for strike in range(atm - 1500, atm + 1501, 50):
        gap = (strike - spot) / spot
        iv = min(0.16, 0.112 + 14 * gap * gap + (0.10 * -gap if gap < 0 else 0))
        ce, pe = _bs(spot, strike, days / 365, iv)
        round_boost = 3.2 if strike % 1000 == 0 else 1.9 if strike % 500 == 0 else 1.2 if strike % 100 == 0 else 0.6
        sides = []
        for centre, price in ((250, ce), (-250, pe)):
            oi = 60_000 * round_boost * math.exp(-(((strike - spot - centre) / 650) ** 2)) * rng.uniform(0.85, 1.15)
            change = oi * rng.uniform(-0.12, 0.3)
            sides.append(
                raw.OptionSide(
                    oi=round(oi),
                    oi_change=round(change),
                    volume=round(oi * rng.uniform(8, 25)),
                    iv=round(iv * 100, 2),
                    ltp=round(max(price, 0.05), 2),
                )
            )
        rows.append(raw.ChainRow(strike=strike, ce=sides[0], pe=sides[1]))
    return _fetched(raw.OptionChain(expiry=expiry, spot=spot, rows=rows))


def news() -> Fetched[raw.NewsBatch]:
    rows = json.loads((FIXTURES / "seed_news.json").read_text(encoding="utf-8"))["items"]
    return _fetched(raw.NewsBatch(items=[raw.RawNews.model_validate(r) for r in rows]))
