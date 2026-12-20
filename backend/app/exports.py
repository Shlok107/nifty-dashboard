"""CSV export: the main table of each module."""

import csv
import io
from typing import Any

from .schemas.snapshot import Module


def _rows(module: Module) -> list[dict[str, Any]]:
    d = module.data.model_dump(mode="json")
    if module.id == 1:
        flat = {}
        for k, v in d.items():
            flat |= {f"{k}_{n}": x for n, x in v.items()} if isinstance(v, dict) else {k: v}
        return [flat]
    if module.id == 2:
        return d["ladder"]
    if module.id == 3:
        scalars = [{"metric": k, "value": v} for k, v in d.items() if not isinstance(v, (list, dict))]
        return scalars + [
            {"metric": f"{kind}{r['period']}", "value": r[kind]}
            for r in d["moving_averages"]
            for kind in ("sma", "ema")
        ]
    if module.id == 4:
        return d["strikes"]
    if module.id == 5:
        return [{k: v for k, v in t.items() if k != "spark"} for t in d["tiles"]]
    if module.id == 6:
        return [{**s, "triggers": "; ".join(s["triggers"])} for s in d["scenarios"]]
    if module.id == 7:
        return d["components"]
    if module.id in (8, 9):
        return d["news"]
    return d["sectors"]


def _safe(value: Any) -> Any:
    """Headlines come from the internet. A leading = + - @ would run as a formula in a spreadsheet."""
    return f"'{value}" if isinstance(value, str) and value[:1] in "=+-@\t\r" and value else value


def to_csv(module: Module) -> str:
    rows = _rows(module)
    buf = io.StringIO(newline="")
    if rows:
        writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: _safe(v) for k, v in r.items()} for r in rows)
    return buf.getvalue()
