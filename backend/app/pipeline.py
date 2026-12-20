"""Wires providers into analytics and produces the Snapshot that the API, UI and email all read."""

import asyncio
import json
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any

from . import clock
from .analytics import indicators, levels, macro, news, options, regime, sectors
from .cache import atomic_write
from .providers import seed
from .providers.base import Fetched, Provider, ProviderChain, Unavailable, is_stale, meta_for
from .schemas import raw
from .schemas.m01_index import Candle, IndexStats, Range, Timeframe
from .schemas.m03_metrics import MaRow, Metrics
from .schemas.m04_options import ExpiryInfo, OptionsData, StrikeRow
from .schemas.m05_macro import GiftGap, Macro, MacroTile
from .schemas.m06_projections import Projections
from .schemas.m07_summary import Summary
from .schemas.m08_international import CalendarEvent, International
from .schemas.m09_domestic import Domestic
from .schemas.m10_sectors import Heavyweight, SectorRow, Sectors
from .schemas.meta import Meta, Mode
from .schemas.snapshot import (
    BriefStatus,
    ChartData,
    DomesticModule,
    IndexStatsModule,
    InternationalModule,
    LevelsModule,
    MacroModule,
    MetricsModule,
    OptionsModule,
    ProjectionsModule,
    SectorsModule,
    Snapshot,
    SummaryModule,
)
from .settings import APP_VERSION, FIXTURES, Settings
from .store import Store

log = logging.getLogger(__name__)

NIFTY, VIX = "^NSEI", "^INDIAVIX"
YAHOO_DELAY = 20 * 60  # ~15 min exchange delay plus the 5-minute bar still forming
TTL_STOCKS, TTL_DAILY, TTL_INDICES, TTL_CHAIN = 180, 900, 120, 180
TTL_EOD, TTL_GIFT, TTL_NEWS, TTL_HOLIDAYS = 1800, 300, 600, 86400
CONE_SESSIONS = 20
CHART_ROWS: dict[str, int] = {"1M": 22, "6M": 126, "1Y": 252}


@lru_cache
def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def worst(*modes: Mode) -> Mode:
    return max(modes, key=("live", "cached", "seeded").index)


def rounded(value: Any, digits: int = 2) -> Any:
    """Round every float once, at the edge. NaN and infinity become null because JSON has neither."""
    if isinstance(value, float):
        return round(value, digits) if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: rounded(v, digits) for k, v in value.items()}
    if isinstance(value, list):
        return [rounded(v, digits) for v in value]
    return value


def merge_today(daily: raw.Bars, intra: raw.Bars | None, daily_fetched: datetime) -> tuple[raw.Bars, bool]:
    """Fold today's 5-minute bars into the daily series. Returns (bars, whether intraday was used).

    Once a daily bar was fetched after the session settled it is the official close and wins."""
    if not intra or not len(intra):
        return daily, False
    day = levels.bar_date(intra.t[-1])
    idx = [i for i, t in enumerate(intra.t) if levels.bar_date(t) == day]
    agg = {
        "t": int(clock.at(day, time()).timestamp()),
        "o": intra.o[idx[0]],
        "h": max(intra.h[i] for i in idx),
        "l": min(intra.l[i] for i in idx),
        "c": intra.c[-1],
        "v": sum(intra.v[i] for i in idx),
    }
    last = levels.bar_date(daily.t[-1]) if len(daily) else None
    if last is None or day > last:
        return raw.Bars(**{k: [*getattr(daily, k), agg[k]] for k in "tohlcv"}), True
    if day < last or daily_fetched >= clock.at(day, time(15, 45)):
        return daily, False
    out = daily.model_copy(deep=True)
    out.c[-1] = agg["c"]
    out.h[-1], out.l[-1] = max(out.h[-1], agg["h"]), min(out.l[-1], agg["l"])
    out.v[-1] = max(out.v[-1], agg["v"])
    return out, True


def resample(bars: raw.Bars, key: Callable[[int], Any]) -> raw.Bars:
    out, current = raw.Bars(), object()
    for i, t in enumerate(bars.t):
        if (k := key(t)) != current:
            current = k
            for name in "tohlcv":
                getattr(out, name).append(getattr(bars, name)[i])
        else:
            out.h[-1], out.l[-1] = max(out.h[-1], bars.h[i]), min(out.l[-1], bars.l[i])
            out.c[-1], out.v[-1] = bars.c[i], out.v[-1] + bars.v[i]
    return out


@dataclass
class Base:
    """The Nifty series everything else hangs off."""

    daily: raw.Bars
    used_intraday: bool
    mode: Mode
    meta: Meta

    @property
    def spot(self) -> float:
        return self.daily.c[-1]

    @property
    def day(self) -> date:
        return levels.bar_date(self.daily.t[-1])


