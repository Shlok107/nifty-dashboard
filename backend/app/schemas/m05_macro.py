from typing import Literal

from pydantic import BaseModel

from .meta import Mode


class MacroTile(BaseModel):
    key: str
    name: str
    unit: str
    value: float
    change_pct: float | None
    change_bp: float | None  # yields only
    spark: list[float]
    mode: Mode


class GiftGap(BaseModel):
    last: float
    prev_close: float
    gap_pct: float
    label: Literal["gap-up", "flat", "gap-down"]
    traded_at: str
    mode: Mode


class Cell(BaseModel):
    sector: str
    score: int
    why: str


class ShockRow(BaseModel):
    key: str
    label: str
    active: bool
    move: float | None
    unit: Literal["pct", "bp"]
    cells: list[Cell]


class Macro(BaseModel):
    tiles: list[MacroTile]
    gift: GiftGap | None
    sectors: list[str]
    shocks: list[ShockRow]
