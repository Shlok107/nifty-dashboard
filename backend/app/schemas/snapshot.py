from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from ..clock import MarketStatus
from .m01_index import Candle, IndexStats, Timeframe
from .m02_levels import Levels
from .m03_metrics import Metrics
from .m04_options import OptionsData
from .m05_macro import Macro
from .m06_projections import ConePoint, Projections
from .m07_summary import Summary
from .m08_international import International
from .m09_domestic import Domestic
from .m10_sectors import Sectors
from .meta import Meta, ModuleEnvelope


class IndexStatsModule(ModuleEnvelope[IndexStats]):
    key: Literal["index_stats"] = "index_stats"


class LevelsModule(ModuleEnvelope[Levels]):
    key: Literal["levels"] = "levels"


class MetricsModule(ModuleEnvelope[Metrics]):
    key: Literal["metrics"] = "metrics"


class OptionsModule(ModuleEnvelope[OptionsData]):
    key: Literal["options"] = "options"


class MacroModule(ModuleEnvelope[Macro]):
    key: Literal["macro"] = "macro"


class ProjectionsModule(ModuleEnvelope[Projections]):
    key: Literal["projections"] = "projections"


class SummaryModule(ModuleEnvelope[Summary]):
    key: Literal["summary"] = "summary"


class InternationalModule(ModuleEnvelope[International]):
    key: Literal["international"] = "international"


class DomesticModule(ModuleEnvelope[Domestic]):
    key: Literal["domestic"] = "domestic"


class SectorsModule(ModuleEnvelope[Sectors]):
    key: Literal["sectors"] = "sectors"


Module = (
    IndexStatsModule
    | LevelsModule
    | MetricsModule
    | OptionsModule
    | MacroModule
    | ProjectionsModule
    | SummaryModule
    | InternationalModule
    | DomesticModule
    | SectorsModule
)


class BriefStatus(BaseModel):
    state: Literal["disabled", "not_configured", "pending", "sent", "failed"]
    last_sent_date: str | None = None
    next_run_ist: datetime | None = None
    error: str | None = None


class Snapshot(BaseModel):
    generated_at_ist: datetime
    market_status: MarketStatus
    next_poll_seconds: int
    app_version: str
    brief: BriefStatus
    modules: list[Module]  # always all 10, in order


class ChartData(BaseModel):
    timeframe: Timeframe
    meta: Meta
    candles: list[Candle]
    cone: list[ConePoint]


class RefreshResult(BaseModel):
    ok: bool
    generated_at_ist: datetime


class SourceHealth(BaseModel):
    source: str
    last_success: datetime | None = None
    last_failure: datetime | None = None
    last_error: str | None = None


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    uptime_seconds: int
    data_mode: str
    snapshot_at: datetime | None
    providers: list[SourceHealth]
    next_runs: dict[str, datetime | None]
    brief: BriefStatus
