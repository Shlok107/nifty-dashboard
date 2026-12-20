from pydantic import BaseModel

from .m01_index import Range
from .meta import Mode


class SectorRow(BaseModel):
    key: str
    name: str
    last: float
    change_1d: float
    change_1w: float | None
    change_1m: float | None
    rs_1m: float | None  # percent
    above_50dma: bool | None
    mode: Mode


class Heavyweight(BaseModel):
    symbol: str
    name: str
    weight: float
    last: float
    change_1d: float
    points: float
    rs_1m: float | None
    s1: float
    pivot: float
    r1: float
    year: Range
    mode: Mode


class Sectors(BaseModel):
    sectors: list[SectorRow]
    heavyweights: list[Heavyweight]
    weights_as_of: str
    points_sum: float
    nifty_change: float
