from datetime import date, datetime, time, timedelta

import pytest

from app.analytics import levels as lv
from app.clock import IST, is_trading_day
from app.schemas.m02_levels import Level
from app.schemas.raw import Bars

H, L, C = 26000, 25600, 25800


def bars(rows: list[tuple[date, float, float, float]]) -> Bars:
    return Bars(
        t=[int(datetime.combine(d, time(), IST).timestamp()) for d, *_ in rows],
        o=[r[3] for r in rows],
        h=[r[1] for r in rows],
        l=[r[2] for r in rows],
        c=[r[3] for r in rows],
        v=[1.0] * len(rows),
    )


def daily_run(end: date, n: int) -> Bars:
    days, d = [], end
    while len(days) < n:
        if is_trading_day(d):
            days.append(d)
        d -= timedelta(days=1)
    return bars([(d, 25000 + i * 10 + 50, 25000 + i * 10 - 50, 25000 + i * 10) for i, d in enumerate(reversed(days))])


def test_classic():
    assert lv.classic(H, L, C) == pytest.approx(
        {"P": 25800, "R1": 26000, "S1": 25600, "R2": 26200, "S2": 25400, "R3": 26400, "S3": 25200}
    )


def test_fibonacci():
    assert lv.fibonacci(H, L, C) == pytest.approx(
        {"P": 25800, "R1": 25952.8, "S1": 25647.2, "R2": 26047.2, "S2": 25552.8, "R3": 26200, "S3": 25400}
    )


def test_camarilla():
    assert lv.camarilla(H, L, C) == pytest.approx(
        {
            "R1": 25836.6667,
            "S1": 25763.3333,
            "R2": 25873.3333,
            "S2": 25726.6667,
            "R3": 25910,
            "S3": 25690,
            "R4": 26020,
            "S4": 25580,
        }
    )


def test_cpr():
    c = lv.cpr(H, L, C)
    assert (c.pivot, c.bc, c.tc, c.width_pct, c.narrow) == (25800, 25800, 25800, 0, True)
    # close near the low puts TC below BC before the swap: P=25700, BC=25800, TC=25600
    c = lv.cpr(26000, 25600, 25500)
    assert (c.bc, c.tc) == pytest.approx((25600, 25800))
    assert c.width_pct == pytest.approx(200 / 25700 * 100) and not c.narrow


def test_pivots_use_completed_periods():
    data = daily_run(date(2026, 12, 18), 60)  # through Friday
    # Monday's levels: Friday's session, last week, November
    assert lv.pivot_set(data, "daily", date(2026, 12, 21)).period == "18 Dec 2026"
    assert lv.pivot_set(data, "weekly", date(2026, 12, 21)).period == "14 Dec – 18 Dec 2026"
    assert lv.pivot_set(data, "monthly", date(2026, 12, 21)).period.endswith("30 Nov 2026")
    # during Friday's own session that bar is still forming and must not be used
    assert lv.pivot_set(data, "daily", date(2026, 12, 18)).period == "17 Dec 2026"
    assert lv.pivot_set(data, "weekly", date(2026, 12, 18)).period == "07 Dec – 11 Dec 2026"
    assert lv.pivot_set(data, "daily", date(2020, 1, 1)) is None


def test_weekly_pivot_across_new_year():
    data = daily_run(date(2027, 1, 1), 30)
    assert lv.pivot_set(data, "weekly", date(2027, 1, 4)).period == "28 Dec – 01 Jan 2027"


def test_swings():
    highs = [1, 2, 5, 2, 1, 1, 3, 1, 1]
    data = bars([(date(2026, 1, 1) + timedelta(days=i), h, h - 1 if i != 4 else -5, h) for i, h in enumerate(highs)])
    got = lv.swings(data)
    assert [s.price for s in got if s.kind == "high"] == [5, 3]
    assert [s.price for s in got if s.kind == "low"] == [-5]


def test_psych_levels():
    got = lv.psych_levels(25728.55)
    prices = [p for _, p in got]
    assert prices[0] == 24500 and prices[-1] == 27000
    assert [p for n, p in got if n == "Round 500"] == [24500, 25000, 25500, 26000, 26500, 27000]


def test_cluster_does_not_chain():
    spot = 10000
    ladder = [Level(type="x", timeframe="", price=p, distance_pct=0) for p in (10030, 10020, 10010, 10000, 9000)]
    zones = lv.cluster(ladder, spot)
    assert [(z.high, z.low, z.strength) for z in zones] == [(10030, 10020, 2), (10010, 10000, 2), (9000, 9000, 1)]


def test_build_levels():
    data = daily_run(date(2026, 12, 18), 80)
    spot = data.c[-1]
    out = lv.build_levels(data, spot, date(2026, 12, 21))
    prices = [x.price for x in out.ladder]
    assert prices == sorted(prices, reverse=True)
    assert out.nearest_support.mid < spot < out.nearest_resistance.mid
    assert out.nearest_support.significant and out.nearest_resistance.significant
    top = out.ladder[0]
    assert top.distance_pct == pytest.approx((top.price - spot) / spot * 100)
