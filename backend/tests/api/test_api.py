import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.snapshot import Snapshot


@pytest.fixture
def client(settings):
    with TestClient(app) as c:
        yield c


def test_snapshot_is_complete_and_seeded(client):
    r = client.get("/api/snapshot")
    snap = Snapshot.model_validate(r.json())
    assert [m.id for m in snap.modules] == list(range(1, 11))
    assert {m.meta.mode for m in snap.modules} == {"seeded"}
    idx = snap.modules[0].data
    assert idx.ltp == 25728.55
    assert (idx.year.low, idx.year.high) == (22179.90, 26373.20)
    assert snap.modules[6].data.excluded == []
    assert "+05:30" in r.text and "NaN" not in r.text


def test_etag(client):
    r = client.get("/api/snapshot")
    assert client.get("/api/snapshot", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get("/api/snapshot", headers={"If-None-Match": '"other"'}).status_code == 200


@pytest.mark.parametrize("i", range(1, 11))
def test_module_and_exports(client, i):
    body = client.get(f"/api/modules/{i}").json()
    assert body["id"] == i
    r = client.get(f"/api/export/{i}.csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text.lstrip("\ufeff"))))
    assert rows and None not in rows[0]
    assert json.loads(client.get(f"/api/export/{i}.json").text)["key"] == body["key"]


def test_unknown_module(client):
    assert client.get("/api/modules/11").status_code == 404
    assert client.get("/api/export/0.csv").status_code == 404
    assert len(client.get("/api/export/snapshot.json").json()["modules"]) == 10


@pytest.mark.parametrize(("tf", "count"), [("1D", 75), ("1W", 125), ("1M", 22), ("6M", 126), ("1Y", 252)])
def test_chart(client, tf, count):
    body = client.get("/api/chart", params={"tf": tf}).json()
    assert len(body["candles"]) == count
    last = body["candles"][-1]
    assert last["close"] == 25728.55
    assert all(
        c["low"] <= min(c["open"], c["close"]) and c["high"] >= max(c["open"], c["close"]) for c in body["candles"]
    )
    assert len(body["cone"]) == (0 if tf in ("1D", "1W") else 20)
    times = [c["time"] for c in body["candles"]]
    assert times == sorted(set(times))


def test_chart_max_and_bad_timeframe(client):
    assert len(client.get("/api/chart", params={"tf": "MAX"}).json()["candles"]) > 200
    assert client.get("/api/chart", params={"tf": "2D"}).status_code == 422


def test_options_by_expiry(client):
    data = client.get("/api/modules/4").json()["data"]
    second = data["expiries"][1]["date"]
    assert client.get("/api/options", params={"expiry": second}).json()["data"]["expiry"] == second
    assert client.get("/api/options", params={"expiry": "2030-01-01"}).status_code == 404
    assert client.get("/api/options", params={"expiry": "../x"}).status_code == 422


def test_refresh_is_rate_limited(client):
    assert client.post("/api/refresh").json()["ok"] is True
    r = client.post("/api/refresh")
    assert r.status_code == 429 and 1 <= r.json()["retry_after"] <= 20


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["brief"]["state"] == "not_configured"


def test_cors_only_for_the_dev_server(client):
    ok = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert (
        "access-control-allow-origin"
        not in client.get("/api/health", headers={"Origin": "https://evil.example"}).headers
    )
