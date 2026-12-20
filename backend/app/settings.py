"""All configuration. Values come from the environment or .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent
FIXTURES = BASE_DIR / "fixtures"
APP_VERSION = "1.0.0"


def _google(query: str) -> str:
    return f"https://news.google.com/rss/search?q={query}+when:7d&hl=en-IN&gl=IN&ceid=IN:en"


# Every URL returned dated items on 2026-12-20. Dropped: Moneycontrol (newest item was from April 2024) and
# PIB (items carry no date, so they cannot be placed on a timeline).
DEFAULT_FEEDS = [
    {"name": "RBI", "url": "https://www.rbi.org.in/pressreleases_rss.xml", "region": "India"},
    {"name": "SEBI", "url": "https://www.sebi.gov.in/sebirss.xml", "region": "India"},
    {"name": "Federal Reserve", "url": "https://www.federalreserve.gov/feeds/press_all.xml", "region": "US"},
    {"name": "ECB", "url": "https://www.ecb.europa.eu/rss/press.html", "region": "Eurozone"},
    {"name": "BoJ", "url": "https://www.boj.or.jp/en/rss/whatsnew.xml", "region": "Japan"},
    {
        "name": "ET Markets",
        "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "region": "India",
    },
    {"name": "Google: RBI policy", "url": _google("%22RBI+policy%22"), "region": "India"},
    {"name": "Google: GST Council", "url": _google("%22GST+Council%22"), "region": "India"},
    {"name": "Google: FOMC", "url": _google("FOMC"), "region": "US"},
    {"name": "Google: China PMI", "url": _google("%22China+PMI%22"), "region": "China"},
    {"name": "Google: Nifty", "url": _google("Nifty"), "region": "India"},
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR.parent.parent / ".env", env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    host: str = "127.0.0.1"
    port: int = 8000
    tz_name: Literal["Asia/Kolkata"] = "Asia/Kolkata"  # every market rule assumes IST
    log_level: str = "INFO"
    admin_token: str = ""

    data_mode: Literal["auto", "seeded"] = "auto"
    enable_nse: bool = True
    enable_yahoo: bool = True
    enable_rss: bool = True
    upstox_access_token: str = ""
    india_10y_yield: float | None = None
    nifty_lot_size: int = Field(65, gt=0)
    risk_free_rate: float = 0.065
    poll_open_seconds: int = Field(60, ge=15)
    poll_extended_seconds: int = Field(300, ge=15)
    poll_closed_seconds: int = Field(1800, ge=15)
    feeds: list[dict[str, str]] = DEFAULT_FEEDS
    data_dir: Path = BASE_DIR.parent / "data"

    bias_weights: dict[str, float] = {
        "trend": 0.25,
        "momentum": 0.15,
        "breadth": 0.10,
        "options": 0.15,
        "volatility": 0.10,
        "flows": 0.15,
        "macro": 0.10,
    }

    brief_enabled: bool = True
    brief_time: str = "08:00"
    brief_days: Literal["daily", "trading_days"] = "daily"
    brief_include_chart: bool = False
    email_to: str = ""
    email_from: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = Field("", repr=False)
    dashboard_public_url: str = ""

    @field_validator("brief_time")
    @classmethod
    def _valid_time(cls, v: str) -> str:
        hour, _, minute = v.partition(":")
        if not (hour.isdigit() and minute.isdigit() and int(hour) < 24 and int(minute) < 60):
            raise ValueError("BRIEF_TIME must look like 08:00")
        return f"{int(hour):02d}:{int(minute):02d}"

    @property
    def brief_hour_minute(self) -> tuple[int, int]:
        hour, minute = self.brief_time.split(":")
        return int(hour), int(minute)

    @property
    def recipients(self) -> list[str]:
        return [a.strip() for a in self.email_to.split(",") if a.strip()]

    @property
    def sender(self) -> str:
        return self.email_from or self.smtp_user

    @property
    def smtp_ready(self) -> bool:
        return bool(self.smtp_host and self.smtp_user and self.smtp_password and self.sender and self.recipients)


@lru_cache
def get_settings() -> Settings:
    return Settings()
