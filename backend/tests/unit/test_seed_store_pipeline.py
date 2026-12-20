from datetime import date, datetime, time

import pytest

from app import clock
from app.cache import RateLimiter, TTLCache, atomic_write
from app.exports import _safe
from app.pipeline import merge_today, resample, rounded, worst
from app.providers import seed
from app.providers.base import is_stale
from app.schemas.raw import Bars
from app.store import Store


def dt(s):
    return datetime.fromisoformat(s).replace(tzinfo=clock.IST)


def test_seed_history_matches_reference():
    b = seed.daily().payload.bars["^NSEI"]
    assert b.c[-1] == 25728.55 and len(b) == 1250
    assert min(b.l[-252:]) == 22179.90 and max(b.h[-252:]) == 26373.20
    assert all(lo <= min(o, c) and h >= max(o, c) for o, h, lo, c in zip(b.o, b.h, b.l, b.c, strict=True))
    assert max(abs(y / x - 1) for x, y in zip(b.c, b.c[1:], strict=False)) < 0.08  # no jump at the join
    assert datetime.fromtimestamp(b.t[-1], clock.IST).date() == date(2026, 12, 18)
    seed._nifty_daily.cache_clear()
    assert seed.daily().payload.bars["^NSEI"] == b


def test_seed_intraday_matches_daily_bar():
    d = seed.daily().payload.bars["^NSEI"]
    i = seed.intraday().payload.bars["^NSEI"].slice(-75)
    assert (i.o[0], max(i.h), min(i.l), i.c[-1]) == (d.o[-1], d.h[-1], d.l[-1], d.c[-1])


def test_seed_chain():
    c = seed.option_chain(25728.55, date(2026, 12, 22), 4).payload
    assert len(c.rows) == 61 and c.rows[0].strike == 24250
    assert max(c.rows, key=lambda r: r.ce.oi).strike == 26000
    assert all(11 <= r.ce.iv <= 16 and r.ce.ltp > 0 and r.pe.ltp > 0 for r in c.rows)


def test_merge_today():
    day = int(clock.at(date(2026, 12, 21), time()).timestamp())
    daily = Bars(t=[day - 3 * 86400, day], o=[9, 10], h=[9, 12], l=[9, 9], c=[9, 11], v=[1, 1])
    intra = Bars(t=[day + 33300, day + 33600], o=[10, 11], h=[11, 13], l=[10, 8], c=[11, 12], v=[1, 1])
    out, used = merge_today(daily, intra, dt("2026-12-21T11:00:00"))
    assert used and (out.o[-1], out.h[-1], out.l[-1], out.c[-1], len(out)) == (10, 13, 8, 12, 2)
    assert daily.c[-1] == 11  # input untouched
    assert merge_today(daily, intra, dt("2026-12-21T16:00:00")) == (daily, False)  # settled close wins
    out, used = merge_today(daily.slice(0, 1), intra, dt("2026-12-21T09:20:00"))
    assert used and len(out) == 2 and out.c[-1] == 12 and out.t[-1] == day
    assert merge_today(daily, None, dt("2026-12-21T11:00:00")) == (daily, False)


def test_resample():
    b = Bars(t=[0, 300, 600, 900], o=[1, 2, 3, 4], h=[5, 9, 5, 5], l=[1, 1, 0, 4], c=[2, 3, 4, 5], v=[1, 1, 1, 1])
    out = resample(b, lambda t: t // 900)
    assert (out.t, out.o, out.h, out.l, out.c, out.v) == ([0, 900], [1, 4], [9, 5], [0, 4], [4, 5], [3, 1])


@pytest.mark.parametrize(
    ("as_of", "now", "kw", "stale"),
    [
        ("2026-12-21T10:57:30", "2026-12-21T11:00:00", {}, False),
        ("2026-12-21T10:56:00", "2026-12-21T11:00:00", {}, True),
        ("2026-12-21T10:40:00", "2026-12-21T11:00:00", {"delay": 1200}, False),
        ("2026-12-18T15:30:00", "2026-12-20T12:00:00", {}, False),
        ("2026-12-18T15:25:00", "2026-12-20T12:00:00", {}, True),
        ("2026-12-18T15:30:00", "2026-12-21T11:00:00", {"eod": True}, False),
        ("2026-12-17T15:30:00", "2026-12-21T11:00:00", {"eod": True}, True),
    ],
)
def test_is_stale(as_of, now, kw, stale):
    assert is_stale(dt(as_of), dt(now), 60, **kw) is stale


def test_store(tmp_path):
    s = Store(tmp_path)
    s.upsert(date(2026, 12, 17), close=1, fii_net=-5)
    s.upsert(date(2026, 12, 18), close=2)
    s.upsert(date(2026, 12, 18), fii_net=7, close=None)
    assert s.recent("close", 5) == [1, 2] and s.recent("fii_net", 1) == [7]
    with pytest.raises(ValueError):
        s.upsert(date(2026, 12, 18), nope=1)
    with pytest.raises(ValueError):
        s.recent("close; DROP TABLE eod", 1)
    s.set_state(a=1)
    s.set_state(b=2)
    assert s.state() == {"a": 1, "b": 2}
    (tmp_path / "state.json").write_text("{bad")
    assert s.state() == {}


def test_ttl_cache_and_atomic_write(tmp_path):
    c = TTLCache()
    c.put("k", 1, 60, dt("2026-12-21T11:00:00"))
    assert c.get("k", dt("2026-12-21T11:00:59")) == 1 and c.get("k", dt("2026-12-21T11:01:00")) is None
    atomic_write(tmp_path / "x" / "f.json", "₹")
    assert (tmp_path / "x" / "f.json").read_text(encoding="utf-8") == "₹"
    assert len(list((tmp_path / "x").iterdir())) == 1


async def test_rate_limiter_spaces_calls():
    import time as t

    r = RateLimiter(20)
    start = t.monotonic()
    for _ in range(4):
        await r.acquire()
    assert t.monotonic() - start >= 0.14


def test_helpers():
    assert rounded({"a": [1.005, float("nan")], "b": 3}) == {"a": [1.0, None], "b": 3}
    assert worst("live", "seeded", "cached") == "seeded"
    assert _safe("=HYPERLINK()") == "'=HYPERLINK()" and _safe("ok") == "ok" and _safe(-3.2) == -3.2
