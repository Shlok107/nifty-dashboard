from pydantic import BaseModel


class MaRow(BaseModel):
    period: int
    sma: float | None
    ema: float | None
    above_sma: bool | None
    above_ema: bool | None


class Metrics(BaseModel):
    spot: float
    pe: float | None
    pb: float | None
    div_yield: float | None
    vix: float | None
    vix_change_pct: float | None
    rsi14: float | None
    macd: float | None
    macd_signal: float | None
    macd_hist: float | None
    adx14: float | None
    plus_di: float | None
    minus_di: float | None
    atr14: float | None
    atr_pct: float | None
    moving_averages: list[MaRow]
    flows_date: str | None
    fii_net: float | None
    dii_net: float | None
    fii_5d: float | None
    dii_5d: float | None
    flow_days: int  # sessions behind the 5-day sums; below 5 until history builds up
    fii_fut_date: str | None
    fii_fut_long: float | None
    fii_fut_short: float | None
    fii_fut_ratio: float | None
    sparklines: dict[str, list[float]]
