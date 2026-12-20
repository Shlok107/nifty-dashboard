from pydantic import BaseModel

from .m08_international import CalendarEvent, NewsItem


class ImpactCard(BaseModel):
    event: str
    headline: str
    link: str | None
    positive: list[str]
    negative: list[str]
    lag: str
    why: str


class Domestic(BaseModel):
    news: list[NewsItem]
    calendar: list[CalendarEvent]
    impact_cards: list[ImpactCard]
