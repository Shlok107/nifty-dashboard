from datetime import date, timedelta

import pytest

from app.analytics import regime as rg
from app.analytics.levels import build_levels
from app.settings import get_settings
from tests.unit.test_levels import daily_run

BULL = dict(
    spot=110,
    ema20=100,
    ema50=95,
    ema200=90,
    ema20_slope_pct=3,
    rsi=80,
    macd_hist=5,
    atr=2,
    advances=50,
    declines=0,
    pcr=1.6,
    max_pain=115,
    vix=8,
    vix_change_pct=-15,
    flows_sum=50000,
    flow_days=5,
    gift_gap_pct=1,
    crude_pct=-6,
    usdinr_pct=-1,
    dxy_pct=-2,
)
BEAR = dict(
    spot=80,
    ema20=100,
    ema50=95,
    ema200=90,
    ema20_slope_pct=-3,
    rsi=20,
    macd_hist=-5,
    atr=2,
    advances=0,
    declines=50,
    pcr=0.5,
    max_pain=70,
    vix=30,
    vix_change_pct=15,
    flows_sum=-50000,
    flow_days=5,
    gift_gap_pct=-1,
    crude_pct=6,
    usdinr_pct=1,
    dxy_pct=2,
)


def weights():
    return get_settings().bias_weights


def test_weights_sum_to_one():
    assert sum(weights().values()) == pytest.approx(1)


def test_bias_bounds():
    assert rg.bias_score(rg.Inputs(**BULL), weights())[0] == pytest.approx(100)
    assert rg.bias_score(rg.Inputs(**BEAR), weights())[0] == pytest.approx(-100)


def test_bias_reweights_missing_components():
    bias, comps, excluded = rg.bias_score(rg.Inputs(spot=110, ema20=100, advances=25, declines=25), weights())
    assert {c.key: round(c.weight, 4) for c in comps} == {"trend": 0.7143, "breadth": 0.2857}
    assert bias == pytest.approx(71.43, abs=0.01)
    assert set(excluded) == {"momentum", "options", "volatility", "flows", "macro"}
    assert sum(c.contribution for c in comps) == pytest.approx(bias)


def test_pcr_mapping():
    def score(pcr):
        return rg.component_scores(rg.Inputs(spot=100, pcr=pcr))["options"][0] / 0.7

    assert [score(x) for x in (0.7, 1.0, 1.3, 2.0)] == pytest.approx([-1, 0, 1, 1])


@pytest.mark.parametrize(
    ("kw", "bias", "expected"),
    [
        (dict(vix=20), 50, "Risk-Off"),
        (dict(vix=15, vix_change_pct=10), -21, "Risk-Off"),
        (dict(vix=15, vix_change_pct=10), -20, "Range"),
        (dict(vix=12, adx=22, adx_prev=20, high20=99, low20=90), 0, "Breakout"),
        (dict(vix=12, adx=20, adx_prev=22, high20=99, low20=90), 0, "Range"),
        (dict(vix=12, adx=22, adx_prev=20, high20=120, low20=101), 0, "Breakdown"),
        (dict(adx=25, adx_prev=26, ema20=99, ema50=98), 0, "Trend Up"),
        (dict(adx=30, adx_prev=31, ema20=101, ema50=102), 0, "Trend Down"),
        (dict(adx=30, adx_prev=31, ema20=99, ema50=102), 0, "Range"),
        (dict(adx=24.9, adx_prev=26, ema20=99, ema50=98), 0, "Range"),
        ({}, 0, "Range"),
    ],
)
def test_regime(kw, bias, expected):
    assert rg.classify_regime(rg.Inputs(spot=100, **kw), bias) == expected


@pytest.mark.parametrize("bias", [-100, -33.3, -7.5, 0, 12.4, 100])
@pytest.mark.parametrize("state", ["Range", "Trend Up"])
def test_probabilities_sum(bias, state):
    p = rg.probabilities(bias, state)
    assert sum(p) == 100 and all(10 <= x <= 70 for x in p)


def test_probability_values():
    assert rg.probabilities(0, "Trend Up") == (25, 50, 25)
    assert rg.probabilities(0, "Range") == (20, 60, 20)
    assert rg.probabilities(100, "Trend Up") == (45, 30, 25)


def test_sigma_and_cone():
    assert rg.sigma_daily(100, 10000, 10) == pytest.approx(0.01)
    assert rg.sigma_daily(10, 10000, 15.8745) == pytest.approx(0.01, rel=1e-4)
    days = [date(2026, 12, 21) + timedelta(days=i) for i in range(20)]
    pts = rg.cone(10000, 0.01, days)
    assert len(pts) == 20
    assert (pts[3].low1, pts[3].high2) == pytest.approx((9800, 10400))


@pytest.mark.parametrize("shift", [0, -700, 700])
def test_scenarios_stay_on_the_right_side_of_spot(shift):
    data = daily_run(date(2026, 12, 18), 80)
    spot = data.c[-1] + shift
    levels = build_levels(data, spot, date(2026, 12, 21))
    bull, base, bear = rg.scenarios(levels, 10, "Range", 0.008, 1.0, 26500, 25000)
    assert bear.target_high < base.target_low < spot < base.target_high < bull.target_low
    assert bull.probability + base.probability + bear.probability == 100
    assert "26,500 call wall" in bull.triggers[0]
    assert "(R1)" in rg.scenarios(levels, 10, "Range", 0.008, None, None, None)[0].triggers[0]


def test_synthesis_and_watchpoints():
    data = daily_run(date(2026, 12, 18), 80)
    levels = build_levels(data, data.c[-1], date(2026, 12, 21))
    bias, comps, _ = rg.bias_score(rg.Inputs(**{**BULL, "advances": 0, "declines": 50}), weights())
    lines = rg.synthesis(levels, "Trend Up", bias, comps)
    assert len(lines) == 3 and "uptrend" in lines[0]
    assert "trend (above EMA 20/50/200)" in lines[1] and "breadth (0 up, 50 down)" in lines[1]
    assert "strongly positive" in lines[1]
    points = rg.watchpoints(levels, 26500, 25000, 25000, ["FOMC rate decision"], ["Crude +10%"])
    assert [p.title for p in points[:2]] == ["High-impact event today", "Active macro shock"] and len(points) == 3
    quiet = rg.watchpoints(levels, None, None, None, [], [])
    assert len(quiet) == 2 and {p.title.split()[0] for p in quiet} == {"Support", "Resistance"}
