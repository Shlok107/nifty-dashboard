"""Optional Upstox option chain. Read-only: this app never calls an order endpoint."""

from datetime import date

from .. import clock
from ..schemas import raw
from .base import Fetched, Unavailable
from .http import HttpSource

URL = "https://api.upstox.com/v2/option/chain"


def parse_chain(body: dict, expiry: date) -> raw.OptionChain:
    rows = []
    for r in body.get("data") or []:
        sides = {}
        for key, name in (("ce", "call_options"), ("pe", "put_options")):
            side = r.get(name) or {}
            m, g = side.get("market_data") or {}, side.get("option_greeks") or {}
            oi = m.get("oi") or 0
            sides[key] = raw.OptionSide(
                oi=oi,
                oi_change=oi - (m.get("prev_oi") or 0),
                volume=m.get("volume") or 0,
                iv=g.get("iv") or None,
                ltp=m.get("ltp") or None,
            )
        rows.append(raw.ChainRow(strike=r["strike_price"], **sides))
    if not rows:
        raise Unavailable(f"empty Upstox chain for {expiry}")
    return raw.OptionChain(expiry=expiry, spot=body["data"][0]["underlying_spot_price"], rows=rows)


class Upstox:
    def __init__(self, token: str) -> None:
        self.src = HttpSource(per_second=5, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})

    async def option_chain(self, expiry: date) -> Fetched[raw.OptionChain]:
        params = {"instrument_key": "NSE_INDEX|Nifty 50", "expiry_date": expiry.isoformat()}
        r = await self.src.fetch(URL, params=params)
        r.raise_for_status()
        stamp = clock.now()
        # the response has no timestamp; outside market hours the numbers are from the last close
        as_of = stamp if clock.market_status(stamp) == "open" else clock.last_session_close(stamp)
        return Fetched(parse_chain(r.json(), expiry), as_of=as_of, source="upstox", fetched_at=stamp)

    async def close(self) -> None:
        await self.src.close()
