"""Indicators on plain float lists. Warm-up values are None, so charts and tiles never show half-formed numbers."""

from collections.abc import Sequence
from math import sqrt

Series = list[float | None]


def sma(values: Sequence[float], n: int) -> Series:
    out: Series = [None] * len(values)
    total = 0.0
    for i, v in enumerate(values):
        total += v - (values[i - n] if i >= n else 0.0)
        if i >= n - 1:
            out[i] = total / n
    return out


def _smooth(values: Sequence[float], n: int, alpha: float) -> Series:
    """Exponential smoothing seeded with the simple average of the first n values."""
    out: Series = [None] * len(values)
    if len(values) < n:
        return out
    prev = sum(values[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        prev += alpha * (values[i] - prev)
        out[i] = prev
    return out


def ema(values: Sequence[float], n: int) -> Series:
    return _smooth(values, n, 2 / (n + 1))


def wilder(values: Sequence[float], n: int) -> Series:
    return _smooth(values, n, 1 / n)


def rsi(closes: Sequence[float], n: int = 14) -> Series:
    if len(closes) < 2:
        return [None] * len(closes)
    moves = [b - a for a, b in zip(closes, closes[1:], strict=False)]
    gains = wilder([max(m, 0.0) for m in moves], n)
    losses = wilder([max(-m, 0.0) for m in moves], n)
    out: Series = [None]
    for g, ls in zip(gains, losses, strict=True):
        if g is None or ls is None:
            out.append(None)
        elif g + ls == 0:
            out.append(50.0)
        else:
            out.append(100 * g / (g + ls))
    return out


def macd(closes: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[Series, Series, Series]:
    line: Series = [
        None if a is None or b is None else a - b for a, b in zip(ema(closes, fast), ema(closes, slow), strict=True)
    ]
    known = [v for v in line if v is not None]
    pad: Series = [None] * (len(line) - len(known))
    sig = pad + ema(known, signal)
    hist: Series = [None if a is None or b is None else a - b for a, b in zip(line, sig, strict=True)]
    return line, sig, hist


def true_range(h: Sequence[float], lo: Sequence[float], c: Sequence[float]) -> list[float]:
    return [h[i] - lo[i] if i == 0 else max(h[i], c[i - 1]) - min(lo[i], c[i - 1]) for i in range(len(c))]


def atr(h: Sequence[float], lo: Sequence[float], c: Sequence[float], n: int = 14) -> Series:
    return wilder(true_range(h, lo, c), n)


def adx(h: Sequence[float], lo: Sequence[float], c: Sequence[float], n: int = 14) -> tuple[Series, Series, Series]:
    """Returns (ADX, +DI, -DI)."""
    size = len(c)
    if size < 2:
        return [None] * size, [None] * size, [None] * size
    plus, minus = [], []
    for i in range(1, size):
        up, down = h[i] - h[i - 1], lo[i - 1] - lo[i]
        plus.append(up if up > down and up > 0 else 0.0)
        minus.append(down if down > up and down > 0 else 0.0)
    tr = wilder(true_range(h, lo, c)[1:], n)
    pdi: Series = [None]
    mdi: Series = [None]
    dx: list[float] = []
    for t, p, m in zip(tr, wilder(plus, n), wilder(minus, n), strict=True):
        if t is None or p is None or m is None:
            pdi.append(None)
            mdi.append(None)
            continue
        pdi.append(100 * p / t if t else 0.0)
        mdi.append(100 * m / t if t else 0.0)
        dx.append(100 * abs(p - m) / (p + m) if p + m else 0.0)
    return [None] * (size - len(dx)) + wilder(dx, n), pdi, mdi


def bollinger(closes: Sequence[float], n: int = 20, k: float = 2.0) -> tuple[Series, Series, Series]:
    """Returns (upper, middle, lower) with the population standard deviation."""
    mid = sma(closes, n)
    upper: Series = [None] * len(closes)
    lower: Series = [None] * len(closes)
    for i, m in enumerate(mid):
        if m is not None:
            sd = sqrt(sum((x - m) ** 2 for x in closes[i - n + 1 : i + 1]) / n)
            upper[i], lower[i] = m + k * sd, m - k * sd
    return upper, mid, lower
