def pct_change(now: float, then: float | None) -> float | None:
    return (now / then - 1) * 100 if then else None


def relative_strength(sector_pct: float | None, nifty_pct: float | None) -> float | None:
    """(1 + sector) / (1 + Nifty) - 1, in percent."""
    if sector_pct is None or nifty_pct is None:
        return None
    return ((1 + sector_pct / 100) / (1 + nifty_pct / 100) - 1) * 100


def points_contribution(weight_pct: float, stock_pct: float, nifty_prev_close: float) -> float:
    return weight_pct / 100 * stock_pct / 100 * nifty_prev_close


def range_position(low: float, high: float, value: float) -> float:
    return min(1.0, max(0.0, (value - low) / (high - low))) if high > low else 0.5
