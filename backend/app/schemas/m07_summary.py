from typing import Literal

from pydantic import BaseModel

Regime = Literal["Risk-Off", "Breakout", "Breakdown", "Trend Up", "Trend Down", "Range"]


class BiasComponent(BaseModel):
    key: str
    weight: float  # after re-weighting for missing components
    score: float  # -1..1
    contribution: float  # points out of 100
    detail: str


class Watchpoint(BaseModel):
    title: str
    detail: str


class Summary(BaseModel):
    bias: float
    regime: Regime
    components: list[BiasComponent]
    excluded: list[str]  # components left out because their data is simulated or missing
    synthesis: list[str]
    watchpoints: list[Watchpoint]
    disclaimer: str
