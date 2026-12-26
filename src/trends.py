"""Topic research: Google Trends via pytrends, with curated fallback.

Never let research failure stop the pipeline — if Trends is unreachable the
bot falls back to the curated topic bank in config/pillars.yaml.
"""
from __future__ import annotations

import random

from . import config

TREND_QUERIES = [
    "health technology",
    "sleep tracker",
    "wearable",
    "screen time",
    "AI doctor",
    "brain health",
    "biohacking",
]

FALLBACK_REGION = "US"


def _pytrends_rising() -> list[str]:
    from pytrends.req import TrendReq

    pytrends = TrendReq(hl="en-US", tz=0)
    out: list[str] = []
    for q in TREND_QUERIES[:3]:
        try:
            pytrends.build_payload([q], timeframe="now 7-d", geo="US")
            related = pytrends.related_queries()
            rising = related.get(q, {}).get("rising")
            if rising is not None:
                for _, row in rising.head(3).iterrows():
                    out.append(str(row["query"]))
        except Exception:
            continue
    return out


def trending_topics() -> list[str]:
    try:
        topics = _pytrends_rising()
        if topics:
            return topics
    except Exception:
        pass
    return []


def pick_topic(pillar: dict, used: list[str], rnd: random.Random) -> str:
    """Pick a fresh topic for a pillar: trends first, curated bank second."""
    candidates = []
    for t in trending_topics():
        if pillar["id"] in ("body", "techvs", "future", "myth", "biohack"):
            candidates.append(t)
    candidates += list(pillar.get("topics", []))
    candidates = [c for c in candidates if c.lower() not in {u.lower() for u in used}]
    if not candidates:
        candidates = [f"{pillar['name']} special #{rnd.randint(1, 99)}"]
    return rnd.choice(candidates)
