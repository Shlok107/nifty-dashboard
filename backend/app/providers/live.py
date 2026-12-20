"""Builds the live clients that settings allow. A client that is None is skipped by every chain."""

from ..settings import Settings
from .nse import Nse
from .rss import Rss
from .upstox import Upstox
from .yahoo import Yahoo


class LiveSources:
    def __init__(self, s: Settings) -> None:
        self.yahoo = Yahoo(s.data_dir) if s.enable_yahoo else None
        self.nse = Nse() if s.enable_nse else None
        self.upstox = Upstox(s.upstox_access_token) if s.upstox_access_token else None
        self.rss = Rss(s.feeds) if s.enable_rss else None

    async def close(self) -> None:
        for client in (self.nse, self.upstox, self.rss):
            if client:
                await client.close()
