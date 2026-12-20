"""Macro shocks against the sector sensitivity matrix, and the GIFT Nifty gap."""

from ..schemas.m05_macro import Cell, ShockRow

FLAT_GAP_PCT = 0.2


def gift_gap(gift: float, prev_close: float) -> tuple[float, str]:
    gap = (gift - prev_close) / prev_close * 100
    return gap, "gap-up" if gap > FLAT_GAP_PCT else "gap-down" if gap < -FLAT_GAP_PCT else "flat"


def shock_rows(matrix: list[dict], moves: dict[str, float | None]) -> list[ShockRow]:
    """`moves` maps a tile key to today's move, in percent or (for yields) basis points."""
    rows = []
    for shock in matrix:
        move = moves.get(shock["watch"])
        # every shock in the fixture is an upward move of its watched series (INR -2 % = USD/INR +2 %)
        active = move is not None and move > shock["size"] / 2
        rows.append(
            ShockRow(
                key=shock["key"],
                label=shock["label"],
                active=active,
                move=move,
                unit=shock["unit"],
                cells=[Cell(sector=k, **v) for k, v in shock["cells"].items()],
            )
        )
    return rows