class Pipeline:
    def __init__(self, settings: Settings, store: Store, live: Any | None = None) -> None:
        self.s, self.store = settings, store
        self.live = live if settings.data_mode == "auto" else None
        self.chain = ProviderChain(settings.data_dir)
        self.snapshot: Snapshot | None = None
        self.built_at: datetime | None = None  # when the last build started
        self._lock = asyncio.Lock()
        self._path = settings.data_dir / "snapshot.json"
        m = fixture("sector_map.json")
        self.sector_map, self.macro_map = m["sectors"], m["macro"]
        self.weights = fixture("nifty_weights.json")
        self.stock_symbols = [r["yahoo"] for r in self.sector_map if r["yahoo"]] + [
            w["yahoo"] for w in self.weights["weights"]
        ]

    # ---------- fetching ----------

    def _providers(self, *calls: tuple[str, str, tuple]) -> list[Provider]:
        """(source, method, args) for every source that is switched on."""
        out: list[Provider] = []
        for source, method, args in calls:
            client = getattr(self.live, source, None)
            if client is not None:
                fn = getattr(client, method)
                out.append((source, lambda fn=fn, args=args: fn(*args)))
        return out

    async def _get(
        self,
        group: str,
        calls: list[tuple[str, str, tuple]],
        model,
        now: datetime,
        ttl: float,
        seed_fn=None,
        force=False,
        **kw,
    ) -> Fetched:
        return await self.chain.get(group, self._providers(*calls), model, now, ttl, seed_fn, force, **kw)

    async def _base(self, now: datetime, force: bool) -> tuple[Fetched, Fetched, Base]:
        daily_symbols = [NIFTY, VIX, *self.stock_symbols, *(m["yahoo"] for m in self.macro_map)]
        daily, intra = await asyncio.gather(
            self._get("daily", [("yahoo", "daily", (daily_symbols,))], raw.BarSet, now, TTL_DAILY, seed.daily, force),
            self._get(
                "intraday",
                [("yahoo", "intraday", ([NIFTY, VIX], "5d"))],
                raw.BarSet,
                now,
                self.s.poll_open_seconds - 5,
                seed.intraday,
                force,
            ),
        )
        nifty = daily.payload.bars[NIFTY]
        if intra.mode == "seeded" and daily.mode != "seeded":
            # simulated minutes must follow the real daily bar, and never feed the price
            intra = seed.intraday(nifty)
        usable = intra if worst(intra.mode, daily.mode) != "seeded" or daily.mode == "seeded" else None
        bars, used = merge_today(nifty, usable.payload.bars.get(NIFTY) if usable else None, daily.fetched_at)
        day = levels.bar_date(bars.t[-1])
        as_of = clock.at(day, clock.CLOSE)
        if used:
            as_of = datetime.fromtimestamp(intra.payload.bars[NIFTY].t[-1] + 300, clock.IST)
        source = intra if used else daily
        mode = worst(intra.mode, daily.mode) if used else daily.mode
        shown = replace(source, as_of=min(as_of, now), mode=mode)
        return daily, intra, Base(bars, used, mode, meta_for(shown, now, self.s.poll_open_seconds, YAHOO_DELAY))

    async def _chain_for(self, expiry: date, spot: float, now: datetime, force: bool) -> Fetched[raw.OptionChain]:
        return await self._get(
            f"chain-{expiry.isoformat()}",
            [("nse", "option_chain", (expiry,)), ("upstox", "option_chain", (expiry,))],
            raw.OptionChain,
            now,
            TTL_CHAIN,
            lambda: seed.option_chain(spot, expiry, clock.days_to_expiry(expiry, now)),
            force,
        )

    async def _expiries(self, now: datetime, force: bool) -> list[date]:
        start = clock.expiries(now, 1)[0]
        try:
            got = await self._get(
                "expiries", [("nse", "expiries", ())], raw.Expiries, now, TTL_HOLIDAYS / 4, None, force
            )
            dates = [d for d in got.payload.dates if d > now.date() or (d == now.date() and now.time() < clock.CLOSE)]
            if dates and dates[0] <= start + timedelta(days=7):
                return dates[:8]
        except Unavailable:
            pass
        return clock.expiries(now, 6)

    async def _refresh_holidays(self, now: datetime) -> None:
        if self.live is None or getattr(self.live, "nse", None) is None:
            return
        try:
            await self.chain.get(
                "holidays", self._providers(("nse", "holidays", (self.s.data_dir,))), raw.Expiries, now, TTL_HOLIDAYS
            )
        except Unavailable:
            pass

    # ---------- building ----------

    async def build(self, force: bool = False) -> Snapshot:
        """One build at a time. Callers that only need fresh data wait for the one in progress."""
        async with self._lock:
            self.built_at = now = clock.now()
            snap = Snapshot.model_validate(rounded((await self._build(now, force)).model_dump()))
            await asyncio.to_thread(self._archive, snap, now)
            await asyncio.to_thread(atomic_write, self._path, snap.model_dump_json())
            self.snapshot = snap
            return snap

    async def show_seeded(self) -> None:
        """Something to show at once on a first start. It is never saved, and the live build replaces it."""
        offline = Pipeline(self.s.model_copy(update={"data_mode": "seeded"}), self.store)
        snap = await offline._build(clock.now(), False)
        self.snapshot = Snapshot.model_validate(rounded(snap.model_dump()))
        self.snapshot.next_poll_seconds = 5

    async def _build(self, now: datetime, force: bool) -> Snapshot:
        await self._refresh_holidays(now)
        daily, _, base = await self._base(now, force)
        spot = base.spot
        expiry_list = await self._expiries(now, force)
        futures_expiry = next(d for d in clock.expiries(now, 8) if clock.is_monthly(d))
        stocks, idx, turn, flows, fii_fut, gift, batch, chain, fut = await asyncio.gather(
            self._get(
                "stocks",
                [("yahoo", "intraday", (self.stock_symbols, "1d"))],
                raw.BarSet,
                now,
                TTL_STOCKS,
                lambda: seed._fetched(raw.BarSet(bars={})),
                force,
            ),
            self._get("indices", [("nse", "indices", ())], raw.Indices, now, TTL_INDICES, seed.indices, force),
            self._get("turnover", [("nse", "turnover", ())], raw.Turnover, now, TTL_INDICES, seed.turnover, force),
            self._get("cash_flows", [("nse", "cash_flows", ())], raw.CashFlows, now, TTL_EOD, seed.cash_flows, force),
            self._get(
                "fii_futures", [("nse", "fii_futures", (now,))], raw.FiiFutures, now, TTL_EOD, seed.fii_futures, force
            ),
            self._get("gift", [("nse", "gift", ())], raw.GiftNifty, now, TTL_GIFT, seed.gift, force),
            self._get("news", [("rss", "news", (now,))], raw.NewsBatch, now, TTL_NEWS, seed.news, force),
            self._chain_for(expiry_list[0], spot, now, force),
            self._get(
                "futures",
                [("nse", "futures", ())],
                raw.FuturesQuote,
                now,
                TTL_INDICES,
                lambda: self._futures_estimate(spot, futures_expiry, now),
                force,
                keep_last_good=False,
            ),
        )

        def usable(f: Fetched) -> bool:
            """Simulated parts never influence conclusions drawn from real prices."""
            return f.mode != "seeded" or base.mode == "seeded"

        index_mod, prev_close = self._index_stats(base, idx, turn, fut, now)
        session = clock.upcoming_session(now)
        lv = levels.build_levels(base.daily, spot, session)
        opt = self._options_data(chain.payload, expiry_list, now)
        metrics = self._metrics(base, daily, idx, flows, fii_fut)
        macro_data, macro_meta = self._macro(daily, gift, base, now)
        calendar = self._calendar(now)

        ind = self._bias_inputs(
            base,
            metrics,
            idx if usable(idx) else None,
            opt if usable(chain) else None,
            metrics.flow_days if usable(flows) else 0,
            macro_data,
            gift if usable(gift) else None,
            now,
        )
        bias, comps, excluded = regime.bias_score(ind, self.s.bias_weights)
        state = regime.classify_regime(ind, bias)
        o = opt if usable(chain) else None
        call_wall = o.call_walls[0].strike if o and o.call_walls else None
        put_wall = o.put_walls[0].strike if o and o.put_walls else None
        sigma = regime.sigma_daily(metrics.atr14, spot, o.atm_iv if o else None)
        today_events = [e.title for e in calendar if e.date == now.date().isoformat() and e.impact == "High"]
        shocks = [r.label for r in macro_data.shocks if r.active]
        summary = Summary(
            bias=bias,
            regime=state,
            components=comps,
            excluded=excluded,
            synthesis=regime.synthesis(lv, state, bias, comps),
            watchpoints=regime.watchpoints(lv, call_wall, put_wall, o.max_pain if o else None, today_events, shocks),
            disclaimer=regime.DISCLAIMER,
        )
        projections = Projections(
            spot=spot,
            sigma_daily_pct=sigma * 100,
            cone=regime.cone(spot, sigma, self._sessions_after(base.day)),
            scenarios=regime.scenarios(lv, bias, state, sigma, o.pcr_oi if o else None, call_wall, put_wall),
            disclaimer=regime.DISCLAIMER,
        )

        def part(label: str, f: Fetched) -> list[str]:
            if f.mode == "live" or worst(f.mode, base.mode) == base.mode:
                return []
            return [f"{label}: {'simulated' if f.mode == 'seeded' else 'last good copy'}"]

        idx_part, chain_part = part("Breadth", idx), part("Option chain", chain)
        flow_part = part("FII/DII flows", flows)
        left_out = [f"Not used in the score: {', '.join(excluded)}"] if excluded else []

        def derived(partial: list[str]) -> Meta:
            return base.meta.model_copy(update={"partial": partial})

        news_items = [news.enrich(i) for i in news.dedupe(batch.payload.items)]
        news_meta = meta_for(batch, now, TTL_NEWS)
        domestic = [i for i in news_items if i.region == "India"]
        sector_data, sector_meta = self._sectors(base, daily, stocks, idx, prev_close, now)

        return Snapshot(
            generated_at_ist=now,
            market_status=clock.market_status(now),
            next_poll_seconds=clock.poll_interval(now),
            app_version=APP_VERSION,
            brief=self.brief_status(now),
            modules=[
                IndexStatsModule(
                    id=1,
                    title="Nifty 50 Index Statistics",
                    data=index_mod,
                    meta=derived(idx_part + part("Turnover", turn)),
                ),
                LevelsModule(id=2, title="Critical Support & Resistance", data=lv, meta=derived([])),
                MetricsModule(
                    id=3,
                    title="Key Metrics",
                    data=metrics,
                    meta=derived(part("P/E, P/B, yield", idx) + flow_part + part("FII futures", fii_fut)),
                ),
                OptionsModule(id=4, title="Options Key Data", data=opt, meta=meta_for(chain, now, TTL_CHAIN, 300)),
                MacroModule(id=5, title="Critical Macro Inputs", data=macro_data, meta=macro_meta),
                ProjectionsModule(
                    id=6, title="Projections & Next Likely Moves", data=projections, meta=derived(chain_part + left_out)
                ),
                SummaryModule(id=7, title="Overall Analysis Summary", data=summary, meta=derived(left_out)),
                InternationalModule(
                    id=8,
                    title="International Key Data & Announcements",
                    meta=news_meta,
                    data=International(
                        news=[i for i in news_items if i.region != "India"][:40],
                        calendar=[e for e in calendar if e.region != "India"],
                    ),
                ),
                DomesticModule(
                    id=9,
                    title="Domestic News, Decisions & Impacts",
                    meta=news_meta,
                    data=Domestic(
                        news=domestic[:40],
                        calendar=[e for e in calendar if e.region == "India"],
                        impact_cards=news.impact_cards(domestic, fixture("policy_impacts.json")["rules"]),
                    ),
                ),
                SectorsModule(
                    id=10, title="Indian Sectors, Key Indices & Major Stocks", data=sector_data, meta=sector_meta
                ),
            ],
        )

    def brief_status(self, now: datetime) -> BriefStatus:
        st = self.store.state()
        last = st.get("last_brief_sent_date")
        today = now.date().isoformat()
        failed = st.get("last_brief_failed_date") == today and last != today
        state = (
            "disabled"
            if not self.s.brief_enabled
            else "sent"
            if last == today
            else "failed"
            if failed
            else "pending"
            if self.s.smtp_ready
            else "not_configured"
        )
        at_time = clock.at(now.date(), time(*self.s.brief_hour_minute))
        if now >= at_time:
            at_time += timedelta(days=1)
        while self.s.brief_days == "trading_days" and not clock.is_trading_day(at_time.date()):
            at_time += timedelta(days=1)
        return BriefStatus(
            state=state,
            last_sent_date=last,
            next_run_ist=at_time if self.s.brief_enabled else None,
            error=st.get("last_brief_error") if failed else None,
        )

    def _futures_estimate(self, spot: float, expiry: date, now: datetime) -> Fetched[raw.FuturesQuote]:
        fair = spot * (1 + self.s.risk_free_rate * clock.days_to_expiry(expiry, now) / 365)
        return Fetched(raw.FuturesQuote(ltp=fair, expiry=expiry, estimated=True), now, "estimate", now)

    @staticmethod
    def _sessions_after(day: date) -> list[date]:
        out = []
        while len(out) < CONE_SESSIONS:
            day = clock.next_trading_day(day)
            out.append(day)
        return out

    def _index_stats(
        self, base: Base, idx: Fetched, turn: Fetched, fut: Fetched, now: datetime
    ) -> tuple[IndexStats, float]:
        b, spot = base.daily, base.spot
        row: raw.IndexRow = idx.payload.rows["NIFTY 50"]
        prev = b.c[-2]
        # NSE's own previous close, when it describes the same session as the last bar
        if idx.mode != "seeded" and idx.as_of.date() == base.day:
            prev = row.prev_close

        def span(n: int) -> Range:
            low, high = min(b.l[-n:]), max(b.h[-n:])
            return Range(low=low, high=high, position=sectors.range_position(low, high, spot))

        week = [i for i, t in enumerate(b.t) if levels.bar_date(t).isocalendar()[:2] == base.day.isocalendar()[:2]]
        full_days = b.v[:-1] if clock.market_status(now) == "open" and base.day == now.date() else b.v
        avg20 = sum(full_days[-21:-1]) / 20
        history = self.store.recent("turnover_cr", 20)
        turn_avg = sum(history) / len(history) if len(history) >= 5 else None
        ltp = fut.payload.ltp
        return IndexStats(
            symbol="NIFTY 50",
            ltp=spot,
            prev_close=prev,
            change=spot - prev,
            change_pct=(spot / prev - 1) * 100,
            futures_ltp=ltp,
            futures_basis=ltp - spot,
            futures_expiry=fut.payload.expiry.isoformat(),
            futures_estimated=fut.payload.estimated,
            day=span(1),
            week=span(len(week)),
            week_change_pct=sectors.pct_change(spot, b.c[week[0] - 1]) if week[0] else None,
            year=span(252),
            advances=row.advances,
            declines=row.declines,
            unchanged=row.unchanged,
            ad_ratio=row.advances / row.declines if row.advances is not None and row.declines else None,
            turnover_cr=turn.payload.turnover_cr,
            turnover_avg_cr=turn_avg,
            turnover_ratio=turn.payload.turnover_cr / turn_avg if turn_avg and turn.mode != "seeded" else None,
            volume_ratio=full_days[-1] / avg20 if avg20 else None,
        ), prev

    def _metrics(self, base: Base, daily: Fetched, idx: Fetched, flows: Fetched, fii_fut: Fetched) -> Metrics:
        b, spot = base.daily, base.spot
        rsi = indicators.rsi(b.c)
        line, sig, hist = indicators.macd(b.c)
        adx, pdi, mdi = indicators.adx(b.h, b.l, b.c)
        atr = indicators.atr(b.h, b.l, b.c)
        mas = []
        for n in (20, 50, 100, 200):
            s, e = indicators.sma(b.c, n)[-1], indicators.ema(b.c, n)[-1]
            mas.append(
                MaRow(
                    period=n,
                    sma=s,
                    ema=e,
                    above_sma=None if s is None else spot > s,
                    above_ema=None if e is None else spot > e,
                )
            )
        vix = daily.payload.bars.get(VIX) or raw.Bars()
        vix_row = idx.payload.rows.get("INDIA VIX") if idx.mode != "seeded" else None
        vix_now, vix_prev = (vix.c[-1], vix.c[-2]) if len(vix) > 1 else (None, None)
        if vix_row:
            vix_now, vix_prev = vix_row.last, vix_row.prev_close
        cf: raw.CashFlows = flows.payload
        if flows.mode == "seeded":
            fii, dii = [f for f, _ in seed.FLOWS], [d for _, d in seed.FLOWS]
        else:
            if flows.mode == "live":
                self.store.upsert(cf.day, fii_net=cf.fii_net, dii_net=cf.dii_net)
            fii = self.store.recent("fii_net", 5) or [cf.fii_net]
            dii = self.store.recent("dii_net", 5) or [cf.dii_net]
        ff: raw.FiiFutures = fii_fut.payload
        nifty = idx.payload.rows["NIFTY 50"]

        def tail(series) -> list[float]:
            return [v for v in series[-20:] if v is not None]

        sparks = {
            "vix": tail(vix.c),
            "rsi": tail(rsi),
            "macd": tail(hist),
            "adx": tail(adx),
            "atr": tail(atr),
            "fii": fii,
            "dii": dii,
            "pcr": self.store.recent("pcr_oi", 20),
        }
        return Metrics(
            spot=spot,
            pe=nifty.pe,
            pb=nifty.pb,
            div_yield=nifty.div_yield,
            vix=vix_now,
            vix_change_pct=sectors.pct_change(vix_now, vix_prev) if vix_now and vix_prev else None,
            rsi14=rsi[-1],
            macd=line[-1],
            macd_signal=sig[-1],
            macd_hist=hist[-1],
            adx14=adx[-1],
            plus_di=pdi[-1],
            minus_di=mdi[-1],
            atr14=atr[-1],
            atr_pct=atr[-1] / spot * 100 if atr[-1] else None,
            moving_averages=mas,
            flows_date=cf.day.isoformat(),
            fii_net=cf.fii_net,
            dii_net=cf.dii_net,
            fii_5d=sum(fii),
            dii_5d=sum(dii),
            flow_days=len(fii),
            fii_fut_date=ff.day.isoformat(),
            fii_fut_long=ff.long,
            fii_fut_short=ff.short,
            fii_fut_ratio=ff.long / ff.short if ff.short else None,
            sparklines={k: v for k, v in sparks.items() if len(v) > 1},
        )

    def _options_data(self, c: raw.OptionChain, expiry_list: list[date], now: datetime) -> OptionsData:
        rows, spot = sorted(c.rows, key=lambda r: r.strike), c.spot
        atm = options.atm_row(rows, spot)
        iv, straddle = options.atm_iv(atm), options.straddle_price(atm)
        days = clock.days_to_expiry(c.expiry, now)
        move = options.expected_move(spot, iv, days) if iv else None
        calls, puts = options.oi_walls(rows, spot)
        centre = rows.index(atm)
        near = rows[max(0, centre - 30) : centre + 31]
        return OptionsData(
            expiry=c.expiry.isoformat(),
            monthly=clock.is_monthly(c.expiry),
            expiries=[ExpiryInfo(date=d.isoformat(), monthly=clock.is_monthly(d)) for d in expiry_list],
            days_to_expiry=days,
            spot=spot,
            pcr_oi=options.pcr_oi(rows),
            pcr_volume=options.pcr_volume(rows),
            pcr_oi_change=options.pcr_oi_change(rows),
            max_pain=options.max_pain(rows),
            atm_strike=atm.strike,
            atm_iv=iv,
            straddle=straddle,
            move_iv=move,
            move_straddle=options.expected_move_straddle(straddle) if straddle else None,
            band_low=spot - move if move else None,
            band_high=spot + move if move else None,
            call_walls=calls,
            put_walls=puts,
            lot_size=self.s.nifty_lot_size,
            strikes=[
                StrikeRow(
                    strike=r.strike,
                    ce_oi=r.ce.oi,
                    ce_oi_change=r.ce.oi_change,
                    ce_volume=r.ce.volume,
                    ce_iv=r.ce.iv or None,
                    ce_ltp=r.ce.ltp,
                    pe_oi=r.pe.oi,
                    pe_oi_change=r.pe.oi_change,
                    pe_volume=r.pe.volume,
                    pe_iv=r.pe.iv or None,
                    pe_ltp=r.pe.ltp,
                )
                for r in near
            ],
        )

    def _macro(self, daily: Fetched, gift: Fetched, base: Base, now: datetime) -> tuple[Macro, Meta]:
        tiles, moves, stamps = [], {}, []
        for m in self.macro_map:
            b = daily.payload.bars.get(m["yahoo"])
            if not b or len(b) < 2:
                continue
            pct = sectors.pct_change(b.c[-1], b.c[-2])
            bp = (b.c[-1] - b.c[-2]) * 100 if m["unit"] == "%" else None
            moves[m["key"]] = bp if bp is not None else pct
            # US-hours markets finish their day around 03:30 IST the next morning
            stamps.append(clock.at(levels.bar_date(b.t[-1]) + timedelta(days=1), time(3, 30)))
            tiles.append(
                MacroTile(
                    key=m["key"],
                    name=m["name"],
                    unit=m["unit"],
                    value=b.c[-1],
                    change_pct=pct,
                    change_bp=bp,
                    spark=b.c[-5:],
                    mode=daily.mode,
                )
            )
        manual = self.s.india_10y_yield
        tiles.insert(
            min(5, len(tiles)),
            MacroTile(
                key="in10y",
                name="India 10Y yield",
                unit="%",
                value=manual or seed.INDIA_10Y,
                change_pct=None,
                change_bp=None,
                spark=[],
                mode="cached" if manual else "seeded",
            ),
        )
        g: raw.GiftNifty = gift.payload
        # compare with the last finished session, which is today's only after 15:30
        done = [
            i
            for i, t in enumerate(base.daily.t)
            if clock.at(levels.bar_date(t), clock.CLOSE) <= clock.last_session_close(now)
        ]
        gap_row = None
        # a simulated GIFT price next to a real index would invent a gap
        if done and (gift.mode != "seeded" or base.mode == "seeded"):
            ref = base.daily.c[done[-1]]
            gap, label = macro.gift_gap(g.last, ref)
            gap_row = GiftGap(
                last=g.last, prev_close=ref, gap_pct=gap, label=label, traded_at=g.traded_at.isoformat(), mode=gift.mode
            )
        partial = []
        if daily.mode != "seeded":
            partial.append("India 10Y yield: manual value" if manual else "India 10Y yield: simulated")
            if gap_row is None:
                partial.append("GIFT Nifty: unavailable")
        as_of = min([now, max(stamps)]) if stamps and daily.mode != "seeded" else daily.as_of
        meta = meta_for(replace(daily, as_of=as_of), now, TTL_DAILY, YAHOO_DELAY, partial=partial)
        matrix = fixture("sensitivity.json")["shocks"]
        return Macro(
            tiles=tiles,
            gift=gap_row,
            sectors=[s["key"] for s in self.sector_map],
            shocks=macro.shock_rows(matrix, moves),
        ), meta

    def _bias_inputs(
        self,
        base: Base,
        m: Metrics,
        idx: Fetched | None,
        opt: OptionsData | None,
        flow_days: int,
        mac: Macro,
        gift: Fetched | None,
        now: datetime,
    ) -> regime.Inputs:
        b = base.daily
        ema = {n: indicators.ema(b.c, n) for n in (20, 50, 200)}
        adx = indicators.adx(b.h, b.l, b.c)[0]
        e20 = ema[20]
        slope = (e20[-1] / e20[-6] - 1) * 100 if len(e20) > 5 and e20[-1] and e20[-6] else None
        row = idx.payload.rows["NIFTY 50"] if idx else None
        tiles = {t.key: t for t in mac.tiles if t.mode != "seeded" or base.mode == "seeded"}

        def pct(key: str) -> float | None:
            return tiles[key].change_pct if key in tiles else None

        fresh_gift = gift and (base.mode == "seeded" or gift.as_of >= clock.last_session_close(now))
        return regime.Inputs(
            spot=base.spot,
            ema20=e20[-1],
            ema50=ema[50][-1],
            ema200=ema[200][-1],
            ema20_slope_pct=slope,
            rsi=m.rsi14,
            macd_hist=m.macd_hist,
            atr=m.atr14,
            adx=adx[-1],
            adx_prev=adx[-2],
            high20=max(b.h[-21:-1]),
            low20=min(b.l[-21:-1]),
            advances=row.advances if row else None,
            declines=row.declines if row else None,
            pcr=opt.pcr_oi if opt else None,
            max_pain=opt.max_pain if opt else None,
            vix=m.vix,
            vix_change_pct=m.vix_change_pct,
            flow_days=flow_days,
            flows_sum=(m.fii_5d or 0) + (m.dii_5d or 0) if flow_days else None,
            gift_gap_pct=mac.gift.gap_pct if mac.gift and fresh_gift else None,
            crude_pct=pct("brent"),
            usdinr_pct=pct("usdinr"),
            dxy_pct=pct("dxy"),
        )

    def _calendar(self, now: datetime) -> list[CalendarEvent]:
        first, last = now.date().isoformat(), (now.date() + timedelta(days=14)).isoformat()
        out = []
        for e in fixture("calendar.json")["events"]:
            if not first <= e["date"] <= last:
                continue
            overlap = news.session_overlap(time.fromisoformat(e["time_ist"])) if e["time_ist"] else None
            rank = ("Low", "Med", "High")
            scored = news.rate_impact(e["type"], e["title"], e["actual"], e["consensus"])
            out.append(
                CalendarEvent(**{**e, "impact": max(e["impact"], scored, key=rank.index)}, session_overlap=overlap)
            )
        return out

    def _sectors(
        self, base: Base, daily: Fetched, stocks: Fetched, idx: Fetched, nifty_prev: float, now: datetime
    ) -> tuple[Sectors, Meta]:
        live_stocks = stocks if stocks.mode != "seeded" else None
        simulated: list[str] = []

        def series(symbol: str) -> raw.Bars | None:
            b = daily.payload.bars.get(symbol)
            if not b or len(b) < 22:
                return None
            return merge_today(b, live_stocks.payload.bars.get(symbol) if live_stocks else None, daily.fetched_at)[0]

        nifty_1m = sectors.pct_change(base.spot, base.daily.c[-22])
        rows = []
        for s in self.sector_map:
            b = series(s["yahoo"]) if s["yahoo"] else None
            if b:
                month = sectors.pct_change(b.c[-1], b.c[-22])
                dma = indicators.sma(b.c, 50)[-1]
                rows.append(
                    SectorRow(
                        key=s["key"],
                        name=s["name"],
                        last=b.c[-1],
                        change_1d=sectors.pct_change(b.c[-1], b.c[-2]),
                        change_1w=sectors.pct_change(b.c[-1], b.c[-6]),
                        change_1m=month,
                        rs_1m=sectors.relative_strength(month, nifty_1m),
                        above_50dma=None if dma is None else b.c[-1] > dma,
                        mode=daily.mode,
                    )
                )
                continue
            source = idx if s["nse"] in idx.payload.rows else seed.indices()
            r = source.payload.rows.get(s["nse"])
            if r is None:
                continue
            if source.mode == "seeded" and base.mode != "seeded":
                simulated.append(s["name"])
            month = sectors.pct_change(r.last, r.month_ago)
            rows.append(
                SectorRow(
                    key=s["key"],
                    name=s["name"],
                    last=r.last,
                    change_1d=sectors.pct_change(r.last, r.prev_close),
                    change_1w=sectors.pct_change(r.last, r.week_ago),
                    change_1m=month,
                    rs_1m=sectors.relative_strength(month, nifty_1m),
                    above_50dma=None,
                    mode=source.mode,
                )
            )
        heavy = []
        for w in self.weights["weights"]:
            b = series(w["yahoo"])
            if not b:
                continue
            day = sectors.pct_change(b.c[-1], b.c[-2])
            pivots = levels.pivot_set(b, "daily", clock.upcoming_session(now))
            low, high = min(b.l[-252:]), max(b.h[-252:])
            heavy.append(
                Heavyweight(
                    symbol=w["symbol"],
                    name=w["name"],
                    weight=w["weight"],
                    last=b.c[-1],
                    change_1d=day,
                    points=sectors.points_contribution(w["weight"], day, nifty_prev),
                    rs_1m=sectors.relative_strength(sectors.pct_change(b.c[-1], b.c[-22]), nifty_1m),
                    s1=pivots.classic["S1"],
                    pivot=pivots.classic["P"],
                    r1=pivots.classic["R1"],
                    year=Range(low=low, high=high, position=sectors.range_position(low, high, b.c[-1])),
                    mode=daily.mode,
                )
            )
        partial = [f"{', '.join(simulated)}: simulated"] if simulated else []
        meta = meta_for(replace(daily, as_of=base.meta.as_of_ist), now, TTL_STOCKS, YAHOO_DELAY, partial=partial)
        return Sectors(
            sectors=rows,
            heavyweights=heavy,
            weights_as_of=self.weights["as_of"],
            points_sum=sum(h.points for h in heavy),
            nifty_change=base.spot - nifty_prev,
        ), meta

    # ---------- other endpoints ----------

    async def options_for(self, expiry: date) -> OptionsModule:
        now = clock.now()
        expiry_list = await self._expiries(now, False)
        if expiry not in expiry_list:
            raise KeyError(expiry)
        _, _, base = await self._base(now, False)
        chain = await self._chain_for(expiry, base.spot, now, False)
        mod = OptionsModule(
            id=4,
            title="Options Key Data",
            data=self._options_data(chain.payload, expiry_list, now),
            meta=meta_for(chain, now, TTL_CHAIN, 300),
        )
        return OptionsModule.model_validate(rounded(mod.model_dump()))

    async def chart(self, tf: Timeframe) -> ChartData:
        now = clock.now()
        _, intra, base = await self._base(now, False)
        meta, cone = base.meta, []
        if tf in ("1D", "1W"):
            bars = intra.payload.bars[NIFTY]
            if tf == "1W":
                bars = resample(bars, lambda t: t // 900)
            last_day = levels.bar_date(bars.t[-1])
            keep = len(bars) if tf == "1W" else sum(levels.bar_date(t) == last_day for t in bars.t)
            end = min(now, datetime.fromtimestamp(intra.payload.bars[NIFTY].t[-1] + 300, clock.IST))
            meta = meta_for(replace(intra, as_of=end), now, self.s.poll_open_seconds, YAHOO_DELAY)
        elif tf == "MAX":
            bars = resample(base.daily, lambda t: levels.bar_date(t).isocalendar()[:2])
            keep = len(bars)
        else:
            bars, keep = base.daily, CHART_ROWS[tf]
            if self.snapshot:
                cone = next(m.data.cone for m in self.snapshot.modules if m.id == 6)
        # overlays use the full history, then the visible part is cut
        up, mid, low = indicators.bollinger(bars.c)
        e20, e50, e200 = (indicators.ema(bars.c, n) for n in (20, 50, 200))
        candles = [
            Candle(
                time=bars.t[i],
                open=bars.o[i],
                high=bars.h[i],
                low=bars.l[i],
                close=bars.c[i],
                volume=bars.v[i],
                ema20=e20[i],
                ema50=e50[i],
                ema200=e200[i],
                bb_upper=up[i],
                bb_mid=mid[i],
                bb_lower=low[i],
            )
            for i in range(max(0, len(bars) - keep), len(bars))
        ]
        data = ChartData(timeframe=tf, meta=meta, candles=candles, cone=cone)
        return ChartData.model_validate(rounded(data.model_dump()))

    # ---------- persistence ----------

    def _archive(self, snap: Snapshot, now: datetime) -> None:
        """One row per finished session. Safe to repeat, and only ever stores live values."""
        close = clock.last_session_close(now)
        if now < close + timedelta(minutes=15):
            return
        by_id = {m.id: m for m in snap.modules}

        def fresh(i: int) -> bool:
            return by_id[i].meta.mode == "live" and by_id[i].meta.as_of_ist.date() == close.date()

        values: dict[str, float | None] = {}
        if fresh(1):
            values["close"] = by_id[1].data.ltp
            values["vix"] = by_id[3].data.vix
            if not any(p.startswith("Breadth") for p in by_id[1].meta.partial):
                values |= {"advances": by_id[1].data.advances, "declines": by_id[1].data.declines}
            if not any(p.startswith("Turnover") for p in by_id[1].meta.partial):
                values["turnover_cr"] = by_id[1].data.turnover_cr
        if fresh(4):
            values |= {"pcr_oi": by_id[4].data.pcr_oi, "max_pain": by_id[4].data.max_pain}
        self.store.upsert(close.date(), **values)

    def load_saved(self) -> bool:
        """Instant first paint after a restart. Everything that was live is now a cached copy."""
        try:
            snap = Snapshot.model_validate_json(self._path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return False
        if self.live is None and any(m.meta.mode != "seeded" for m in snap.modules):
            return False  # switched to DATA_MODE=seeded: do not show old real data
        if self.live is not None and any(m.meta.mode == "seeded" for m in snap.modules[:1]):
            return False
        now = clock.now()
        for m in snap.modules:
            if m.meta.mode == "live":
                m.meta.mode, m.meta.note = "cached", "Saved before the last restart"
            m.meta.is_stale = is_stale(m.meta.as_of_ist, now, self.s.poll_open_seconds, YAHOO_DELAY)
        snap.market_status, snap.brief = clock.market_status(now), self.brief_status(now)
        snap.next_poll_seconds = 5  # the first live build follows right away
        self.snapshot = snap
        return True
