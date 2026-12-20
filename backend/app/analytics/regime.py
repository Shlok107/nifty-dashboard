"""Bias score, regime, scenarios, cone, watchpoints and the written synthesis. All rules, no model."""

from collections.abc import Sequence
from datetime import date
from math import sqrt

from pydantic import BaseModel

from ..schemas.m02_levels import Levels, Zone
from ..schemas.m06_projections import ConePoint, Scenario
from ..schemas.m07_summary import BiasComponent, Regime, Watchpoint

DISCLAIMER = (
    "For information and education only. Not investment advice. The author is not a SEBI-registered "
    "investment adviser or research analyst. Data may be delayed or simulated."
)


class Inputs(BaseModel):
    """Everything the rules need. None = unavailable (or simulated while the index itself is live)."""

    spot: float
    ema20: float | None = None
    ema50: float | None = None
    ema200: float | None = None
    ema20_slope_pct: float | None = None  # change of EMA20 over 5 sessions
    rsi: float | None = None
    macd_hist: float | None = None
    atr: float | None = None
    adx: float | None = None
    adx_prev: float | None = None
    high20: float | None = None  # previous 20 sessions, without today
    low20: float | None = None
    advances: int | None = None
    declines: int | None = None
    pcr: float | None = None
    max_pain: float | None = None
    vix: float | None = None
    vix_change_pct: float | None = None
    flows_sum: float | None = None  # FII + DII, rupees crore
    flow_days: int = 0
    gift_gap_pct: float | None = None
    crude_pct: float | None = None
    usdinr_pct: float | None = None
    dxy_pct: float | None = None


