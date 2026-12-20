from typing import Literal

from pydantic import BaseModel


class ConePoint(BaseModel):
    n: int
    date: str
    low1: float
    high1: float
    low2: float
    high2: float


class Scenario(BaseModel):
    name: Literal["bull", "base", "bear"]
    probability: int
    target_low: float
    target_high: float
    invalidation: str
    triggers: list[str]


class Projections(BaseModel):
    spot: float
    sigma_daily_pct: float
    cone: list[ConePoint]
    scenarios: list[Scenario]
    disclaimer: str
