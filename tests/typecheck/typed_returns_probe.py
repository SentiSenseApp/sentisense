"""Type-checker probe for the typed dictionary returns (checked by tests/test_typecheck_probes.py, not run).

A typed caller reads keys straight off the returns of the profile, chart, fundamentals,
analyst consensus, Market Mood, story and metric methods, without a cast, and the declared
value types flow into its own annotations. ``tests/test_typed_returns.py`` checks the other
side: a misspelt key on the same returns is a type error.
"""

from typing import Dict, List, Optional

from sentisense import (
    AnalystConsensusHistoryPoint,
    ChartDataPoint,
    FundamentalsStatement,
    InstitutionOptionPosition,
    MarketMoodHistoryPoint,
    MarketMoodSectorSummary,
    MarketMoodSignal,
    SentiSenseClient,
    ServingMetric,
    StockProfileShareClass,
    StoryTimelineEntry,
)


def read_profile_and_chart(client: SentiSenseClient) -> None:
    profile = client.get_stock_profile("BRK.B")
    name: str = profile["name"]
    market_cap: float = profile["marketCap"]
    image: Optional[str] = profile.get("imageUrl")
    classes: List[StockProfileShareClass] = profile["shareClasses"]
    primary: bool = classes[0]["primary"]
    described: Dict[str, str] = {
        ticker: row["name"] for ticker, row in client.get_stock_descriptions(["AAPL"]).items()
    }

    bars: List[ChartDataPoint] = client.get_stock_chart("AAPL", "1Y")
    close: float = bars[-1]["close"]
    volume: int = bars[-1]["volume"]
    session: Optional[str] = bars[-1]["session"]
    stamp_ms: int = bars[-1]["timestamp"]

    print(name, market_cap, image, primary, described, close, volume, session, stamp_ms)


def read_fundamentals(client: SentiSenseClient) -> None:
    period: FundamentalsStatement = client.get_fundamentals("AAPL")
    revenue: Optional[float] = period["revenue"]
    free_cash_flow: Optional[float] = period["freeCashFlow"]
    history = client.get_fundamentals_history("AAPL", timeframe="annual", limit=5)
    years: List[Optional[str]] = [row["fiscalYear"] for row in history["periods"]]
    ttm = client.get_current_fundamentals("AAPL")
    pe_ttm: Optional[float] = ttm["peTTM"]
    available: bool = ttm["available"]
    revenue_rows = client.get_historical_revenue("AAPL")["dataPoints"]
    eps: Optional[float] = revenue_rows[0]["eps"]
    short_ratio: Optional[float] = client.get_short_volume("GME")["dataPoints"][0]["shortVolumeRatio"]
    days_to_cover: Optional[float] = client.get_short_interest("GME")["dataPoints"][0]["daysToCover"]
    free_float: Optional[int] = client.get_float("GME")["freeFloat"]

    print(revenue, free_cash_flow, years, pe_ttm, available, eps, short_ratio, days_to_cover,
          free_float)


def read_analyst_consensus(client: SentiSenseClient) -> None:
    consensus = client.get_analyst_consensus("AAPL").data
    target_mean: Optional[float] = consensus["targetMean"]
    analysts: int = consensus["numberOfAnalysts"]
    label: Optional[str] = consensus["consensusLabel"]
    as_of: Optional[int] = consensus["updatedAtEpoch"]

    history = client.get_analyst_consensus_history("AAPL").data
    window = (history["from"], history["to"])
    rows: List[AnalystConsensusHistoryPoint] = history["history"]
    strong_buy: Optional[int] = rows[0]["strongBuy"]

    moves = client.get_analyst_called_it("NVDA").data["moves"]
    move_pct: float = moves[0]["movePct"]
    named: Optional[str] = moves[0]["calls"][0]["analystName"]

    firms = client.get_analyst_coverage("TSLA").data["coverage"]
    latest = firms[0]["latestNote"]
    latest_target: Optional[float] = latest["priceTarget"] if latest is not None else None

    print(target_mean, analysts, label, as_of, window, strong_buy, move_pct, named, latest_target)


def read_market_mood(client: SentiSenseClient) -> None:
    mood = client.get_market_mood(days=90)
    score: Optional[float] = mood["market"]["currentScore"]
    phase: str = mood["market"]["phase"]
    signals: List[MarketMoodSignal] = mood["market"]["signals"]
    change: Optional[float] = signals[0]["change"]
    day: MarketMoodHistoryPoint = mood["market"]["history"][-1]
    options_flow: Optional[float] = day["optionsFlow"]
    sectors: Dict[str, MarketMoodSectorSummary] = mood["sectors"]

    print(score, phase, change, options_flow, sectors)


def read_stories_metrics_and_institutions(client: SentiSenseClient) -> None:
    story = client.get_story_detail("c1")
    links: Dict[str, str] = story["citationLinks"]
    timeline: List[StoryTimelineEntry] = story["timeline"]
    published_ms: int = timeline[0]["publishedAt"]
    hook: str = story["aspectPerspectives"][0]["bullishView"]["hook"]

    points: List[ServingMetric] = client.get_metrics("AAPL", metric_type="sentiment")
    value: float = points[-1]["value"]
    shares: Dict[str, float] = client.get_metrics_distribution("AAPL")["distribution"]

    detail = client.get_institution_detail("Berkshire-Hathaway", limit=10).data
    held: int = detail["positionsHeld"]
    legs: List[InstitutionOptionPosition] = detail["optionPositions"]
    put_call: str = legs[0]["putCall"]
    successor_slug: Optional[str] = detail["successor"]["urlSlug"]
    client.get_stock_holders("AAPL", limit=3, sort_by="sharesChange")
    page = client.list_institutions(category="HEDGE_FUND", sort="nameAsc", q="Capital")
    slug: str = page["institutions"][0]["urlSlug"]
    member_slug: str = client.get_politician_directory(q="pelosi")["members"][0]["urlSlug"]

    calendar = client.get_earnings_calendar(week="next", time="after_close")
    documents = client.get_documents_by_source("news", sort="top")

    print(links, published_ms, hook, value, shares, held, put_call, successor_slug, slug,
          member_slug, calendar, documents)
