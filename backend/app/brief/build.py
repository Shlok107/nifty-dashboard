"""Turns a Snapshot into the morning brief. Numbers are formatted here so text, HTML and JSON agree."""

from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel

from .. import clock
from ..schemas.m05_macro import MacroTile
from ..schemas.snapshot import Snapshot


class Fact(BaseModel):
    label: str
    value: str
    change: str = ""
    up: bool | None = None  # direction of `change`; None when flat or unknown


class ScenarioLine(BaseModel):
    name: str
    probability: int
    target: str
    invalidation: str


class Shock(BaseModel):
    label: str
    helps: list[str]
    hurts: list[str]


class Event(BaseModel):
    when: str
    title: str
    region: str
    impact: str
    confirmed: bool


class Headline(BaseModel):
    title: str
    link: str | None
    source: str
    region: str
    impact: str


class Brief(BaseModel):
    subject: str
    date: str
    mode: Literal["Live", "Partly cached", "Partly simulated", "Simulated"]
    mode_detail: str
    headline: list[Fact]
    regime: str
    bias: str
    contributors: list[str]
    synthesis: list[str]
    watchpoints: list[str]
    levels_title: str
    levels: list[Fact]
    scenarios: list[ScenarioLine]
    macro: list[Fact]
    shocks: list[Shock]
    calendar_title: str
    calendar: list[Event]
    news: list[Headline]
    sectors_title: str
    leaders: list[Fact]
    laggards: list[Fact]
    heavyweights: list[Fact]
    heavyweights_note: str
    dashboard_url: str | None
    disclaimer: str


def num(value: float | None, digits: int = 2) -> str:
    """Indian digit grouping: 12,34,567.89"""
    if value is None:
        return "n/a"
    whole, _, frac = f"{abs(value):.{digits}f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    while head:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    negative = value < 0 and float(f"{value:.{digits}f}") != 0
    return ("−" if negative else "") + tail + (f".{frac}" if frac else "")


def signed(value: float | None, digits: int = 2, suffix: str = "%") -> str:
    if value is None:
        return "n/a"
    text = num(value, digits)
    return ("+" if value > 0 and float(f"{value:.{digits}f}") else "") + text + suffix


def long_day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b %Y}"  # %-d does not exist on Windows


def short_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%a} {d.day} {d:%b}"


def fact(label: str, value: str, move: float | None = None, digits: int = 2, suffix: str = "%") -> Fact:
    if move is None:
        return Fact(label=label, value=value)
    return Fact(label=label, value=value, change=signed(move, digits, suffix), up=move > 0 if move else None)


def value_with_unit(tile: MacroTile) -> str:
    return num(tile.value) + ("%" if tile.unit == "%" else f" {tile.unit}" if tile.unit.startswith("USD") else "")


def _mode(snap: Snapshot) -> tuple[str, str]:
    metas = {m.title: m.meta for m in snap.modules}
    words = {"cached": "last good copy", "seeded": "simulated"}
    as_of = snap.modules[0].meta.as_of_ist
    prices = f"Prices as of {long_day(as_of)}, {as_of:%H:%M} IST."
    if snap.modules[0].meta.mode == "seeded":
        return "Simulated", f"{prices} No live source answered. Every number here is sample data, so do not act on it."
    notes = [f"{title}: {words[m.mode]}" for title, m in metas.items() if m.mode != "live"]
    notes += [f"{title}: older than expected" for title, m in metas.items() if m.is_stale]
    notes = list(dict.fromkeys(notes + [p for m in metas.values() for p in m.partial]))
    sources = ", ".join(sorted({m.source for m in metas.values()} - {"seed", "cache"}))
    detail = prices + (f" Sources: {sources}." if sources else "") + (f" {'; '.join(notes)}." if notes else "")
    if any("simulated" in n for n in notes):
        return "Partly simulated", detail
    return ("Partly cached" if notes else "Live"), detail


