"""Pivots, swings, round-number zones and the merged ladder."""

from collections.abc import Sequence
from datetime import date, datetime

from ..clock import IST
from ..schemas.m02_levels import Cpr, Level, Levels, PivotSet, Swing, Zone
from ..schemas.raw import Bars

CLUSTER_PCT = 0.15
NARROW_CPR_PCT = 0.25


def classic(h: float, lo: float, c: float) -> dict[str, float]:
    p = (h + lo + c) / 3
    return {
        "P": p,
        "R1": 2 * p - lo,
        "S1": 2 * p - h,
        "R2": p + (h - lo),
        "S2": p - (h - lo),
        "R3": h + 2 * (p - lo),
        "S3": lo - 2 * (h - p),
    }


def fibonacci(h: float, lo: float, c: float) -> dict[str, float]:
    p, out = (h + lo + c) / 3, {}
    out["P"] = p
    for n, ratio in enumerate((0.382, 0.618, 1.0), 1):
        out[f"R{n}"], out[f"S{n}"] = p + ratio * (h - lo), p - ratio * (h - lo)
    return out


def camarilla(h: float, lo: float, c: float) -> dict[str, float]:
    out = {}
    for n, divisor in enumerate((12, 6, 4, 2), 1):
        step = (h - lo) * 1.1 / divisor
        out[f"R{n}"], out[f"S{n}"] = c + step, c - step
    return out


def cpr(h: float, lo: float, c: float) -> Cpr:
    p = (h + lo + c) / 3
    bc = (h + lo) / 2
    tc = 2 * p - bc
    bc, tc = min(bc, tc), max(bc, tc)
    width = (tc - bc) / p * 100
    return Cpr(pivot=p, bc=bc, tc=tc, width_pct=width, narrow=width < NARROW_CPR_PCT)


def bar_date(t: int) -> date:
    return datetime.fromtimestamp(t, IST).date()


def _period_key(day: date, timeframe: str) -> tuple[int, ...]:
    if timeframe == "daily":
        return (day.toordinal(),)
    return tuple(day.isocalendar()[:2]) if timeframe == "weekly" else (day.year, day.month)


def pivot_set(daily: Bars, timeframe: str, session: date) -> PivotSet | None:
    """Pivots for `session`, from the last full day, week or month before the one that session is in."""
    current = _period_key(session, timeframe)
    keys = [_period_key(bar_date(t), timeframe) for t in daily.t]
    done = [k for k in keys if k < current]
    if not done:
        return None
    idx = [i for i, k in enumerate(keys) if k == done[-1]]
    h, lo, c = max(daily.h[i] for i in idx), min(daily.l[i] for i in idx), daily.c[idx[-1]]
    first, last = bar_date(daily.t[idx[0]]), bar_date(daily.t[idx[-1]])
    period = f"{first:%d %b %Y}" if first == last else f"{first:%d %b} – {last:%d %b %Y}"
    return PivotSet(
        timeframe=timeframe,
        period=period,
        high=h,
        low=lo,
        close=c,
        classic=classic(h, lo, c),
        fibonacci=fibonacci(h, lo, c),
        camarilla=camarilla(h, lo, c),
        cpr=cpr(h, lo, c),
    )


def swings(daily: Bars, window: int = 5, keep: int = 6) -> list[Swing]:
    """Fractals: the extreme of a `window`-bar span centred on the bar."""
    side, found = window // 2, []
    for kind, values, best in (("high", daily.h, max), ("low", daily.l, min)):
        hits = []
        for i in range(side, len(values) - side):
            span = values[i - side : i + side + 1]
            if values[i] == best(span) and span.count(values[i]) == 1:
                hits.append(Swing(kind=kind, date=bar_date(daily.t[i]).isoformat(), price=values[i]))
        found += hits[-keep:]
    return found


def psych_levels(spot: float, pct: float = 5.0) -> list[tuple[str, float]]:
    low, high = spot * (1 - pct / 100), spot * (1 + pct / 100)
    first = int(-(-low // 100))
    return [("Round 500" if n % 5 == 0 else "Round 100", n * 100.0) for n in range(first, int(high // 100) + 1)]


def cluster(levels: Sequence[Level], spot: float) -> list[Zone]:
    """Group levels within 0.15 % of the group's first price. Input and output are sorted high to low."""
    groups: list[list[Level]] = []
    for lv in levels:
        if groups and (groups[-1][0].price - lv.price) / spot * 100 <= CLUSTER_PCT:
            groups[-1].append(lv)
        else:
            groups.append([lv])
    zones = []
    for g in groups:
        mid = sum(x.price for x in g) / len(g)
        zones.append(
            Zone(
                low=g[-1].price,
                high=g[0].price,
                mid=mid,
                distance_pct=(mid - spot) / spot * 100,
                strength=len(g),
                labels=[f"{x.timeframe} {x.type}".strip() for x in g],
                significant=any(x.type != "Round 100" for x in g),
            )
        )
    return zones


def build_levels(daily: Bars, spot: float, session: date) -> Levels:
    pivots = [p for tf in ("daily", "weekly", "monthly") if (p := pivot_set(daily, tf, session))]
    swing_points = swings(daily)
    raw: list[tuple[str, str, float]] = []
    for p in pivots:
        raw += [(name, p.timeframe, v) for name, v in p.classic.items()]
        raw += [(f"Fib {name}", p.timeframe, v) for name, v in p.fibonacci.items() if name != "P"]
        raw += [(f"Cam {name}", p.timeframe, v) for name, v in p.camarilla.items()]
        raw += [("CPR TC", p.timeframe, p.cpr.tc), ("CPR BC", p.timeframe, p.cpr.bc)]
    raw += [(f"Swing {s.kind}", "", s.price) for s in swing_points]
    raw += [(name, "", v) for name, v in psych_levels(spot)]
    ladder = [
        Level(type=t, timeframe=tf, price=v, distance_pct=(v - spot) / spot * 100)
        for t, tf, v in sorted(raw, key=lambda r: -r[2])
    ]
    zones = cluster(ladder, spot)
    strong = [z for z in zones if z.significant]
    return Levels(
        spot=spot,
        for_session=session.isoformat(),
        pivots=pivots,
        swings=swing_points,
        ladder=ladder,
        zones=zones,
        nearest_support=next((z for z in strong if z.mid < spot), None),
        nearest_resistance=next((z for z in reversed(strong) if z.mid > spot), None),
    )
