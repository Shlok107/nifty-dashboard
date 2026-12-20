"""Write the seeded snapshot and charts that the UI shows when no backend is running.

The clock is pinned to the seed day's evening so the files only change when the code does."""

import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "web" / "fixtures"


async def main(data_dir: str) -> None:
    os.environ.update(DATA_MODE="seeded", DATA_DIR=data_dir, SMTP_USER="", SMTP_PASSWORD="")
    from app import clock
    from app.pipeline import Pipeline
    from app.settings import Settings
    from app.store import Store

    clock.now = lambda: datetime(2026, 12, 20, 12, 0, tzinfo=clock.IST)
    settings = Settings()
    pipeline = Pipeline(settings, Store(settings.data_dir))
    snap = await pipeline.build()
    charts = {tf: (await pipeline.chart(tf)).model_dump(mode="json") for tf in ("1D", "1W", "1M", "6M", "1Y", "MAX")}
    OUT.mkdir(exist_ok=True)
    for name, body in (("snapshot", snap.model_dump(mode="json")), ("charts", charts)):
        text = json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "\n"
        (OUT / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")


with tempfile.TemporaryDirectory() as tmp:
    asyncio.run(main(tmp))
