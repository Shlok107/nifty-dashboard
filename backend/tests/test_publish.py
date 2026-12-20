import json
from datetime import date, datetime

from app import clock
from app.pipeline import Pipeline
from app.publish import pause, publish, restore_history, save_history
from app.store import Store


async def test_every_file_the_page_asks_for(settings, tmp_path):
    await publish(Pipeline(settings, Store(settings.data_dir)), tmp_path)
    api = tmp_path / "api"
    snap = json.loads((api / "snapshot.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in snap["modules"]] == list(range(1, 11))
    expiries = [e["date"] for e in snap["modules"][3]["data"]["expiries"]]
    for e in expiries:
        assert json.loads((api / f"options-{e}.json").read_text(encoding="utf-8"))["data"]["expiry"] == e
    assert {p.name for p in api.glob("chart-*")} == {f"chart-{t}.json" for t in ("1D", "1W", "1M", "6M", "1Y", "MAX")}
    assert len(list((api / "export").iterdir())) == 20
    assert (api / "export" / "1.csv").read_text(encoding="utf-8").startswith("\ufeff")
    assert json.loads((api / "health.json").read_text(encoding="utf-8"))["status"] == "ok"


def test_history_survives_a_lost_cache(tmp_path):
    old, new, dump = tmp_path / "a", tmp_path / "b", tmp_path / "history.sql"
    Store(old).upsert(date(2026, 12, 18), close=25728.55)
    save_history(old / "history.db", dump)
    first = dump.read_text(encoding="utf-8")
    Store(old).upsert(date(2026, 12, 18), close=25728.55)
    save_history(old / "history.db", dump)
    assert dump.read_text(encoding="utf-8") == first  # no change, so nothing to commit
    restore_history(new / "history.db", dump)
    assert Store(new).recent("close", 5) == [25728.55]


def test_pace():
    def at(day, hour, minute):
        return pause(datetime(2026, 12, day, hour, minute, tzinfo=clock.IST))

    assert [at(21, 8, 44), at(21, 8, 45), at(21, 15, 49), at(21, 15, 50)] == ["wait-14", "wait-4", "wait-4", "wait-14"]
    assert [at(20, 11, 0), at(25, 11, 0)] == ["wait-14", "wait-14"]  # Sunday, Christmas
