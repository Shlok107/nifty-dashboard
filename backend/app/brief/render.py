"""Brief -> plain text and HTML, plus the optional PNG chart."""

import asyncio
import base64
import io
import logging
from datetime import datetime

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .. import clock
from ..schemas.snapshot import ChartData
from ..settings import BASE_DIR
from .build import Brief

log = logging.getLogger(__name__)
_env = Environment(
    loader=FileSystemLoader(BASE_DIR / "templates", encoding="utf-8"),
    autoescape=lambda name: bool(name) and ".html" in name,  # headlines come from outside
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render(brief: Brief, chart_src: str | None = None) -> tuple[str, str]:
    return (
        _env.get_template("brief.txt.j2").render(b=brief),
        _env.get_template("brief.html.j2").render(b=brief, chart_src=chart_src),
    )


def data_uri(png: bytes | None) -> str | None:
    return "data:image/png;base64," + base64.b64encode(png).decode() if png else None


async def chart_image(pipeline) -> bytes | None:
    if not pipeline.s.brief_include_chart:
        return None
    try:
        return await asyncio.to_thread(_draw, await pipeline.chart("6M"))
    except ImportError:
        log.warning("BRIEF_INCLUDE_CHART needs matplotlib (pip install matplotlib). Sending without the chart.")
    except Exception:  # an optional picture must not stop the email
        log.exception("The chart could not be drawn. Sending without it.")
    return None


def _draw(chart: ChartData) -> bytes:
    from matplotlib.figure import Figure  # no pyplot: it keeps global state and is not thread-safe

    days = [datetime.fromtimestamp(c.time, clock.IST) for c in chart.candles]
    fig = Figure(figsize=(6.4, 2.6), dpi=150, layout="constrained")
    ax = fig.subplots()
    ax.plot(days, [c.close for c in chart.candles], color="#1b2550", linewidth=1.6, label="Nifty 50 close")
    ax.plot(days, [c.ema20 for c in chart.candles], color="#2f6fe0", linewidth=1.1, label="EMA 20")
    ax.plot(days, [c.ema50 for c in chart.candles], color="#c26a00", linewidth=1.1, label="EMA 50")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e3e7f2")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    ax.tick_params(labelsize=7)
    ax.legend(fontsize=7, frameon=False, ncols=3, loc="upper left", bbox_to_anchor=(0, 1.14))
    if chart.meta.mode == "seeded":
        ax.text(0.5, 0.5, "SIMULATED", transform=ax.transAxes, ha="center", va="center", fontsize=26, alpha=0.15)
    out = io.BytesIO()
    fig.savefig(out, format="png")
    return out.getvalue()
