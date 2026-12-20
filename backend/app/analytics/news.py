"""Headline classification, impact rating and policy impact cards. Keyword rules only."""

import re
from collections.abc import Iterable
from datetime import time

from ..schemas.m08_international import Impact, NewsItem, Overlap
from ..schemas.m09_domestic import ImpactCard
from ..schemas.raw import RawNews

# First match wins, so specific topics come before broad ones.
TYPE_RULES: list[tuple[str, str]] = [
    ("Geopolitics", r"\bwar\b|missile|sanction|ceasefire|geopolit|invasion|strait of hormuz|middle east|tariff"),
    ("Earnings", r"\bq[1-4]\b.*(result|profit|revenue)|quarterly results|net profit|earnings"),
    ("Inflation", r"\bcpi\b|\bwpi\b|\bpce\b|inflation"),
    ("Jobs", r"non-?farm|payroll|unemployment|jobless"),
    ("Growth", r"\bgdp\b|\bpmi\b|\biip\b|industrial production|stimulus"),
    ("Liquidity", r"\bomo\b|\bvrrr?\b|variable rate (reverse )?repo|liquidity|open market|\bcrr\b|cash reserve"),
    (
        "Central bank",
        r"fomc|federal reserve|\bfed\b|\becb\b|\bboj\b|bank of japan|repo rate|monetary policy|\bmpc\b"
        r"|rate (cut|hike)|interest rate|fed rates|governing council|\brbi policy\b",
    ),
    ("Fiscal", r"\bgst\b|union budget|fiscal|excise|capex|capital expenditure"),
    ("Regulation", r"\bsebi\b|circular|regulation|penalt|enforcement|consultation paper"),
    ("Policy", r"\bpli\b|production[- ]linked|cabinet|scheme|subsid"),
    ("Markets", r"nifty|sensex|stocks?|shares?|market|bond|rupee|crude|\boil\b|gold"),
]
REGION_RULES: list[tuple[str, str]] = [
    ("India", r"\brbi\b|\bsebi\b|india|nifty|sensex|rupee|\bgst\b|dalal|\bnse\b|\bbse\b"),
    ("US", r"\bfed\b|fomc|federal reserve|\bu\.?s\.?\b|wall street|treasury yield|powell|nasdaq|s&p 500"),
    ("China", r"china|chinese|pboc|beijing"),
    ("Eurozone", r"\becb\b|euro ?zone|euro area|lagarde"),
    ("Japan", r"\bboj\b|bank of japan|japan"),
]
TYPE_SCORE = {
    "Central bank": 3,
    "Inflation": 3,
    "Jobs": 3,
    "Growth": 2,
    "Geopolitics": 2,
    "Fiscal": 2,
    "Liquidity": 2,
    "Policy": 1,
    "Regulation": 1,
    "Earnings": 1,
    "Markets": 1,
    "Other": 0,
}
BOOST = re.compile(
    r"surprise|unexpected|emergency|record|crash|plunge|surge|slump|hikes?\b|raises? (repo|rates?)"
    r"|cuts? (repo|rates?)|rate (cut|hike)|decision|war\b|crisis",
    re.I,
)
# Routine central-bank output that shares vocabulary with real policy news
ROUTINE = re.compile(
    r"auction result|money market operations|weekly statistical|minutes of the board|speech|appoint"
    r"|enforcement action|monetary penalty|public holiday|treasury bills?:|underwriting|application"
    r"|appeal no|settlement order|adjudication|recovery certificate|in the matter of"
    r"|opinion|personal finance|what is ",
    re.I,
)

# Opinion about what might happen is not an event, so it never produces an impact card
SPECULATIVE = re.compile(
    r"preview|\b(could|may|might|should|would|likely|unlikely|expect\w*|forecasts?|poll|hopes?|calls? for|seeks?"
    r"|urges?|wants?|ahead of|whether|if|why|what|how)\b|\?",
    re.I,
)


def classify_type(title: str) -> str:
    return next((name for name, rx in TYPE_RULES if re.search(rx, title, re.I)), "Other")


def classify_region(title: str, default: str) -> str:
    """The feed's own region wins when the title mentions it; otherwise the first region named."""
    hits = [name for name, rx in REGION_RULES if re.search(rx, title, re.I)]
    return default if default in hits or not hits else hits[0]


def session_overlap(t: time) -> Overlap:
    if t < time(6, 0):
        return "Overnight"
    if t < time(9, 15):
        return "Pre-open"
    return "NSE session" if t < time(15, 30) else "Post-close"


def surprise_score(actual: str | None, consensus: str | None) -> int:
    """0-2 points from the gap between two printed numbers such as "3.1%"; 0 when either is missing."""

    def number(s: str | None) -> float | None:
        m = re.search(r"-?\d+(?:\.\d+)?", (s or "").replace(",", ""))
        return float(m.group()) if m else None

    a, c = number(actual), number(consensus)
    if a is None or c is None:
        return 0
    gap = abs(a - c) / max(abs(c), 1.0)
    return 2 if gap >= 0.1 else 1 if gap >= 0.03 else 0


def rate_impact(kind: str, title: str, actual: str | None = None, consensus: str | None = None) -> Impact:
    if ROUTINE.search(title):
        return "Low"
    score = TYPE_SCORE.get(kind, 0) + surprise_score(actual, consensus) + (1 if BOOST.search(title) else 0)
    return "High" if score >= 4 else "Med" if score >= 2 else "Low"


def _key(title: str) -> str:
    title = re.sub(r"\s[-|]\s[^-|]{2,40}$", "", title)  # Google News appends " - Publisher"
    return " ".join(re.findall(r"[a-z0-9]+", title.lower()))


def dedupe(items: Iterable[RawNews]) -> list[RawNews]:
    """Newest first, one per normalised title."""
    seen: set[str] = set()
    out = []
    for item in sorted(items, key=lambda i: i.time_ist, reverse=True):
        key = _key(item.title)
        if key and key not in seen:
            seen.add(key)
            out.append(item)
    return out


def enrich(item: RawNews) -> NewsItem:
    kind = classify_type(item.title)
    return NewsItem(
        title=item.title,
        region=classify_region(item.title, item.region),
        type=kind,
        time_ist=item.time_ist,
        date_only=item.date_only,
        session_overlap=None if item.date_only else session_overlap(item.time_ist.time()),
        impact=rate_impact(kind, item.title),
        link=item.link,
        source=item.source,
    )


def impact_cards(items: Iterable[NewsItem], rules: list[dict], limit: int = 6) -> list[ImpactCard]:
    """At most one card per rule, from the newest headline that matches it."""
    items, cards = [i for i in items if not SPECULATIVE.search(i.title)], []
    for rule in rules:
        for item in items:
            if all(re.search(rx, item.title, re.I) for rx in rule["all"]) and any(
                re.search(rx, item.title, re.I) for rx in rule["any"]
            ):
                effect = {k: rule[k] for k in ("positive", "negative", "lag", "why")}
                card = ImpactCard(event=rule["event"], headline=item.title, link=item.link, **effect)
                cards.append((item.time_ist, card))
                break
    return [c for _, c in sorted(cards, key=lambda x: x[0], reverse=True)[:limit]]
