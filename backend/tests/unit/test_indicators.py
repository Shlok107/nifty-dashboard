import random

import pytest

from app.analytics import indicators as ind

# StockCharts ChartSchool reference series
RSI_CLOSES = [
    44.34,
    44.09,
    44.15,
    43.61,
    44.33,
    44.83,
    45.10,
    45.42,
    45.84,
    46.08,
    45.89,
    46.03,
    45.61,
    46.28,
    46.28,
    46.00,
    46.03,
    46.41,
    46.22,
    45.64,
]
EMA_CLOSES = [22.27, 22.19, 22.08, 22.17, 22.18, 22.13, 22.23, 22.43, 22.24, 22.29, 22.15, 22.39, 22.38, 22.61, 23.36]


def walk(n=300, seed=7):
    rnd = random.Random(seed)
    c, h, lo = [100.0], [101.0], [99.0]
    for _ in range(n - 1):
        x = c[-1] * (1 + rnd.gauss(0, 0.01))
        h.append(max(x, c[-1]) + rnd.random())
        lo.append(min(x, c[-1]) - rnd.random())
        c.append(x)
    return h, lo, c


def test_sma():
    assert ind.sma([1, 2, 3, 4, 5], 3) == [None, None, 2, 3, 4]


def test_ema_reference_series():
    out = ind.ema(EMA_CLOSES, 10)
    assert out[:9] == [None] * 9
    assert out[9:] == pytest.approx([22.22, 22.21, 22.24, 22.27, 22.33, 22.52], abs=0.01)


def test_rsi_reference_series():
    out = ind.rsi(RSI_CLOSES, 14)
    assert out[:14] == [None] * 14
    assert out[14:] == pytest.approx([70.46, 66.25, 66.48, 69.35, 66.29, 57.92], abs=0.1)


def test_rsi_edges():
    assert ind.rsi(list(range(1, 30)))[-1] == 100
    assert ind.rsi(list(range(30, 1, -1)))[-1] == 0
    assert ind.rsi([5.0] * 30)[-1] == 50
    assert ind.rsi([5.0]) == [None]


def test_macd_lengths_and_identity():
    _, _, c = walk()
    line, sig, hist = ind.macd(c)
    assert len(line) == len(sig) == len(hist) == len(c)
    assert line[24] is None and line[25] is not None
    assert sig[32] is None and sig[33] is not None
    assert hist[-1] == pytest.approx(line[-1] - sig[-1])
    assert ind.macd([1.0] * 5)[2] == [None] * 5


def test_atr_constant_range_and_gap():
    assert ind.atr([11.0] * 20, [9.0] * 20, [10.0] * 20)[-1] == pytest.approx(2)
    assert ind.true_range([10, 15], [9, 14], [9.5, 14.5]) == [1, 5.5]  # the gap counts


def test_adx_shape_and_bounds():
    h, lo, c = walk()
    adx, pdi, mdi = ind.adx(h, lo, c)
    assert len(adx) == len(pdi) == len(mdi) == len(c)
    assert pdi[13] is None and pdi[14] is not None
    assert adx[26] is None and adx[27] is not None
    assert all(0 <= v <= 100 for s in (adx, pdi, mdi) for v in s if v is not None)
    assert ind.adx([1.0], [1.0], [1.0]) == ([None], [None], [None])


def test_adx_strong_uptrend():
    c = [100.0 + i for i in range(60)]
    adx, pdi, mdi = ind.adx([x + 0.5 for x in c], [x - 0.5 for x in c], c)
    assert adx[-1] == pytest.approx(100) and pdi[-1] > 60 and mdi[-1] == 0


def test_adx_flat_market_has_no_direction():
    adx, pdi, mdi = ind.adx([5.0] * 40, [5.0] * 40, [5.0] * 40)
    assert (adx[-1], pdi[-1], mdi[-1]) == (0, 0, 0)


def test_bollinger():
    up, mid, low = ind.bollinger([1, 2, 3, 4, 5], 5)
    assert mid[-1] == 3
    assert up[-1] - 3 == pytest.approx(2 * 2**0.5) and 3 - low[-1] == pytest.approx(2 * 2**0.5)
    assert up[:4] == [None] * 4
