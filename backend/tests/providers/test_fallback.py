import asyncio
from datetime import date, datetime, timedelta

import httpx
import pandas as pd
import pytest
import respx
import time_machine

from app import clock
from app.pipeline import Pipeline
from app.providers import seed
from app.providers.base import Fetched, ProviderChain, Unavailable
from app.providers.http import HttpSource
from app.providers.live import LiveSources
from app.providers.nse import WARM_UP_URL, Nse
from app.schemas.raw import Expiries
from app.settings import Settings
from app.store import Store
from tests.providers.test_parsers import SAMPLES, load

COM, IN = "https://www.nseindia.com/", "https://www.nseindia.in/"
SUNDAY = datetime(2026, 12, 20, 15, 0, tzinfo=clock.IST)


@pytest.fixture
def auto(monkeypatch, settings):
    monkeypatch.setenv("DATA_MODE", "auto")
    monkeypatch.setattr(HttpSource, "backoff", 0)
    monkeypatch.setattr("app.providers.yahoo.yf.download", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr("app.cache.RateLimiter.acquire", _no_wait)
    return Settings()


async def _no_wait(self):
    return None


def make(s: Settings) -> Pipeline:
    return Pipeline(s, Store(s.data_dir), LiveSources(s))


def nse_routes(router) -> None:
    router.get(WARM_UP_URL).mock(httpx.Response(301, headers={"location": IN + "option-chain"}))
    router.get(IN + "option-chain").mock(httpx.Response(200, text="<html>"))
    for path, name in {
        "allIndices": "nse_all_indices",
        "equity-stock-indices": "nse_constituents",
        "option-chain-contract-info": "nse_contract_info",
        "option-chain-v3": "nse_option_chain",
        "fiidiiTradeReact": "nse_fiidii",
        "marketStatus": "nse_market_status",
        "liveEquity-derivatives": "nse_futures",
        "holiday-master": "nse_holidays",
    }.items():
        for base in (COM, IN):
            router.get(url__startswith=f"{base}api/{path}").mock(httpx.Response(200, json=load(f"{name}.json")))
    csv = (SAMPLES / "nse_participant_oi.csv").read_text(encoding="utf-8")
    router.get("https://archives.nseindia.com/content/nsccl/fao_participant_oi_18122026.csv").mock(
        httpx.Response(200, text=csv)
    )


@time_machine.travel(SUNDAY, tick=False)
async def test_everything_blocked_gives_full_seeded_snapshot(auto):
    with respx.mock(assert_all_called=False) as router:
        router.route().mock(side_effect=httpx.ConnectError("blocked"))
        snap = await make(auto).build()
    assert len(snap.modules) == 10 and {m.meta.mode for m in snap.modules} == {"seeded"}
    assert snap.modules[0].data.ltp == 25728.55


@time_machine.travel(SUNDAY, tick=False)
async def test_nse_live_then_blocked_serves_last_good(auto):
    p = make(auto)
    with respx.mock(assert_all_called=False) as router:
        nse_routes(router)
        router.route().mock(side_effect=httpx.ConnectError("blocked"))
        snap = await p.build()
    opt = snap.modules[3]
    assert (opt.meta.mode, opt.meta.source, opt.data.expiry) == ("live", "nse", "2026-12-22")
    assert opt.meta.as_of_ist == datetime(2026, 12, 18, 15, 45, tzinfo=clock.IST)
    assert {h.source: h.last_error for h in p.chain.health.values()}["nse"] is None
    assert snap.modules[0].meta.mode == "seeded"  # Yahoo was down
    with respx.mock(assert_all_called=False) as router:
        router.route().mock(side_effect=httpx.ConnectError("blocked"))
        snap = await make(auto).build()
    opt = snap.modules[3]
    assert (opt.meta.mode, opt.meta.source) == ("cached", "cache") and "nse" in opt.meta.note


@time_machine.travel(SUNDAY, tick=False)
async def test_real_prices_never_mix_with_simulated_inputs(auto, monkeypatch):
    """Yahoo works, NSE and RSS do not: prices are live, simulated parts are named and kept out of the score."""
    bars = {k: v.model_copy(deep=True) for k, v in seed.daily().payload.bars.items()}
    p = make(auto)

    async def download(symbols, period, interval):
        if interval != "1d":
            raise httpx.ConnectError("blocked")
        return {s: bars[s] for s in symbols}

    monkeypatch.setattr(p.live.yahoo, "_download", download)
    with respx.mock(assert_all_called=False) as router:
        router.route().mock(side_effect=httpx.ConnectError("blocked"))
        snap = await p.build()
        day = await p.chart("1D")
    m = {x.id: x for x in snap.modules}
    assert (m[1].meta.mode, m[2].meta.mode, m[4].meta.mode, m[8].meta.mode) == ("live", "live", "seeded", "seeded")
    assert set(m[7].data.excluded) == {"breadth", "options", "flows"}
    assert "Breadth: simulated" in m[1].meta.partial and "India 10Y yield: simulated" in m[5].meta.partial
    assert m[5].data.gift is None
    assert "Midcap 100, Smallcap 100, Defence: simulated" in m[10].meta.partial
    assert not any("wall" in t for s in m[6].data.scenarios for t in s.triggers)
    assert m[1].data.futures_estimated and m[1].data.futures_ltp > m[1].data.ltp
    assert day.meta.mode == "seeded"
    history = Store(auto.data_dir)
    assert history.recent("close", 5) == [25728.55]  # archived: the close is real
    assert history.recent("pcr_oi", 5) == [] and history.recent("fii_net", 5) == []  # simulated values are not


@time_machine.travel(SUNDAY, tick=False)
async def test_nse_rewarms_once_on_403(auto):
    with respx.mock(assert_all_called=False) as router:
        home = router.get(WARM_UP_URL).mock(httpx.Response(200, text="<html>"))
        api = router.get(url__startswith=COM + "api/allIndices").mock(httpx.Response(403))
        with pytest.raises(httpx.HTTPStatusError):
            await Nse().indices()
        assert (home.call_count, api.call_count) == (2, 2)


@time_machine.travel(SUNDAY, tick=False)
async def test_nse_stops_asking_after_the_page_is_refused(auto):
    with respx.mock(assert_all_called=False) as router:
        home = router.get(WARM_UP_URL).mock(httpx.Response(403))
        n = Nse()
        for call in (n.indices, n.gift, n.futures, n.cash_flows, n.expiries):
            with pytest.raises((httpx.HTTPStatusError, Unavailable)):
                await call()
        assert home.call_count == 1


@time_machine.travel(SUNDAY, tick=False)
async def test_nse_parallel_callers_share_one_warm_up(auto):
    import asyncio

    with respx.mock(assert_all_called=False) as router:
        nse_routes(router)
        home = router.get(WARM_UP_URL).mock(httpx.Response(200, text="<html>"))
        n = Nse()
        await asyncio.gather(n.indices(), n.gift(), n.futures(), n.cash_flows())
        assert home.call_count == 1


async def test_nse_refuses_unknown_redirect_host(auto):
    with respx.mock(assert_all_called=False) as router:
        router.get(WARM_UP_URL).mock(httpx.Response(302, headers={"location": "https://evil.example/"}))
        router.get("https://evil.example/").mock(httpx.Response(200))
        with pytest.raises(Exception, match="unknown host"):
            await Nse().indices()


async def test_http_retries_twice_on_5xx_and_timeouts(auto):
    with respx.mock as router:
        route = router.get("https://x.test/").mock(
            side_effect=[httpx.ReadTimeout("slow"), httpx.Response(503), httpx.Response(200, text="ok")]
        )
        assert (await HttpSource(100).fetch("https://x.test/")).text == "ok"
        assert route.call_count == 3


async def test_chain_order_cache_and_damaged_last_good(auto):
    from app.providers.base import Fetched, ProviderChain, Unavailable

    now, calls = SUNDAY, []

    def source(name, fail=False):
        async def call():
            calls.append(name)
            if fail:
                raise ValueError("bad shape")
            return Fetched(Expiries(dates=[date(2026, 12, 22)]), now, name, now)

        return name, call

    chain = ProviderChain(auto.data_dir)
    args = ("g", [source("a", fail=True), source("b")], Expiries)
    assert (await chain.get(*args, now, 60)).source == "b"
    assert (await chain.get(*args, now, 60)).source == "b" and calls == ["a", "b"]
    await chain.get(*args, now + timedelta(seconds=61), 60)
    await chain.get(*args, now, 60, force=True)
    assert calls == ["a", "b"] * 3
    assert "bad shape" in chain.health["a"].last_error
    (auto.data_dir / "last_good" / "g.json").write_text("{", encoding="utf-8")
    with pytest.raises(Unavailable):
        await ProviderChain(auto.data_dir).get("g", [source("a", fail=True)], Expiries, now, 60)


def test_last_good_files_are_windows_safe(auto):
    from app.providers.base import ProviderChain

    assert not set('<>:"|?*') & set(ProviderChain(auto.data_dir)._path("chain-2026-12-22").name)


async def test_callers_at_the_same_time_share_one_fetch(tmp_path):
    chain, calls, now = ProviderChain(tmp_path), [], clock.now()

    async def slow():
        calls.append(1)
        await asyncio.sleep(0.01)
        return Fetched(Expiries(dates=[now.date()]), now, "x", now)

    got = await asyncio.gather(*(chain.get("g", [("x", slow)], Expiries, now, 60) for _ in range(3)))
    assert len(calls) == 1 and all(f.mode == "live" for f in got)


async def test_first_start_shows_simulated_data_before_the_live_build(settings):
    p = Pipeline(settings.model_copy(update={"data_mode": "auto"}), Store(settings.data_dir), object())
    await p.show_seeded()
    assert {m.meta.mode for m in p.snapshot.modules} == {"seeded"} and p.snapshot.next_poll_seconds == 5
    assert p.built_at is None and not (settings.data_dir / "snapshot.json").exists()
