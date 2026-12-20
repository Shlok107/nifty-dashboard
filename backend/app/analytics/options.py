"""Option-chain maths. Expected move uses calendar days, as the spec defines."""

from collections.abc import Sequence
from math import sqrt

from pydantic import BaseModel

from ..schemas.m04_options import Wall
from ..schemas.raw import ChainRow


def _ratio(puts: float, calls: float) -> float | None:
    return puts / calls if calls else None


def pcr_oi(rows: Sequence[ChainRow]) -> float | None:
    return _ratio(sum(r.pe.oi for r in rows), sum(r.ce.oi for r in rows))


def pcr_volume(rows: Sequence[ChainRow]) -> float | None:
    return _ratio(sum(r.pe.volume for r in rows), sum(r.ce.volume for r in rows))


def pcr_oi_change(rows: Sequence[ChainRow]) -> float | None:
    """Only meaningful when both sides added OI on the day; otherwise the sign of the ratio misleads."""
    puts, calls = sum(r.pe.oi_change for r in rows), sum(r.ce.oi_change for r in rows)
    return puts / calls if puts > 0 and calls > 0 else None


def max_pain(rows: Sequence[ChainRow]) -> float | None:
    if not any(r.ce.oi or r.pe.oi for r in rows):
        return None

    def pain(k: float) -> float:
        return sum(r.ce.oi * max(0.0, k - r.strike) + r.pe.oi * max(0.0, r.strike - k) for r in rows)

    return min((r.strike for r in rows), key=pain)


def atm_row(rows: Sequence[ChainRow], spot: float) -> ChainRow:
    return min(rows, key=lambda r: abs(r.strike - spot))


def atm_iv(row: ChainRow) -> float | None:
    """Percent. NSE sends 0 when it could not compute an IV, so zeros are ignored."""
    ivs = [s.iv for s in (row.ce, row.pe) if s.iv]
    return sum(ivs) / len(ivs) if ivs else None


def straddle_price(row: ChainRow) -> float | None:
    return row.ce.ltp + row.pe.ltp if row.ce.ltp and row.pe.ltp else None


def expected_move(spot: float, iv_pct: float, days: float) -> float:
    return spot * iv_pct / 100 * sqrt(days / 365)


def expected_move_straddle(straddle: float) -> float:
    return 0.85 * straddle


def oi_walls(rows: Sequence[ChainRow], spot: float, top: int = 3) -> tuple[list[Wall], list[Wall]]:
    calls = sorted((r for r in rows if r.strike > spot and r.ce.oi), key=lambda r: -r.ce.oi)[:top]
    puts = sorted((r for r in rows if r.strike < spot and r.pe.oi), key=lambda r: -r.pe.oi)[:top]
    return [Wall(strike=r.strike, oi=r.ce.oi) for r in calls], [Wall(strike=r.strike, oi=r.pe.oi) for r in puts]


class Leg(BaseModel):
    strike: float
    kind: str  # "CE" | "PE"
    side: int  # +1 buy, -1 sell
    lots: int
    premium: float


class Payoff(BaseModel):
    breakevens: list[float]
    max_profit: float | None  # None = unlimited
    max_loss: float | None


def payoff_at(legs: Sequence[Leg], price: float, lot_size: int) -> float:
    total = 0.0
    for g in legs:
        intrinsic = max(0.0, price - g.strike if g.kind == "CE" else g.strike - price)
        total += g.side * (intrinsic - g.premium) * g.lots * lot_size
    return total


def payoff(legs: Sequence[Leg], lot_size: int) -> Payoff:
    """Expiry payoff is piecewise linear, so extremes sit at 0, at a strike, or run off above the top strike."""
    xs = sorted({0.0, *(g.strike for g in legs)})
    ys = [payoff_at(legs, x, lot_size) for x in xs]
    slope = sum(g.side * g.lots * lot_size for g in legs if g.kind == "CE")
    breakevens = [x for x, y in zip(xs, ys, strict=True) if y == 0 and x > 0]
    for (x1, y1), (x2, y2) in zip(zip(xs, ys, strict=True), list(zip(xs, ys, strict=True))[1:], strict=False):
        if y1 * y2 < 0:
            breakevens.append(x1 + (x2 - x1) * -y1 / (y2 - y1))
    if slope and -ys[-1] / slope > 0:
        breakevens.append(xs[-1] - ys[-1] / slope)
    return Payoff(
        breakevens=sorted(breakevens),
        max_profit=None if slope > 0 else max(ys),
        max_loss=None if slope < 0 else min(ys),
    )
