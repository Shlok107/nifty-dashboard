"""NSE public JSON. Unofficial endpoints: each parser is separate so one change breaks one thing.

nseindia.com redirected to nseindia.in in December 2026, so the base follows whatever host the warm-up lands on."""

import asyncio
import csv
import io
import json
import time as monotonic
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import httpx

from .. import clock
from ..cache import atomic_write
from ..schemas import raw
from .base import Fetched, Unavailable
from .http import HttpSource

WARM_UP_URL = "https://www.nseindia.com/option-chain"  # the bare home page answers 403 to anything but a browser
ARCHIVES = "https://archives.nseindia.com/content/nsccl/fao_participant_oi_{:%d%m%Y}.csv"
TRUSTED = ("nseindia.com", "nseindia.in")
REFUSED_PAUSE = 600  # seconds without asking again after NSE turns this network away


def num(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def stamp(text: str, fmt: str = "%d-%b-%Y %H:%M") -> datetime:
    return datetime.strptime(text.strip(), fmt).replace(tzinfo=clock.IST)


def day(text: str) -> date:
    return stamp(text, "%d-%b-%Y").date()


def parse_indices(body: dict) -> tuple[raw.Indices, datetime]:
    def whole(v: Any) -> int | None:
        n = num(v)
        return None if n is None else int(n)

    rows = {}
    for r in body["data"]:
        last, prev = num(r["last"]), num(r["previousClose"])
        if not last or not prev:
            continue
        rows[r["index"]] = raw.IndexRow(
            last=last,
            prev_close=prev,
            open=num(r.get("open")),
            high=num(r.get("high")),
            low=num(r.get("low")),
            year_high=num(r.get("yearHigh")),
            year_low=num(r.get("yearLow")),
            pe=num(r.get("pe")) or None,
            pb=num(r.get("pb")) or None,
            div_yield=num(r.get("dy")) or None,
            advances=whole(r.get("advances")),
            declines=whole(r.get("declines")),
            unchanged=whole(r.get("unchanged")),
            week_ago=num(r.get("oneWeekAgoVal")) or None,
            month_ago=num(r.get("oneMonthAgoVal")) or None,
        )
    if "NIFTY 50" not in rows:
        raise Unavailable("NIFTY 50 missing")
    return raw.Indices(rows=rows), stamp(body["timestamp"])


def parse_turnover(body: dict) -> tuple[raw.Turnover, datetime]:
    r = body["data"][0]
    if r["symbol"] != "NIFTY 50" or not num(r["totalTradedValue"]):
        raise Unavailable("no NIFTY 50 turnover")
    return (
        raw.Turnover(turnover_cr=num(r["totalTradedValue"]) / 1e7, volume=num(r["totalTradedVolume"]) or 0),
        stamp(body["timestamp"], "%d-%b-%Y %H:%M:%S"),
    )


def parse_expiries(body: dict) -> raw.Expiries:
    return raw.Expiries(dates=sorted(day(d) for d in body["expiryDates"]))


def parse_chain(body: dict, expiry: date) -> tuple[raw.OptionChain, datetime]:
    """Handles option-chain-v3 and the older option-chain-indices, which mixes expiries in one list."""
    rec = body["records"]
    rows = []
    for r in rec["data"]:
        if day(r.get("expiryDates") or r["expiryDate"]) != expiry:
            continue
        sides = {}
        for key in ("CE", "PE"):
            s = r.get(key) or {}
            sides[key.lower()] = raw.OptionSide(
                oi=s.get("openInterest") or 0,
                oi_change=s.get("changeinOpenInterest") or 0,
                volume=s.get("totalTradedVolume") or 0,
                iv=s.get("impliedVolatility") or None,
                ltp=s.get("lastPrice") or None,
            )
        rows.append(raw.ChainRow(strike=r["strikePrice"], **sides))
    if not rows or not rec.get("underlyingValue"):
        raise Unavailable(f"empty chain for {expiry}")
    chain = raw.OptionChain(expiry=expiry, spot=rec["underlyingValue"], rows=rows)
    return chain, stamp(rec["timestamp"], "%d-%b-%Y %H:%M:%S")


def parse_cash_flows(body: list) -> raw.CashFlows:
    by = {r["category"].split("/")[0].strip(): r for r in body}
    fii, dii = by["FII"], by["DII"]
    if fii["date"] != dii["date"]:
        raise Unavailable("FII and DII rows are for different days")
    return raw.CashFlows(day=day(fii["date"]), fii_net=num(fii["netValue"]), dii_net=num(dii["netValue"]))


def parse_participant_oi(text: str, for_day: date) -> raw.FiiFutures:
    lines = text.splitlines()
    header = next(i for i, line in enumerate(lines) if line.startswith("Client Type"))
    for r in csv.DictReader(io.StringIO("\n".join(lines[header:]))):
        row = {(k or "").strip(): v for k, v in r.items()}
        if row["Client Type"].strip() == "FII":
            return raw.FiiFutures(day=for_day, long=num(row["Future Index Long"]), short=num(row["Future Index Short"]))
    raise Unavailable("no FII row")


def parse_gift(body: dict) -> raw.GiftNifty:
    g = body["giftnifty"]
    return raw.GiftNifty(last=g["LASTPRICE"], change_pct=num(g.get("PERCHANGE")), traded_at=stamp(g["TIMESTMP"]))


def parse_futures(body: dict) -> tuple[raw.FuturesQuote, datetime]:
    rows = [
        r for r in body["data"] if r["underlying"] == "NIFTY" and r["instrumentType"] == "FUTIDX" and r["lastPrice"]
    ]
    near = min(rows, key=lambda r: day(r["expiryDate"]))
    quote = raw.FuturesQuote(ltp=near["lastPrice"], expiry=day(near["expiryDate"]))
    return quote, stamp(body["timestamp"], "%d-%b-%Y %H:%M:%S")


def parse_holidays(body: dict) -> list[dict]:
    rows = [
        {"date": day(r["tradingDate"]).isoformat(), "name": r["description"], "confirmed": True} for r in body["FO"]
    ]
    if len(rows) < 5:
        raise Unavailable("holiday list looks incomplete")
    return rows


class Nse:
    def __init__(self) -> None:
        self.src = HttpSource(per_second=1)
        self.base: str | None = None
        self._warming = asyncio.Lock()
        self._generation = 0
        self._refused_until = 0.0

    async def _warm_up(self, used: int = 0) -> int:
        """The option-chain page sets the cookies that the JSON endpoints ask for. Parallel callers share one warm-up:
        only a caller whose cookies (`used`) are still the newest ones fetches again."""
        async with self._warming:
            if monotonic.monotonic() < self._refused_until:
                raise Unavailable("NSE refused this network a moment ago")
            if self._generation <= used:
                await self._open_page()
                self._generation += 1
            return self._generation

    async def _open_page(self) -> None:
        r = await self.src.fetch(WARM_UP_URL)
        if r.url.host.removeprefix("www.") not in TRUSTED:
            raise Unavailable(f"NSE redirected to an unknown host: {r.url.host}")
        if r.status_code in (401, 403):  # a blocked network: asking again for every data group only adds load
            self._refused_until = monotonic.monotonic() + REFUSED_PAUSE
        r.raise_for_status()
        self.base = f"https://{r.url.host}/"

    async def _api(self, path: str) -> httpx.Response:
        return await self.src.fetch(f"{self.base}api/{path}", headers={"Referer": f"{self.base}option-chain"})

    async def _json(self, path: str) -> Any:
        used = await self._warm_up()
        r = await self._api(path)
        if r.status_code in (401, 403):  # cookies expired: warm up once, then give up until the next cycle
            await self._warm_up(used)
            r = await self._api(path)
        r.raise_for_status()
        try:
            return r.json()
        except ValueError:
            raise Unavailable(f"{path} did not return JSON") from None

    async def _first(self, newest: str, older: str) -> Any:
        """NSE renames endpoints without notice, so the older name is tried too."""
        try:
            return await self._json(newest)
        except Exception as e:
            try:
                return await self._json(older)
            except Exception:
                raise e from None

    @staticmethod
    def _result(payload, as_of: datetime) -> Fetched:
        return Fetched(payload, as_of=as_of, source="nse", fetched_at=clock.now())

    async def indices(self) -> Fetched[raw.Indices]:
        return self._result(*parse_indices(await self._json("allIndices")))

    async def turnover(self) -> Fetched[raw.Turnover]:
        q = "index=NIFTY%2050"
        return self._result(*parse_turnover(await self._first(f"equity-stock-indices?{q}", f"equity-stockIndices?{q}")))

    async def expiries(self) -> Fetched[raw.Expiries]:
        return self._result(parse_expiries(await self._json("option-chain-contract-info?symbol=NIFTY")), clock.now())

    async def option_chain(self, expiry: date) -> Fetched[raw.OptionChain]:
        v3 = f"option-chain-v3?type=Indices&symbol=NIFTY&expiry={expiry:%d-%b-%Y}"
        return self._result(*parse_chain(await self._first(v3, "option-chain-indices?symbol=NIFTY"), expiry))

    async def cash_flows(self) -> Fetched[raw.CashFlows]:
        flows = parse_cash_flows(await self._json("fiidiiTradeReact"))
        return self._result(flows, clock.at(flows.day, clock.CLOSE))

    async def fii_futures(self, now: datetime) -> Fetched[raw.FiiFutures]:
        """The file appears in the evening, so step back until one exists."""
        d = now.date() + timedelta(days=1)
        for _ in range(4):
            d = clock.prev_trading_day(d)
            r = await self.src.fetch(ARCHIVES.format(d))
            if r.status_code == 200 and "Client Type" in r.text:
                return self._result(parse_participant_oi(r.text, d), clock.at(d, clock.CLOSE))
        raise Unavailable("no participant OI file in the last 4 sessions")

    async def gift(self) -> Fetched[raw.GiftNifty]:
        g = parse_gift(await self._json("marketStatus"))
        return self._result(g, g.traded_at)

    async def futures(self) -> Fetched[raw.FuturesQuote]:
        return self._result(*parse_futures(await self._json("liveEquity-derivatives?index=nse50_fut")))

    async def holidays(self, data_dir: Path) -> Fetched[raw.Expiries]:
        rows = parse_holidays(await self._json("holiday-master?type=trading"))
        atomic_write(data_dir / "holidays.json", json.dumps({"holidays": rows}, ensure_ascii=False))
        clock.load_holidays()
        dates = raw.Expiries(dates=[date.fromisoformat(r["date"]) for r in rows])
        return self._result(dates, clock.at(clock.now().date(), time()))

    async def close(self) -> None:
        await self.src.close()