def build_brief(snap: Snapshot, dashboard_url: str = "") -> Brief:
    now: datetime = snap.generated_at_ist.astimezone(clock.IST)
    today = now.date()
    weekend = today.weekday() >= 5
    idx, lv, met, opt, mac, proj, summ, intl, dom, sec = (m.data for m in snap.modules)
    mode, detail = _mode(snap)

    close_day = short_day(snap.modules[0].meta.as_of_ist.date().isoformat())
    headline = [fact(f"Nifty 50, {close_day}", num(idx.ltp), idx.change_pct)]
    if weekend:
        headline.append(fact("Nifty this week", f"{num(idx.week.low, 0)}–{num(idx.week.high, 0)}", idx.week_change_pct))
    if mac.gift:
        headline.append(fact("GIFT Nifty gap", f"{num(mac.gift.last)} ({mac.gift.label})", mac.gift.gap_pct))
    headline.append(fact("India VIX", num(met.vix), met.vix_change_pct))
    flow_day = f", {short_day(met.flows_date)}" if met.flows_date else ""
    for name, value in (("FII", met.fii_net), ("DII", met.dii_net)):
        headline.append(Fact(label=f"{name} net cash{flow_day}", value=signed(value, 0, " cr")))

    daily = next(p for p in lv.pivots if p.timeframe == "daily")
    levels = [
        fact("CPR", f"{num(daily.cpr.bc)} – {num(daily.cpr.tc)}{' (narrow)' if daily.cpr.narrow else ''}"),
        *(fact(k, num(daily.classic[k])) for k in ("R2", "R1", "S1", "S2")),
    ]
    above = min((s.price for s in lv.swings if s.price > lv.spot), default=None)
    below = max((s.price for s in lv.swings if s.price < lv.spot), default=None)
    levels += [fact("Nearest swing above", num(above)), fact("Nearest swing below", num(below))]
    for label, walls in (("Call walls (resistance)", opt.call_walls), ("Put walls (support)", opt.put_walls)):
        levels.append(fact(label, ", ".join(num(w.strike, 0) for w in walls) or "n/a"))
    levels.append(fact("Max pain", num(opt.max_pain, 0)))
    if opt.band_low is not None and opt.band_high is not None:
        band = f"{num(opt.band_low, 0)}–{num(opt.band_high, 0)} (±{num(opt.move_iv, 0)})"
        levels.append(fact(f"Expected move to {short_day(opt.expiry)}", band))
    week = next(c for c in proj.cone if c.n == 5)
    levels.append(fact(f"Likely range to {short_day(week.date)} (68%)", f"{num(week.low1, 0)}–{num(week.high1, 0)}"))

    names = {s.key: s.name for s in sec.sectors}
    shocks = [
        Shock(
            label=row.label,
            helps=[names.get(c.sector, c.sector) for c in row.cells if c.score > 0],
            hurts=[names.get(c.sector, c.sector) for c in row.cells if c.score < 0],
        )
        for row in mac.shocks
        if row.active
    ]

    until = today + timedelta(days=8 if weekend else 0)
    events = [
        e
        for e in sorted(intl.calendar + dom.calendar, key=lambda e: (e.date, e.time_ist or "99"))
        if today.isoformat() <= e.date <= until.isoformat()
    ]
    rank = {"High": 0, "Med": 1, "Low": 2}
    # stable sorts: newest first inside each impact rating
    news = sorted(sorted(intl.news + dom.news, key=lambda n: n.time_ist, reverse=True), key=lambda n: rank[n.impact])

    def sector_move(row) -> float | None:
        return row.change_1w if weekend else row.change_1d

    ranked = sorted((s for s in sec.sectors if sector_move(s) is not None), key=sector_move, reverse=True)
    lines = [fact(s.name, num(s.last), sector_move(s)) for s in ranked]
    contributors = sorted(summ.components, key=lambda c: abs(c.contribution), reverse=True)[:3]
    bias = signed(summ.bias, 0, "")
    subject = f"Nifty 50 Morning Brief · {long_day(today)} · {summ.regime} · Bias {bias}"
    return Brief(
        subject=subject + (" · Simulated data" if mode == "Simulated" else ""),
        date=long_day(today),
        mode=mode,
        mode_detail=detail,
        headline=headline,
        regime=summ.regime,
        bias=bias,
        contributors=[f"{c.key.capitalize()} {signed(c.contribution, 0, '')} ({c.detail})" for c in contributors],
        synthesis=summ.synthesis,
        watchpoints=[f"{w.title}: {w.detail}" for w in summ.watchpoints[:3]],
        levels_title=f"Key levels for {short_day(lv.for_session)}",
        levels=levels,
        scenarios=[
            ScenarioLine(
                name=s.name.capitalize(),
                probability=s.probability,
                target=num(s.target_low, 0)
                if s.target_low == s.target_high
                else f"{num(s.target_low, 0)}–{num(s.target_high, 0)}",
                invalidation=s.invalidation,
            )
            for s in proj.scenarios
        ],
        macro=[
            fact(t.name, value_with_unit(t), t.change_pct)
            if t.change_bp is None
            else fact(t.name, value_with_unit(t), t.change_bp, 1, " bp")
            for t in mac.tiles
            if t.key != "silver"
        ],
        shocks=shocks,
        calendar_title="The week ahead (IST)" if weekend else "Today's calendar (IST)",
        calendar=[
            Event(
                when=f"{short_day(e.date)}, {e.time_ist or 'time n/a'}" if weekend else e.time_ist or "time n/a",
                title=e.title,
                region=e.region,
                impact=e.impact,
                confirmed=e.confirmed,
            )
            for e in events
        ],
        news=[
            Headline(title=n.title, link=n.link, source=n.source, region=n.region, impact=n.impact) for n in news[:5]
        ],
        sectors_title="Sectors this week" if weekend else f"Sectors, {close_day}",
        leaders=lines[:3],
        laggards=lines[3:][-3:][::-1],
        heavyweights=[
            fact(h.name, num(h.last), h.points, 1, " pts")
            for h in sorted(sec.heavyweights, key=lambda h: abs(h.points), reverse=True)[:5]
        ],
        heavyweights_note=f"The ten heaviest stocks moved Nifty by {signed(sec.points_sum, 1, '')} points. "
        f"The whole index moved {signed(sec.nifty_change, 1, '')}.",
        dashboard_url=dashboard_url if dashboard_url.startswith(("http://", "https://")) else None,
        disclaimer=summ.disclaimer,
    )
