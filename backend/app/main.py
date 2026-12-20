"""FastAPI app: /api/* plus the static dashboard at /."""

import hashlib
import logging
import secrets
import time
from contextlib import asynccontextmanager
from datetime import date
from logging.handlers import RotatingFileHandler
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import clock
from .brief import send
from .brief.build import Brief, build_brief
from .brief.render import chart_image, data_uri, render
from .exports import to_csv
from .pipeline import Pipeline
from .providers.live import LiveSources
from .scheduler import Scheduler
from .schemas.m01_index import Timeframe
from .schemas.snapshot import ChartData, Health, Module, OptionsModule, RefreshResult, Snapshot
from .settings import APP_VERSION, BASE_DIR, get_settings
from .store import Store

log = logging.getLogger(__name__)
REFRESH_SECONDS = 20


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    log_file = settings.data_dir / "logs" / "app.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8", delay=True),
        ],
    )
    for noisy in ("apscheduler", "httpx"):  # one line per tick or request otherwise
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if settings.brief_enabled and not settings.smtp_ready:
        log.warning("The morning email is off until SMTP_USER and SMTP_PASSWORD are set in .env")
    app.state.started = time.monotonic()
    app.state.last_refresh = float("-inf")
    live = LiveSources(settings) if settings.data_mode == "auto" else None
    app.state.pipeline = pipeline = Pipeline(settings, Store(settings.data_dir), live)
    if not pipeline.load_saved():
        await (pipeline.show_seeded() if live else pipeline.build())
    app.state.scheduler = scheduler = Scheduler(pipeline)
    scheduler.start()
    yield
    scheduler.stop()
    if live:
        await live.close()


app = FastAPI(title="Nifty Market Intelligence", version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["ETag"],
)


def _pipeline(request: Request) -> Pipeline:
    return request.app.state.pipeline


def _snapshot(request: Request) -> Snapshot:
    """The stored snapshot with the fields that move between builds brought up to date."""
    p, now = _pipeline(request), clock.now()
    return p.snapshot.model_copy(update={"market_status": clock.market_status(now), "brief": p.brief_status(now)})


def _module(request: Request, module_id: int) -> Module:
    if not 1 <= module_id <= 10:
        raise HTTPException(404, "Module ids run from 1 to 10")
    return _snapshot(request).modules[module_id - 1]


@app.get("/api/health")
async def health(request: Request) -> Health:
    p, now = _pipeline(request), clock.now()
    brief = p.brief_status(now)
    return Health(
        status="ok",
        version=APP_VERSION,
        uptime_seconds=int(time.monotonic() - request.app.state.started),
        data_mode=p.s.data_mode,
        snapshot_at=p.snapshot.generated_at_ist,
        providers=list(p.chain.health.values()),
        next_runs=request.app.state.scheduler.next_runs(now),
        brief=brief,
    )


@app.get("/api/snapshot", response_model=Snapshot)
async def snapshot(request: Request) -> Response:
    body = _snapshot(request).model_dump_json().encode()
    etag = f'"{hashlib.sha256(body).hexdigest()[:20]}"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if etag in (t.strip().removeprefix("W/") for t in request.headers.get("if-none-match", "").split(",")):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


@app.get("/api/modules/{module_id}")
async def module(request: Request, module_id: int) -> Module:
    return _module(request, module_id)


@app.get("/api/chart")
async def chart(request: Request, tf: Timeframe = "6M") -> ChartData:
    return await _pipeline(request).chart(tf)


@app.get("/api/options")
async def options(request: Request, expiry: date) -> OptionsModule:
    try:
        return await _pipeline(request).options_for(expiry)
    except KeyError:
        raise HTTPException(404, "That expiry is not listed") from None


@app.post("/api/refresh", responses={429: {"description": "Too soon"}})
async def refresh(request: Request) -> RefreshResult:
    waited = time.monotonic() - request.app.state.last_refresh
    if waited < REFRESH_SECONDS:
        wait = int(REFRESH_SECONDS - waited) + 1
        return JSONResponse(
            {"detail": "Please wait before refreshing again", "retry_after": wait}, 429, {"Retry-After": str(wait)}
        )
    request.app.state.last_refresh = time.monotonic()
    snap = await _pipeline(request).build(force=True)
    return RefreshResult(ok=True, generated_at_ist=snap.generated_at_ist)


def _download(body: str, media: str, name: str) -> Response:
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/export/snapshot.json")
async def export_snapshot(request: Request) -> Response:
    return _download(_snapshot(request).model_dump_json(indent=1), "application/json", "nifty-snapshot.json")


@app.get("/api/export/{module_id}.csv")
async def export_csv(request: Request, module_id: int) -> Response:
    m = _module(request, module_id)
    # the BOM makes Excel read ₹ and – correctly
    return _download("\ufeff" + to_csv(m), "text/csv; charset=utf-8", f"nifty-{m.key}.csv")


@app.get("/api/export/{module_id}.json")
async def export_json(request: Request, module_id: int) -> Response:
    m = _module(request, module_id)
    return _download(m.model_dump_json(indent=1), "application/json", f"nifty-{m.key}.json")


@app.get("/api/brief", response_model=Brief)
async def brief(request: Request, format: Literal["json", "html", "text"] = "json") -> Response:
    p = _pipeline(request)
    b = build_brief(_snapshot(request), p.s.dashboard_public_url)
    if format == "json":
        return Response(b.model_dump_json(), media_type="application/json")
    text, html = render(b, data_uri(await chart_image(p)) if format == "html" else None)
    if format == "text":
        return Response(text, media_type="text/plain; charset=utf-8")
    policy = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"
    return Response(html, media_type="text/html; charset=utf-8", headers={"Content-Security-Policy": policy})


@app.post("/api/brief/send")
async def send_brief(request: Request, x_admin_token: Annotated[str, Header()] = "") -> dict[str, bool]:
    p = _pipeline(request)
    if not p.s.admin_token:
        raise HTTPException(403, "Set ADMIN_TOKEN in .env to use this")
    if not secrets.compare_digest(x_admin_token.encode(), p.s.admin_token.encode()):
        raise HTTPException(401, "Wrong or missing X-Admin-Token")
    try:
        await send.deliver(p, retry=False)
    except send.NotConfigured as e:
        raise HTTPException(503, str(e)) from None
    except send.AlreadySent as e:
        raise HTTPException(409, str(e)) from None
    except send.SendFailed as e:
        raise HTTPException(502, str(e)) from None
    return {"ok": True}


STATIC = BASE_DIR / "static_ui"
if (STATIC / "index.html").exists():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="ui")

if __name__ == "__main__":  # python -m app.main: HOST and PORT come from .env
    import uvicorn

    uvicorn.run("app.main:app", host=get_settings().host, port=get_settings().port)
