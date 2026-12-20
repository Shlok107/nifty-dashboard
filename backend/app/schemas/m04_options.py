from pydantic import BaseModel


class ExpiryInfo(BaseModel):
    date: str
    monthly: bool


class StrikeRow(BaseModel):
    strike: float
    ce_oi: float
    ce_oi_change: float
    ce_volume: float
    ce_iv: float | None
    ce_ltp: float | None
    pe_oi: float
    pe_oi_change: float
    pe_volume: float
    pe_iv: float | None
    pe_ltp: float | None


class Wall(BaseModel):
    strike: float
    oi: float


class OptionsData(BaseModel):
    expiry: str
    monthly: bool
    expiries: list[ExpiryInfo]
    days_to_expiry: int
    spot: float
    pcr_oi: float | None
    pcr_volume: float | None
    pcr_oi_change: float | None
    max_pain: float | None
    atm_strike: float
    atm_iv: float | None
    straddle: float | None
    move_iv: float | None
    move_straddle: float | None
    band_low: float | None
    band_high: float | None
    call_walls: list[Wall]
    put_walls: list[Wall]
    strikes: list[StrikeRow]
    lot_size: int
