import json
from datetime import date, datetime, timedelta

import pytest

from app import clock
from app.clock import IST


def dt(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=IST)


@pytest.mark.parametrize(
    ("when", "state"),
    [
        ("2026-12-21T08:59:59", "closed"),
        ("2026-12-21T09:00:00", "pre_open"),
        ("2026-12-21T09:14:59", "pre_open"),
        ("2026-12-21T09:15:00", "open"),
        ("2026-12-21T15:29:59", "open"),
        ("2026-12-21T15:30:00", "closed"),
        ("2026-12-20T11:00:00", "weekend"),
        ("2026-12-25T11:00:00", "holiday"),
    ],
)
def test_market_status(when, state):
    assert clock.market_status(dt(when)) == state


@pytest.mark.parametrize(
    ("when", "seconds"),
    [
        ("2026-12-21T09:00:00", 60),
        ("2026-12-21T15:39:00", 60),
        ("2026-12-21T15:40:00", 300),
        ("2026-12-21T07:30:00", 300),
        ("2026-12-21T07:29:00", 1800),
        ("2026-12-21T18:00:00", 1800),
        ("2026-12-20T11:00:00", 1800),
        ("2026-12-25T11:00:00", 1800),
    ],
)
def test_poll_interval(when, seconds):
    assert clock.poll_interval(dt(when)) == seconds


def test_sessions_skip_weekends_and_holidays():
    assert clock.last_session_close(dt("2026-12-20T12:00:00")) == dt("2026-12-18T15:30:00")
    assert clock.last_session_close(dt("2026-12-21T15:30:00")) == dt("2026-12-21T15:30:00")
    assert clock.last_session_close(dt("2026-12-21T15:29:00")) == dt("2026-12-18T15:30:00")
    assert clock.upcoming_session(dt("2026-12-24T16:00:00")) == date(2026, 12, 28)  # Christmas is a Friday
    assert clock.upcoming_session(dt("2026-12-24T10:00:00")) == date(2026, 12, 24)


def test_expiries_match_nse_list_and_shift_off_tuesday_holidays():
    got = clock.expiries(dt("2026-12-20T12:00:00"), 6)
    # NSE option-chain-contract-info on 2026-12-20; 26 Jan 2027 (Republic Day) is a Tuesday
    assert got == [
        date(2026, 12, 22),
        date(2026, 12, 29),
        date(2027, 1, 5),
        date(2027, 1, 12),
        date(2027, 1, 19),
        date(2027, 1, 25),
    ]
    assert [clock.is_monthly(d) for d in got] == [False, True, False, False, False, True]


def test_expiry_day_rolls_after_close():
    assert clock.expiries(dt("2026-12-22T15:29:00"), 1) == [date(2026, 12, 22)]
    assert clock.expiries(dt("2026-12-22T15:30:00"), 1) == [date(2026, 12, 29)]
    assert clock.expiries(dt("2027-01-25T16:00:00"), 1) == [date(2027, 2, 2)]
    assert clock.expiries(dt("2027-01-26T10:00:00"), 1) == [date(2027, 2, 2)]


def test_days_to_expiry_never_zero():
    assert clock.days_to_expiry(date(2026, 12, 22), dt("2026-12-22T10:00:00")) == 1
    assert clock.days_to_expiry(date(2026, 12, 29), dt("2026-12-22T10:00:00")) == 7


def test_now_is_ist():
    assert clock.now().utcoffset() == timedelta(hours=5, minutes=30)


def test_nse_holiday_list_replaces_fixture_year(settings):
    path = settings.data_dir / "holidays.json"
    path.write_text(json.dumps({"holidays": [{"date": "2027-03-23", "name": "Holi", "confirmed": True}]}))
    clock.load_holidays()
    assert not clock.is_trading_day(date(2027, 3, 23))
    assert clock.is_trading_day(date(2027, 3, 22))  # the fixture's tentative date is gone
    assert not clock.is_trading_day(date(2026, 12, 25))  # other years are kept
    path.write_text("{broken")
    clock.load_holidays()
    assert not clock.is_trading_day(date(2027, 3, 22))
