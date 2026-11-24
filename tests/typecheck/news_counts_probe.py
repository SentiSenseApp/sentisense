"""Type-checker probe for event counts and headline scores (checked by tests/test_typecheck_probes.py, not run).

A caller must be able to read every key the docs list, ``from`` and ``to`` included, straight
from the typed ``data`` of each method, without a cast and without a type-checker error.
"""

from typing import Dict, List, Optional

from sentisense import (
    EventCategory,
    EventCountsDay,
    HeadlineScore,
    HeadlineScoreCounts,
    HeadlineScoreLevel,
    HeadlineScoresDay,
    SentiSenseClient,
)


def read_event_counts(client: SentiSenseClient) -> None:
    data = client.get_event_counts("AAPL", days=7).data
    market = client.get_market_event_counts(from_date="2026-11-01", to_date="2026-11-22").data
    entity: str = data["entity"]
    first: str = data["from"]
    last: str = data["to"]
    as_of: Optional[str] = data["asOf"]
    timezone: str = data["timezone"]
    coverage_start: Optional[str] = market["coverageStart"]
    category: EventCategory = data["categories"][0]
    event_types: List[str] = category["eventTypes"]
    day: EventCountsDay = data["days"][0]
    counts: Dict[str, int] = day["categories"]
    totals = (day["date"], day["headlines"], day["classified"], day["noEvent"], day["withEvent"])
    print(entity, first, last, as_of, timezone, coverage_start, category["key"], category["name"],
          event_types, counts, totals)


def read_headline_scores(client: SentiSenseClient) -> None:
    data = client.get_headline_scores("AAPL", days=7).data
    market = client.get_market_headline_scores().data
    score: HeadlineScore = data["scores"][0]
    strong_from: float = score["strongFrom"]
    level: HeadlineScoreLevel = score["levels"][0]
    level_from: float = level["from"]
    level_to: Optional[float] = level["to"]
    strong: bool = level["strong"]
    day: HeadlineScoresDay = market["days"][0]
    counts: HeadlineScoreCounts = day["scores"]["UNCERTAINTY"]
    per_level: List[int] = counts["levels"]
    totals = (day["date"], day["headlines"], day["rated"], day["strongHeadlines"],
              counts["rated"], counts["strong"])
    print(data["from"], data["to"], data["asOf"], data["coverageStart"], score["key"],
          score["name"], score["strongLabel"], strong_from, level["name"], level_from, level_to,
          strong, per_level, totals)
