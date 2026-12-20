"""Samples are real responses recorded on 20 Dec 2026 and trimmed. Upstox is the exception: no token was available,
so its sample follows the documented v2 shape."""

import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

from app.clock import IST
from app.providers import nse, rss, upstox, yahoo
from app.providers.base import Unavailable

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
NOW = datetime(2026, 12, 20, 15, 0, tzinfo=IST)


def load(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def test_indices():
    data, as_of = nse.parse_indices(load("nse_all_indices.json"))
    n = data.rows["NIFTY 50"]
    assert (n.last, n.prev_close, n.pe, n.pb, n.div_yield) == (25728.55, 25660.25, 20.96, 3.16, 1.33)
    assert (n.advances, n.declines, n.unchanged) == (32, 18, 0)
    vix = data.rows["INDIA VIX"]
    assert vix.last == 13.39 and vix.pe is None and vix.advances is None
    assert as_of == datetime(2026, 12, 18, 15, 40, tzinfo=IST)
    with pytest.raises(Unavailable):
        nse.parse_indices({"data": [], "timestamp": "18-Dec-2026 15:40"})


def test_turnover_in_crore():
    data, as_of = nse.parse_turnover(load("nse_constituents.json"))
    assert data.turnover_cr == pytest.approx(46592.04, abs=0.01) and as_of.hour == 16


def test_expiries():
    dates = nse.parse_expiries(load("nse_contract_info.json")).dates
    assert dates[:2] == [date(2026, 12, 22), date(2026, 12, 29)] and date(2027, 1, 25) in dates


def test_option_chain():
    chain, as_of = nse.parse_chain(load("nse_option_chain.json"), date(2026, 12, 22))
    row = next(r for r in chain.rows if r.strike == 25700)
    assert (row.ce.oi, row.ce.oi_change, row.ce.iv, row.ce.ltp) == (70330, -42025, 11.21, 146.1)
    assert (row.pe.oi, row.pe.volume) == (141717, 5031943)
    assert chain.spot == 25728.55 and as_of == datetime(2026, 12, 18, 15, 45, tzinfo=IST)
    with pytest.raises(Unavailable):
        nse.parse_chain(load("nse_option_chain.json"), date(2026, 12, 29))


def test_flows():
    f = nse.parse_cash_flows(load("nse_fiidii.json"))
    assert (f.day, f.fii_net, f.dii_net) == (date(2026, 12, 18), 4126.17, -150.79)


def test_participant_oi():
    text = (SAMPLES / "nse_participant_oi.csv").read_text(encoding="utf-8")
    f = nse.parse_participant_oi(text, date(2026, 12, 18))
    assert (f.long, f.short) == (46339, 141284)


def test_gift_futures_holidays():
    g = nse.parse_gift(load("nse_market_status.json"))
    assert g.last == 25820 and g.traded_at == datetime(2026, 12, 19, 2, 44, tzinfo=IST)
    q, as_of = nse.parse_futures(load("nse_futures.json"))
    assert (q.ltp, q.expiry, q.estimated) == (25802, date(2026, 12, 29), False) and as_of.day == 18
    rows = nse.parse_holidays(load("nse_holidays.json"))
    assert {"date": "2026-12-25", "name": "Christmas", "confirmed": True} in rows


def test_upstox_documented_shape():
    side = {"market_data": {"ltp": 146.1, "volume": 10, "oi": 500, "prev_oi": 420}, "option_greeks": {"iv": 11.2}}
    body = {
        "status": "success",
        "data": [
            {
                "expiry": "2026-12-22",
                "strike_price": 25700,
                "underlying_spot_price": 25728.55,
                "call_options": side,
                "put_options": {},
            }
        ],
    }
    c = upstox.parse_chain(body, date(2026, 12, 22))
    assert (c.spot, c.rows[0].ce.oi_change, c.rows[0].ce.iv, c.rows[0].pe.oi) == (25728.55, 80, 11.2, 0)
    with pytest.raises(Unavailable):
        upstox.parse_chain({"data": []}, date(2026, 12, 22))


def test_yahoo_daily_drops_empty_symbols_and_sunday():
    df = pd.read_csv(SAMPLES / "yahoo_daily.csv", header=[0, 1], index_col=0, parse_dates=True)
    bars = yahoo.parse_frame(df, daily=True)
    assert set(bars) == {"^NSEI", "INR=X"}
    nifty = bars["^NSEI"]
    assert nifty.c[-1] == pytest.approx(25728.55, abs=0.01)
    assert datetime.fromtimestamp(nifty.t[-1], IST) == datetime(2026, 12, 18, tzinfo=IST)
    assert datetime.fromtimestamp(bars["INR=X"].t[-1], IST).date() == date(2026, 12, 18)  # 20 Dec was a Sunday


def test_yahoo_intraday():
    df = pd.read_csv(SAMPLES / "yahoo_intraday.csv", header=[0, 1], index_col=0)
    df.index = pd.to_datetime(df.index)
    bars = yahoo.parse_frame(df, daily=False)["^NSEI"]
    assert len(bars) == 75
    assert datetime.fromtimestamp(bars.t[0], IST) == datetime(2026, 12, 18, 9, 15, tzinfo=IST)


@pytest.mark.parametrize(
    ("name", "first_time", "date_only"),
    [
        ("rbi", datetime(2026, 12, 19, 17, 25, tzinfo=IST), False),
        ("sebi", datetime(2026, 12, 18, tzinfo=IST), True),
        ("fed", None, False),
        ("boj", datetime(2026, 12, 18, 9, 10, tzinfo=IST), False),
    ],
)
def test_rss(name, first_time, date_only):
    items = rss.parse_feed((SAMPLES / f"rss_{name}.xml").read_bytes(), name, "X", NOW)
    assert items and all("<" not in i.title and i.link.startswith("http") for i in items)
    assert items[0].date_only is date_only
    if first_time:
        assert items[0].time_ist == first_time


def test_rss_rejects_bad_links_and_old_items():
    feed = (
        "<rss><channel>"
        "<item><title>A &lt;b&gt;x&lt;/b&gt;</title><link>javascript:alert(1)</link>"
        "<pubDate>Sat, 19 Dec 2026 10:00:00 GMT</pubDate></item>"
        "<item><title>Old</title><pubDate>Tue, 23 Apr 2024 15:46:31 +0530</pubDate></item>"
        "<item><title>Undated</title></item></channel></rss>"
    )
    items = rss.parse_feed(feed.encode(), "t", "India", NOW)
    assert [(i.title, i.link) for i in items] == [("A x", None)]
    assert items[0].time_ist == datetime(2026, 12, 19, 15, 30, tzinfo=IST)
