from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Overlap = Literal["Pre-open", "NSE session", "Post-close", "Overnight"]
Impact = Literal["High", "Med", "Low"]


class NewsItem(BaseModel):
    title: str
    region: str
    type: str
    time_ist: datetime
    date_only: bool = False
    session_overlap: Overlap | None
    impact: Impact
    link: str | None
    source: str


class CalendarEvent(BaseModel):
    title: str
    region: str
    type: str
    date: str
    time_ist: str | None  # HH:MM, or null when no time is published
    session_overlap: Overlap | None
    consensus: str | None
    actual: str | None
    previous: str | None
    impact: Impact
    confirmed: bool
    source: str


class International(BaseModel):
    news: list[NewsItem]
    calendar: list[CalendarEvent]
