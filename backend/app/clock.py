"""IST time, NSE session state, holidays and expiries. Nothing here uses the machine's local zone."""

import json
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from .settings import FIXTURES, get_settings

IST = ZoneInfo("Asia/Kolkata")
PRE_OPEN, OPEN, CLOSE = time(9, 0), time(9, 15), time(15, 30)
MarketStatus = Literal["open", "pre_open", "closed", "holiday", "weekend"]
EXPIRY_WEEKDAY = 1  # Nifty weekly and monthly contracts expire on Tuesday (since Sep 2025)

_holidays: dict[date, dict] = {}


def load_holidays() -> None:
    """Fixture first, then NSE's own list (saved by the NSE provider) for every year it covers."""
    _holidays.clear()
    rows = json.loads((FIXTURES / "holidays.json").read_text(encoding="utf-8"))["holidays"]
    live = get_settings().data_dir / "holidays.json"
    if live.exists():
        try:
            fresh = json.loads(live.read_text(encoding="utf-8"))["holidays"]
            years = {r["date"][:4] for r in fresh}
            rows = [r for r in rows if r["date"][:4] not in years] + fresh
        except (ValueError, KeyError, TypeError):
            pass  # a damaged cache must not stop the app; the fixture still applies
    _holidays.update({date.fromisoformat(r["date"]): r for r in rows})


def holidays() -> dict[date, dict]:
    if not _holidays:
        load_holidays()
    return _holidays


def now() -> datetime:
    return datetime.now(IST)


def at(day: date, t: time) -> datetime:
    return datetime.combine(day, t, IST)


def is_trading_day(day: date) -> bool:
    return day.weekday() < 5 and day not in holidays()


def prev_trading_day(day: date) -> date:
    day -= timedelta(days=1)
    while not is_trading_day(day):
        day -= timedelta(days=1)
    return day


def next_trading_day(day: date) -> date:
    day += timedelta(days=1)
    while not is_trading_day(day):
        day += timedelta(days=1)
    return day


def market_status(dt: datetime) -> MarketStatus:
    day, t = dt.date(), dt.time()
    if day.weekday() >= 5:
        return "weekend"
    if day in holidays():
        return "holiday"
    if PRE_OPEN <= t < OPEN:
        return "pre_open"
    if OPEN <= t < CLOSE:
        return "open"
    return "closed"


def last_session_close(dt: datetime) -> datetime:
    day = dt.date()
    if not (is_trading_day(day) and dt.time() >= CLOSE):
        day = prev_trading_day(day)
    return at(day, CLOSE)


def upcoming_session(dt: datetime) -> date:
    """The session that levels apply to: today until the close, then the next trading day."""
    day = dt.date()
    return day if is_trading_day(day) and dt.time() < CLOSE else next_trading_day(day)


def poll_interval(dt: datetime) -> int:
    s = get_settings()
    if not is_trading_day(dt.date()):
        return s.poll_closed_seconds
    t = dt.time()
    if time(9, 0) <= t < time(15, 40):
        return s.poll_open_seconds
    if time(7, 30) <= t < time(9, 0) or time(15, 40) <= t < time(18, 0):
        return s.poll_extended_seconds
    return s.poll_closed_seconds


def _shift_to_trading_day(day: date) -> date:
    return day if is_trading_day(day) else prev_trading_day(day)


def monthly_expiry(year: int, month: int) -> date:
    first_next = date(year + month // 12, month % 12 + 1, 1)
    last = first_next - timedelta(days=1)
    return _shift_to_trading_day(last - timedelta(days=(last.weekday() - EXPIRY_WEEKDAY) % 7))


def is_monthly(expiry: date) -> bool:
    return expiry == monthly_expiry(expiry.year, expiry.month)


def expiries(dt: datetime, count: int = 5) -> list[date]:
    """Next weekly expiries from the calendar. Today's contract counts until the close."""
    start = dt.date() if dt.time() < CLOSE else dt.date() + timedelta(days=1)
    tuesday = start - timedelta(days=(start.weekday() - EXPIRY_WEEKDAY) % 7)
    out: list[date] = []
    while len(out) < count:
        expiry = _shift_to_trading_day(tuesday)
        if expiry >= start and expiry not in out:
            out.append(expiry)
        tuesday += timedelta(days=7)
    return out


def days_to_expiry(expiry: date, dt: datetime) -> int:
    """Calendar days, at least 1 so expiry-day maths keeps a non-zero horizon."""
    return max((expiry - dt.date()).days, 1)
