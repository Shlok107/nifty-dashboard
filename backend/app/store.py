"""Daily history (SQLite) and small runtime state (state.json). Only real data goes into history."""

import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any

from .cache import atomic_write

COLUMNS = ("close", "pcr_oi", "max_pain", "fii_net", "dii_net", "vix", "advances", "declines", "turnover_cr")


class Store:
    def __init__(self, data_dir: Path) -> None:
        self.dir = data_dir
        data_dir.mkdir(parents=True, exist_ok=True)
        self._db = data_dir / "history.db"
        self._state = data_dir / "state.json"
        cols = ", ".join(f"{c} REAL" for c in COLUMNS)
        with closing(self._connect()) as con, con:
            con.execute(f"CREATE TABLE IF NOT EXISTS eod (day TEXT PRIMARY KEY, {cols})")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db, timeout=10)

    def upsert(self, day: date, **values: float | None) -> None:
        """Fills only the given columns, so late flows do not erase the 15:45 row."""
        values = {k: v for k, v in values.items() if v is not None}
        if unknown := set(values) - set(COLUMNS):
            raise ValueError(f"unknown columns {unknown}")
        if not values:
            return
        names, marks = ", ".join(values), ", ".join("?" * len(values))
        updates = ", ".join(f"{k}=excluded.{k}" for k in values)
        with closing(self._connect()) as con, con:
            con.execute(
                f"INSERT INTO eod (day, {names}) VALUES (?, {marks}) ON CONFLICT(day) DO UPDATE SET {updates}",
                (day.isoformat(), *values.values()),
            )

    def recent(self, column: str, limit: int) -> list[float]:
        """Last `limit` known values of one column, oldest first."""
        if column not in COLUMNS:
            raise ValueError(column)
        with closing(self._connect()) as con:
            rows = con.execute(
                f"SELECT {column} FROM eod WHERE {column} IS NOT NULL ORDER BY day DESC LIMIT ?", (limit,)
            ).fetchall()
        return [r[0] for r in reversed(rows)]

    def state(self) -> dict[str, Any]:
        try:
            data = json.loads(self._state.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except ValueError:
            return {}

    def set_state(self, **changes: Any) -> None:
        atomic_write(self._state, json.dumps({**self.state(), **changes}, indent=1))
