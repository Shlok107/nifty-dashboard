import json
from datetime import datetime, time, timedelta

import pytest

from app.analytics import macro, news, sectors
from app.clock import IST
from app.schemas.raw import RawNews
from app.settings import FIXTURES

RULES = json.loads((FIXTURES / "policy_impacts.json").read_text(encoding="utf-8"))["rules"]
MATRIX = json.loads((FIXTURES / "sensitivity.json").read_text(encoding="utf-8"))["shocks"]


def item(title, region="India", minutes=0):
    when = datetime(2026, 12, 18, 10, tzinfo=IST) + timedelta(minutes=minutes)
    return RawNews(title=title, source="t", region=region, time_ist=when)


@pytest.mark.parametrize(
    ("t", "bucket"),
    [
        (time(2, 0), "Overnight"),
        (time(6, 0), "Pre-open"),
        (time(9, 14), "Pre-open"),
        (time(9, 15), "NSE session"),
        (time(15, 29), "NSE session"),
        (time(15, 30), "Post-close"),
        (time(23, 59), "Post-close"),
    ],
)
def test_session_overlap(t, bucket):
    assert news.session_overlap(t) == bucket


@pytest.mark.parametrize(
    ("title", "kind", "region", "impact"),
    [
        ("RBI raises repo rate by 50 bps in surprise move", "Central bank", "India", "High"),
        ("Federal Reserve issues FOMC statement", "Central bank", "US", "Med"),
        ("China PMI slips below 50", "Growth", "China", "Med"),
        ("Money Market Operations as on December 18, 2026", "Markets", "India", "Low"),
        ("Company X wins award", "Other", "India", "Low"),
    ],
)
def test_classification(title, kind, region, impact):
    got = news.enrich(item(title))
    assert (got.type, got.region, got.impact) == (kind, region, impact)


def test_surprise_raises_impact():
    assert news.surprise_score("3.5%", "3.1%") == 2 and news.surprise_score("3.1%", "3.1%") == 0
    assert news.surprise_score(None, "3.1%") == 0 and news.surprise_score("4.2%", "4.0%") == 1
    assert news.rate_impact("Inflation", "US CPI (Dec)") == "Med"
    assert news.rate_impact("Inflation", "US CPI (Dec)", "3.5%", "3.1%") == "High"


def test_dedupe_keeps_newest_and_ignores_publisher():
    got = news.dedupe(
        [
            item("Nifty ends higher - Mint"),
            item("Nifty ends higher - Business Standard", minutes=5),
            item("Other story"),
            item("!!!"),
        ]
    )
    assert [i.title for i in got] == ["Nifty ends higher - Business Standard", "Other story"]


@pytest.mark.parametrize(
    ("title", "event"),
    [
        ("RBI cuts repo rate by 25 bps", "RBI repo rate cut"),
        ("RBI MPC raises repo rate 50 bps to 6%", "RBI repo rate hike"),
        ("RBI to conduct variable rate reverse repo auction", "RBI liquidity absorption (VRRR / OMO sale)"),
        ("SEBI tightens index options margin rules", "SEBI derivatives rule change"),
    ],
)
def test_impact_cards(title, event):
    cards = news.impact_cards([news.enrich(item(title))], RULES)
    assert [c.event for c in cards] == [event]
    assert cards[0].positive or cards[0].negative


@pytest.mark.parametrize(
    "title",
    ["RBI Policy Preview: Next Rate Cut Could Be On The Anvil", "Will RBI cut repo rate?", "Nifty ends flat"],
)
def test_impact_cards_ignore_speculation_and_unrelated(title):
    assert news.impact_cards([news.enrich(item(title))], RULES) == []


def test_impact_cards_empty():
    assert news.impact_cards([news.enrich(item("Nifty ends flat"))], RULES) == []


def test_gift_gap():
    assert macro.gift_gap(25820, 25728.55) == (pytest.approx(0.3554, abs=1e-3), "gap-up")
    assert macro.gift_gap(25730, 25728.55)[1] == "flat" and macro.gift_gap(25600, 25728.55)[1] == "gap-down"


def test_shocks():
    rows = {r.key: r for r in macro.shock_rows(MATRIX, {"brent": 5.1, "usdinr": 0.9, "us10y": -20, "dxy": None})}
    assert len(rows) == 6 and all(len(r.cells) == 11 for r in rows.values())
    assert rows["crude_up"].active and not rows["inr_down"].active
    assert not rows["us10y_up"].active  # a fall in yields is the opposite shock
    assert not rows["dxy_up"].active and rows["gold_up"].move is None
    assert all(-2 <= c.score <= 2 and c.why for r in rows.values() for c in r.cells)


def test_sector_maths():
    assert sectors.points_contribution(10, 2, 25000) == pytest.approx(50)
    assert sectors.relative_strength(10, 5) == pytest.approx(4.7619, abs=1e-4)
    assert sectors.relative_strength(None, 5) is None
    assert sectors.pct_change(110, 100) == pytest.approx(10) and sectors.pct_change(110, None) is None
    assert sectors.range_position(0, 10, 4) == 0.4 and sectors.range_position(0, 10, 12) == 1
    assert sectors.range_position(5, 5, 5) == 0.5
