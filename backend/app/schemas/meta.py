from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")
Mode = Literal["live", "cached", "seeded"]


class Meta(BaseModel):
    source: str
    as_of_ist: datetime
    is_stale: bool
    mode: Mode
    note: str | None = None
    # Parts of the module whose data is worse than `mode`, e.g. "India 10Y yield: simulated"
    partial: list[str] = Field(default_factory=list)


class ModuleEnvelope(BaseModel, Generic[T]):
    id: int
    key: str
    title: str
    meta: Meta
    data: T
