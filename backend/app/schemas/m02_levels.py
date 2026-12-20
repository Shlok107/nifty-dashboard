from typing import Literal

from pydantic import BaseModel


class Cpr(BaseModel):
    pivot: float
    bc: float
    tc: float
    width_pct: float
    narrow: bool


class PivotSet(BaseModel):
    timeframe: Literal["daily", "weekly", "monthly"]
    period: str
    high: float
    low: float
    close: float
    classic: dict[str, float]
    fibonacci: dict[str, float]
    camarilla: dict[str, float]
    cpr: Cpr


class Swing(BaseModel):
    kind: Literal["high", "low"]
    date: str
    price: float


class Level(BaseModel):
    type: str
    timeframe: str
    price: float
    distance_pct: float


class Zone(BaseModel):
    low: float
    high: float
    mid: float
    distance_pct: float
    strength: int
    labels: list[str]
    significant: bool  # holds more than a minor round number


class Levels(BaseModel):
    spot: float
    for_session: str
    pivots: list[PivotSet]
    swings: list[Swing]
    ladder: list[Level]
    zones: list[Zone]
    nearest_support: Zone | None
    nearest_resistance: Zone | None