def clamp(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def component_scores(i: Inputs) -> dict[str, tuple[float, str]]:
    """Each available component as (score in -1..1, plain-English detail)."""
    out: dict[str, tuple[float, str]] = {}

    emas = {n: v for n, v in ((20, i.ema20), (50, i.ema50), (200, i.ema200)) if v is not None}
    parts = [1.0 if i.spot > v else -1.0 for v in emas.values()]
    if i.ema20_slope_pct is not None:
        parts.append(clamp(i.ema20_slope_pct))
    if (s := _mean(parts)) is not None:
        above = [str(n) for n, v in emas.items() if i.spot > v]
        out["trend"] = s, f"above EMA {'/'.join(above)}" if above else "below every key EMA"

    parts = []
    if i.rsi is not None:
        parts.append(clamp((i.rsi - 50) / 20))
    if i.macd_hist is not None and i.atr:
        parts.append(clamp(i.macd_hist / (0.25 * i.atr)))
    if (s := _mean(parts)) is not None:
        out["momentum"] = s, f"RSI {i.rsi:.0f}" if i.rsi is not None else "MACD histogram"

    if i.advances is not None and i.declines is not None and i.advances + i.declines:
        out["breadth"] = ((i.advances - i.declines) / (i.advances + i.declines), f"{i.advances} up, {i.declines} down")

    if i.pcr is not None:
        pcr_score = clamp((i.pcr - 1) / 0.3)
        pain = clamp((i.max_pain - i.spot) / i.spot * 100) if i.max_pain else 0.0
        out["options"] = 0.7 * pcr_score + 0.3 * pain, f"PCR {i.pcr:.2f}"

    if i.vix is not None:
        out["volatility"] = (
            0.6 * clamp((16 - i.vix) / 6) + 0.4 * clamp(-(i.vix_change_pct or 0) / 10),
            f"India VIX {i.vix:.1f}",
        )

    if i.flows_sum is not None and i.flow_days:
        out["flows"] = (
            clamp(i.flows_sum / i.flow_days / 2000),
            f"FII+DII ₹{i.flows_sum:+,.0f} cr over {i.flow_days} session{'s' if i.flow_days > 1 else ''}",
        )

    parts = []
    for value, scale in ((i.gift_gap_pct, 0.5), (i.crude_pct, -3.0), (i.usdinr_pct, -0.5), (i.dxy_pct, -0.7)):
        if value is not None:
            parts.append(clamp(value / scale))
    if (s := _mean(parts)) is not None:
        gap = f"GIFT gap {i.gift_gap_pct:+.2f}%" if i.gift_gap_pct is not None else "crude, rupee and dollar"
        out["macro"] = s, gap
    return out


def bias_score(i: Inputs, weights: dict[str, float]) -> tuple[float, list[BiasComponent], list[str]]:
    """Weighted sum scaled to ±100. Missing components drop out and the rest are re-weighted."""
    scores = component_scores(i)
    used = {k: w for k, w in weights.items() if k in scores and w > 0}
    total = sum(used.values())
    comps = [
        BiasComponent(
            key=k,
            weight=w / total,
            score=scores[k][0],
            contribution=100 * w / total * scores[k][0],
            detail=scores[k][1],
        )
        for k, w in used.items()
    ]
    bias = clamp(sum(c.contribution for c in comps), -100, 100)
    return bias, comps, [k for k in weights if k not in used]


def classify_regime(i: Inputs, bias: float) -> Regime:
    if i.vix is not None and (i.vix >= 20 or ((i.vix_change_pct or 0) >= 10 and bias < -20)):
        return "Risk-Off"
    if i.adx is not None and i.adx_prev is not None and i.adx > i.adx_prev:
        if i.high20 is not None and i.spot > i.high20:
            return "Breakout"
        if i.low20 is not None and i.spot < i.low20:
            return "Breakdown"
    if i.adx is not None and i.adx >= 25 and i.ema20 is not None and i.ema50 is not None:
        if i.spot > max(i.ema20, i.ema50):
            return "Trend Up"
        if i.spot < min(i.ema20, i.ema50):
            return "Trend Down"
    return "Range"


def sigma_daily(atr: float | None, spot: float, atm_iv_pct: float | None) -> float:
    return max((atr or 0) / spot, (atm_iv_pct or 0) / 100 / sqrt(252))


def cone(spot: float, sigma: float, dates: Sequence[date]) -> list[ConePoint]:
    out = []
    for n, day in enumerate(dates, 1):
        m = sigma * sqrt(n)
        out.append(
            ConePoint(
                n=n,
                date=day.isoformat(),
                low1=spot * (1 - m),
                high1=spot * (1 + m),
                low2=spot * (1 - 2 * m),
                high2=spot * (1 + 2 * m),
            )
        )
    return out


def probabilities(bias: float, regime: Regime) -> tuple[int, int, int]:
    """(bull, base, bear) in whole percent, always summing to 100."""
    bull, bear = 25 + 0.2 * max(bias, 0), 25 + 0.2 * max(-bias, 0)
    if regime == "Range":
        bull, bear = bull - 5, bear - 5
    b, s = round(clamp(bull, 10, 70)), round(clamp(bear, 10, 70))
    return b, 100 - b - s, s


def scenarios(
    levels: Levels,
    bias: float,
    regime: Regime,
    sigma: float,
    pcr: float | None,
    call_wall: float | None,
    put_wall: float | None,
) -> list[Scenario]:
    spot = levels.spot
    daily = next(p for p in levels.pivots if p.timeframe == "daily").classic
    reach = sigma * sqrt(5)
    # R1/S1 can sit on the wrong side of spot after a big move; fall back to one daily sigma
    r1 = daily["R1"] if daily["R1"] > spot else spot * (1 + sigma)
    s1 = daily["S1"] if daily["S1"] < spot else spot * (1 - sigma)

    def target(zones: list[Zone], fallback: float) -> float:
        # ignore clusters further away than a 2-sigma week
        return next((z.mid for z in zones if abs(z.mid / spot - 1) <= 2 * reach), fallback)

    strong = [z for z in levels.zones if z.significant]
    bull_target = target([z for z in reversed(strong) if z.mid > r1 * 1.0005], max(spot * (1 + reach), r1 * 1.001))
    bear_target = target([z for z in strong if z.mid < s1 * 0.9995], min(spot * (1 - reach), s1 * 0.999))
    p_bull, p_base, p_bear = probabilities(bias, regime)
    pcr_up = " with PCR above 1.1" if pcr is not None else ""
    pcr_down = " with PCR below 0.8" if pcr is not None else ""
    up, down = call_wall or r1, put_wall or s1
    return [
        Scenario(
            name="bull",
            probability=p_bull,
            target_low=bull_target,
            target_high=bull_target,
            invalidation=f"Close below {s1:,.0f}",
            triggers=[
                f"Close above {up:,.0f}{' call wall' if call_wall else ' (R1)'}{pcr_up}",
                f"Holds above the daily pivot {daily['P']:,.0f}",
                "India VIX flat or falling",
            ],
        ),
        Scenario(
            name="base",
            probability=p_base,
            target_low=s1,
            target_high=r1,
            invalidation=f"Close outside {s1:,.0f}–{r1:,.0f}",
            triggers=[f"Price keeps turning back inside {s1:,.0f}–{r1:,.0f}", "ADX stays below 25"],
        ),
        Scenario(
            name="bear",
            probability=p_bear,
            target_low=bear_target,
            target_high=bear_target,
            invalidation=f"Close above {r1:,.0f}",
            triggers=[
                f"Close below {down:,.0f}{' put wall' if put_wall else ' (S1)'}{pcr_down}",
                f"Fails to regain the daily pivot {daily['P']:,.0f}",
                "India VIX rising more than 5% in a day",
            ],
        ),
    ]


REGIME_TEXT: dict[str, str] = {
    "Risk-Off": "Volatility is elevated, so wide swings are more likely and levels hold less reliably.",
    "Breakout": "Nifty has closed above its 20-session range while trend strength is rising.",
    "Breakdown": "Nifty has closed below its 20-session range while trend strength is rising.",
    "Trend Up": "Nifty is in an uptrend: price is above its 20- and 50-day averages and ADX is 25 or more.",
    "Trend Down": "Nifty is in a downtrend: price is below its 20- and 50-day averages and ADX is 25 or more.",
    "Range": "Nifty is range-bound: no strong trend and no confirmed break of the 20-session range.",
}


def synthesis(levels: Levels, regime: Regime, bias: float, comps: Sequence[BiasComponent]) -> list[str]:
    tone = (
        "strongly positive"
        if bias >= 50
        else "mildly positive"
        if bias >= 15
        else "strongly negative"
        if bias <= -50
        else "mildly negative"
        if bias <= -15
        else "neutral"
    )
    lines = [REGIME_TEXT[regime]]
    ranked = sorted(comps, key=lambda c: abs(c.contribution), reverse=True)
    ups = next((c for c in ranked if c.contribution > 0.5), None)
    downs = next((c for c in ranked if c.contribution < -0.5), None)
    text = f"The bias score is {bias:+.0f}, which reads as {tone}."
    if ups:
        text += f" The biggest support is {ups.key} ({ups.detail})."
    if downs:
        text += f" The biggest drag is {downs.key} ({downs.detail})."
    lines.append(text)
    s, r = levels.nearest_support, levels.nearest_resistance
    if s and r:
        lines.append(
            f"The nearest support is around {s.mid:,.0f} ({s.distance_pct:+.2f}%) and the nearest resistance "
            f"around {r.mid:,.0f} ({r.distance_pct:+.2f}%)."
        )
    return lines


def watchpoints(
    levels: Levels,
    call_wall: float | None,
    put_wall: float | None,
    max_pain: float | None,
    events_today: Sequence[str],
    active_shocks: Sequence[str],
    top: int = 3,
) -> list[Watchpoint]:
    """Ranked by urgency: scheduled events and live shocks first, then levels by distance from spot."""
    spot = levels.spot
    ranked: list[tuple[float, Watchpoint]] = []
    if events_today:
        ranked.append((-2, Watchpoint(title="High-impact event today", detail="; ".join(events_today[:3]))))
    if active_shocks:
        ranked.append((-1, Watchpoint(title="Active macro shock", detail=", ".join(active_shocks))))

    def add(title: str, price: float, detail: str) -> None:
        dist = (price - spot) / spot * 100
        ranked.append((abs(dist), Watchpoint(title=title, detail=f"{detail} ({dist:+.2f}% from spot)")))

    for name, zone in (("Support", levels.nearest_support), ("Resistance", levels.nearest_resistance)):
        if zone:
            count = f"{zone.strength} levels overlap" if zone.strength > 1 else zone.labels[0]
            add(f"{name} near {zone.mid:,.0f}", zone.mid, count)
    if call_wall:
        add(f"Call wall at {call_wall:,.0f}", call_wall, "Largest call open interest above spot")
    if put_wall:
        add(f"Put wall at {put_wall:,.0f}", put_wall, "Largest put open interest below spot")
    if max_pain and abs(max_pain - spot) / spot >= 0.005:
        add(f"Max pain at {max_pain:,.0f}", max_pain, "Price can drift toward it near expiry")
    return [w for _, w in sorted(ranked, key=lambda x: x[0])[:top]]
