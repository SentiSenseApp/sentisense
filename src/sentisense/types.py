"""Typed response models for the SentiSense API.

All models support both attribute access (``price.ticker``) and dict-style
access (``price["ticker"]``) for backward compatibility.

A model built from a response also keeps the response keys it does not declare,
so a field the API adds before this package declares it is still readable:
``obj.get("key")``, ``obj["key"]``, ``"key" in obj`` and ``obj.key`` all reach
it, and ``obj.extra_fields`` lists every such key. Declared fields always win.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import (
    TYPE_CHECKING,
    Any,
    Dict,
    FrozenSet,
    Generic,
    Iterable,
    Iterator,
    List,
    Literal,
    Mapping,
    Optional,
    Tuple,
    Type,
    TypedDict,
    TypeVar,
    Union,
)

T = TypeVar("T")


class AnalystEarningsSurprise(TypedDict, total=False):
    """Optional wire keys for a surprise row; the client keeps returning dictionaries.

    ``surprisePct`` is the signed true percent, rounded half-up to two decimals:
    ``(actualEps - estimateEps) * 100 / abs(estimateEps)``. It is null when either
    EPS is missing or the estimate is zero. ``surprisePercent`` remains the
    original fraction rounded to two decimals (``0.03`` means about 3%).

    ``actualRevenue`` is the revenue the company reported for the quarter, in whole
    units of its statement currency, and ``None`` when the quarter or its revenue line
    cannot be established.
    """

    periodLabel: Optional[str]
    reportDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    estimateEps: Optional[float]
    actualEps: Optional[float]
    surprisePercent: Optional[float]
    surprisePct: Optional[float]
    surpriseFlag: Optional[str]  # SIGN_FLIP or OUTSIZED when surprisePct is withheld.
    epsBasis: Optional[str]  # Basis of actualEps: gaap, adjusted or unknown.
    actualRevenue: Optional[float]  # Whole units of the statement currency.


class AnalystEstimate(TypedDict, total=False):
    """Optional wire keys for one forward estimate row; the client keeps returning dictionaries.

    ``periodType`` is ``"CURRENT_QUARTER"``, ``"NEXT_QUARTER"``, ``"CURRENT_YEAR"`` or
    ``"NEXT_YEAR"``; key on it rather than on ``periodLabel``, which is a date for a
    quarter whose report date is known and a relative code (``"0q"``, ``"+1q"``,
    ``"0y"``, ``"+1y"``) otherwise. ``estimateLow``, ``estimateMean`` and
    ``estimateHigh`` are EPS in US dollars per share, and ``numberOfAnalysts`` counts
    the analysts behind them. ``revenueLow``, ``revenueMean`` and ``revenueHigh`` are
    revenue estimates in US dollars (absolute, not millions), and
    ``numberOfAnalystsRevenue`` counts their analysts separately. A row can carry EPS
    without revenue or revenue without EPS; the missing side is ``None``. Revenue is
    ``None`` for a company that does not report in US dollars.

    ``fiscalPeriodEnd`` is the last day of the fiscal period the row estimates, an ISO
    date (``"YYYY-MM-DD"``) in the company's own fiscal calendar, or ``None`` when not
    known.

    ``fiscalQuarter`` is the fiscal quarter the row estimates, in the company's own
    fiscal calendar (``"Q3 2026"``), the same label as the earnings calendar's
    ``fiscalQuarter``. ``calendarPeriod`` is the month and year in which that quarter
    ends (``"Jan 2027"``); a quarter that closes in the first days of a month (a
    52/53-week year) names that month. Both are quarter-row fields: ``None`` on the
    year rows and when not established, and absent on older responses, so read them
    with ``row.get(...)``.

    ``epsBasis`` (``"gaap"``, ``"adjusted"`` or ``"unknown"``) is on the quarter rows
    only. It is the basis of the company's latest reported quarter, which the estimate is
    assumed to share.
    """

    periodLabel: Optional[str]
    periodType: Optional[str]
    fiscalPeriodEnd: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    fiscalQuarter: Optional[str]
    calendarPeriod: Optional[str]
    estimateLow: Optional[float]
    estimateMean: Optional[float]
    estimateHigh: Optional[float]
    numberOfAnalysts: Optional[int]
    revenueLow: Optional[float]
    revenueMean: Optional[float]
    revenueHigh: Optional[float]
    numberOfAnalystsRevenue: Optional[int]
    epsBasis: Optional[str]  # Quarter rows only.


class AnalystEstimates(TypedDict, total=False):
    """Optional wire keys for the dictionary in an estimates result's ``data``.

    ``ticker`` names the listing the per-share figures are quoted for. Estimates
    are stored under a company's primary share class, so ``BRK-A`` answers
    ``"BRK.B"`` and ``GOOG`` answers ``"GOOGL"``. It is absent on older responses.
    """

    ticker: str
    estimates: List[AnalystEstimate]
    surprises: List[AnalystEarningsSurprise]


class AnalystAction(TypedDict, total=False):
    """Wire keys for one analyst rating action; the client keeps returning dictionaries.

    Rows come from :meth:`SentiSenseClient.get_analyst_actions` and
    :meth:`SentiSenseClient.get_analyst_market_activity`.

    ``priceTarget`` is the price target the firm stated with this action, and
    ``priorPriceTarget`` the target it moved from, both raw as the firm stated them
    on the day. Read the pair as "400 to 200" when both are set. Each is ``None``
    when the firm stated none or we do not hold it, never zero; ``priorPriceTarget``
    is also ``None`` when the firm kept its target unchanged, and always ``None``
    when ``priceTarget`` is. Both are PRO (and sample companies): every free
    preview row carries ``None`` for both. Firms do not restate old targets after a
    stock split, so per-ticker rows dated before a split carry ``None`` for both.
    Both keys are absent on older responses, so read them with ``row.get(...)``.
    """

    ticker: str
    actionDate: str  # ISO calendar day, YYYY-MM-DD.
    firm: str
    actionType: str  # UPGRADE, DOWNGRADE, INITIATE, REITERATE or OTHER.
    fromGrade: Optional[str]
    toGrade: Optional[str]
    priceTarget: Optional[float]
    priorPriceTarget: Optional[float]


class InstitutionHolding(TypedDict, total=False):
    """Optional wire keys for one row of an institution detail's ``holdings``.

    The three ``prior`` and estimated-flow fields are present only when the
    detail's ``comparisonStatus`` is ``AVAILABLE``. ``estimatedFlowUsd`` is an
    estimate from two quarter-end snapshots, not a reported trade: positive is
    dollars bought, negative is dollars sold.
    """

    ticker: Optional[str]
    companyName: Optional[str]
    shares: int
    valueUsd: int
    changeType: Optional[str]  # NEW, INCREASED, DECREASED, SOLD_OUT or UNCHANGED.
    sharesChange: int
    sharesChangePct: float
    portfolioWeight: float  # Percent of the filer's portfolio.
    priorValueUsd: int  # 0 for a NEW position.
    priorPortfolioWeight: float  # Percent in the comparison filing.
    estimatedFlowUsd: int


class InstitutionMatchTotals(TypedDict, total=False):
    """Optional wire keys for ``data["matchTotals"]`` on a filtered institution detail.

    Each figure is summed over every holding that matches the filters, not just the
    page returned. ``priorValueUsd`` and ``estimatedFlowUsd`` are present only when
    the detail's ``comparisonStatus`` is ``AVAILABLE``.
    """

    count: int
    valueUsd: int
    priorValueUsd: int
    estimatedFlowUsd: int


class InstitutionFilerRef(TypedDict, total=False):
    """Another 13F filer named on an institution detail, in ``successor`` and ``predecessors``."""

    filerCik: Optional[str]
    displayName: Optional[str]
    urlSlug: Optional[str]


class InstitutionOptionPosition(TypedDict, total=False):
    """One long put or call leg in an institution detail's ``optionPositions``.

    One row per ticker and side, so a filer holding both a put and a call on the same
    underlying has two rows. ``valueUsd`` is the notional exposure as disclosed, not
    premium paid; it is left out of ``totalValueUsd`` and of every ``portfolioWeight``.
    """

    ticker: str  # The underlying.
    companyName: str  # Issuer name as disclosed on the filing.
    putCall: str  # PUT or CALL.
    valueUsd: int  # Notional exposure in USD.
    shares: int  # Underlying shares the contracts represent.
    changeType: str  # NEW, INCREASED, DECREASED or UNCHANGED vs the prior quarter's same leg.


class InstitutionDetail(TypedDict, total=False):
    """Optional wire keys for the dictionary in an institution detail's ``data``.

    ``positionsHeld`` is ``max(0, holdingsCount - soldOutPositions)`` for the
    full portfolio, even when ``holdings`` is paged or truncated. ``priorTotalValueUsd``
    and ``priorPositionsHeld`` describe the comparison filing and are present only
    when ``comparisonStatus`` is ``AVAILABLE``; ``matchTotals`` is present only on a
    filtered page. ``successor`` is present only when another filer now reports this
    filer's 13F book, and ``predecessors`` only when this filer took over others' books.
    ``optionPositions`` is PRO only and absent when the filer disclosed no option legs.
    :meth:`SentiSenseClient.get_institution_detail` returns this dictionary as its
    result's ``data``.
    """

    filerCik: Optional[str]
    displayName: Optional[str]
    urlSlug: Optional[str]
    filerCategory: Optional[str]
    totalValueUsd: int
    holdingsCount: int
    latestReportDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    quartersTracked: int
    newPositions: int
    increasedPositions: int
    decreasedPositions: int
    soldOutPositions: int
    comparisonStatus: Optional[str]
    comparisonReportDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    successor: InstitutionFilerRef
    predecessors: List[InstitutionFilerRef]
    multiCikRollup: Optional[bool]
    childCikCount: Optional[int]
    childCiks: Optional[List[str]]
    holdings: Optional[List[InstitutionHolding]]
    optionPositions: List[InstitutionOptionPosition]
    returnedCount: int
    offset: int
    positionsHeld: int
    priorTotalValueUsd: int
    priorPositionsHeld: int
    matchTotals: InstitutionMatchTotals


# ── Typed dictionary returns ────────────────────────────────
#
# Plain dictionaries at runtime: the client returns the parsed JSON unchanged, and these
# TypedDicts name its wire keys for a type checker. Keys the API sends but a type does not
# declare are still in the dictionary; read them with ``.get()``.


class StockProfileShareClass(TypedDict, total=False):
    """One separately listed share class, in a profile's ``shareClasses``."""

    ticker: str  # The class's ticker, e.g. "BRK.A".
    primary: bool  # True for the primary class, which is always listed first.


class StockProfile(TypedDict, total=False):
    """A company profile, from :meth:`SentiSenseClient.get_stock_profile`.

    A field with no value is omitted rather than sent as ``None``, so read optional
    fields with ``.get()``. ``listingStatus`` (``"DELISTED"`` or
    ``"PENDING_DELISTING"``), ``delistedDate`` and ``delistingReason`` are present only
    for a symbol that has stopped trading or is scheduled to. ``shareClasses`` is
    present only for a company with several listed classes, primary first. The
    ``etf*`` fields and ``imageUrl`` are present only for a tracked ETF, where ``kind``
    is ``"ETF"`` and ``ceo`` and ``sector`` are absent.
    """

    ticker: str
    name: str
    kind: str  # STOCK or ETF.
    description: str
    ceo: str
    sector: str  # GICS sector name.
    industry: str  # SIC description, upper case as filed.
    country: str  # Country of the market the symbol trades in, not the headquarters.
    homepageUrl: str
    employees: int
    ipoDate: str  # ISO calendar day, YYYY-MM-DD: first listing date the provider records.
    marketCap: float  # US dollars, stamped against a recent close.
    currency: str  # Trading currency, lower-case ISO 4217 code ("usd").
    primaryExchange: str  # ISO 10383 market identifier code, e.g. "XNAS".
    logoUrl: str
    iconUrl: str
    lastUpdated: int  # Epoch seconds: when SentiSense last fetched the profile.
    listingStatus: str  # DELISTED or PENDING_DELISTING.
    delistedDate: str  # ISO calendar day, YYYY-MM-DD.
    delistingReason: str  # acquired, take_private, bankruptcy, exchange_rule or merged.
    shareClasses: List[StockProfileShareClass]
    etfIssuer: str
    etfTrackedIndex: str
    etfAssetClass: str  # Equity, Bond or Commodity.
    etfAum: int  # Whole US dollars.
    etfExchange: str
    etfHoldingsAsOfDate: str  # ISO calendar day, YYYY-MM-DD.
    imageUrl: Optional[str]


class SentimentSourceTone(TypedDict, total=False):
    """Per-source tone in a stock sentiment's ``bySource``, loudest source first.

    ``mentionShare`` is a whole-number percent of the stock's mentions, rounded per
    source, so the list sums to about 100 rather than exactly 100. ``value`` is the
    exact polarity in [-1, 1].
    """

    source: str  # News, Reddit, X, YouTube or Substack.
    direction: str  # Bullish, Neutral or Bearish.
    mentionShare: float  # Whole-number percent, not a fraction; sent as a number like 70.0.
    value: float  # Polarity in [-1, 1].


class SentimentDriver(TypedDict, total=False):
    """A news story moving a stock's sentiment, in ``drivers``."""

    title: str
    tone: float  # Tone of this driver in [-1, 1].


class SentimentRelatedTicker(TypedDict, total=False):
    """A curated peer ticker, in a stock sentiment's ``relatedTickers``."""

    ticker: str
    name: str


class SentimentFaqItem(TypedDict, total=False):
    """A question and answer pair, in a stock sentiment's ``faq``."""

    question: str
    answer: str


class StockSentiment(TypedDict, total=False):
    """The headline sentiment picture, the ``data`` of :meth:`SentiSenseClient.get_stock_sentiment`.

    ``sentisenseScore`` and ``latestDirection`` are today's reading and are ``None``
    until the day's first reading lands, never a Score of zero; the 30-day fields
    (``sentisenseScoreAvg30d``, ``scoreLabel``, ``direction``) are always present.
    ``socialDominance`` is a fraction (``0.021`` means 2.1%), unlike ``mentionShare``.
    The two thin-sample flags are absent when sample metadata is unavailable.
    """

    ticker: str
    companyName: str
    asOf: str  # ISO calendar day, YYYY-MM-DD.
    sentisenseScore: Optional[float]
    sentisenseScoreAvg30d: float
    sentisenseScoreThinSample: bool  # Fewer than 10 directional mentions today.
    sentisenseScoreAvg30dThinSample: bool  # Fewer than 20 directional mentions in 30 days.
    sentisenseScoreDelta30d: float
    scoreLabel: str  # Seven-band label of the 30-day average.
    direction: str  # Bullish, Neutral or Bearish, from the 30-day average.
    latestDirection: Optional[str]
    trend: str  # UP, DOWN or FLAT.
    scoreSparkline: List[float]  # Daily Score series.
    mentions: Optional[int]  # Latest New York daily bucket with data.
    mentionsAvg30d: float
    socialDominance: Optional[float]  # Fraction, not a percent; None when there is no reading.
    bySource: List[SentimentSourceTone]
    relatedTickers: List[SentimentRelatedTicker]
    drivers: List[SentimentDriver]
    narrative: str
    faq: List[SentimentFaqItem]


class StockEntity(TypedDict, total=False):
    """A tracked entity related to a stock, from :meth:`SentiSenseClient.get_stock_entities`.

    Address the entity by ``urlSlug``, the handle the metric and document endpoints
    take, and label it with ``displayName``.
    """

    displayName: str
    type: str  # PERSON, PRODUCT, ORGANIZATION, ...
    relatedStock: Optional[str]  # The ticker you queried.
    urlSlug: Optional[str]
    title: Optional[str]  # A person's role, e.g. "CEO".
    category: Optional[str]  # A product's category.
    appId: Optional[str]  # App Store id when the product has a tracked companion app.


class AISummarySection(TypedDict, total=False):
    """One section of an AI research report, in ``sections``."""

    content: str  # Markdown.
    directives: List[Dict[str, Any]]


class AISummary(TypedDict, total=False):
    """The AI research report, from :meth:`SentiSenseClient.get_stock_ai_summary`.

    Only ``status == "READY"`` carries report content. Without content, ``sections``,
    ``sectionOrder``, ``moatRating`` and ``aiDisruptionRisk`` are omitted, and
    ``companyName`` and ``version`` can be too. ``reportType`` is ``"SUMMARY"`` for
    ``depth="basic"`` and ``"FULL"`` for ``depth="deep"``; ``moatRating`` and
    ``aiDisruptionRisk`` are present on the deep report only.
    """

    ticker: str
    companyName: str
    status: str  # READY, DRAFT, NOT_AVAILABLE or ERROR.
    statusReason: Optional[str]  # Present on every status other than READY.
    reportType: str  # SUMMARY or FULL.
    version: int  # Report date encoded as yymmdd, e.g. 260520.
    lastUpdated: int  # Epoch milliseconds.
    sections: Dict[str, AISummarySection]
    sectionOrder: List[str]
    moatRating: Optional[int]  # 0 to 10; None when not assessed.
    aiDisruptionRisk: Optional[str]  # Low, Medium, High or Critical; None when not assessed.


class ChartDataPoint(TypedDict, total=False):
    """One OHLCV bar from :meth:`SentiSenseClient.get_stock_chart`, oldest first.

    Every bar is restated to the stock's current share count (``adjusted`` is always
    ``True``), which matters most for ``volume`` on a stock that has split.
    """

    timestamp: int  # Epoch milliseconds.
    date: str  # Display string; the format varies by timeframe.
    open: float
    high: float
    low: float
    close: float
    volume: int
    session: Optional[str]  # pre, regular or post on intraday bars; None on daily and longer bars.
    adjusted: bool


class TtmFundamentals(TypedDict, total=False):
    """The trailing-twelve-month snapshot from :meth:`SentiSenseClient.get_current_fundamentals`.

    A different shape from the per-period statement :meth:`SentiSenseClient.get_fundamentals`
    returns. ``available`` is ``False`` when there is not enough filed history, and
    ``reason`` then says why. ``reportedCurrency`` names the currency of ``epsTTM`` and
    ``revenueTTM`` (``currentPrice`` stays in US dollars) and is absent when unknown.
    """

    ticker: str
    currentPrice: Optional[float]
    peTTM: Optional[float]
    psTTM: Optional[float]
    epsTTM: Optional[float]
    revenueTTM: Optional[float]
    quartersIncluded: Optional[int]
    reportedCurrency: str
    fetchedAt: int  # Epoch seconds.
    available: bool
    reason: Optional[str]


class HistoricalRevenuePoint(TypedDict, total=False):
    """One fiscal period in a historical revenue result's ``dataPoints``.

    Amounts are in ``reportedCurrency``, which is absent when unknown (never implicitly
    USD). ``grossProfit`` is ``None`` for a period whose cost of revenue fails the
    consistency check.
    """

    fiscalPeriod: Optional[str]
    fiscalYear: Optional[str]
    endDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    filingDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    revenue: Optional[float]
    grossProfit: Optional[float]
    operatingIncome: Optional[float]
    netIncome: Optional[float]
    eps: Optional[float]
    reportedCurrency: str


class HistoricalRevenue(TypedDict, total=False):
    """The income-statement series from :meth:`SentiSenseClient.get_historical_revenue`.

    Recent periods only (roughly the last three to four years); use
    :meth:`SentiSenseClient.get_fundamentals_history` for longer history. ``count`` is
    the length of ``dataPoints``; when there is no data, ``dataPoints`` is empty and
    ``reason`` says so.
    """

    ticker: str
    timeframe: str  # quarterly or annual.
    count: int
    reason: Optional[str]
    dataPoints: List[HistoricalRevenuePoint]


class ShortInterestDataPoint(TypedDict, total=False):
    """One settlement date in a short interest result's ``dataPoints``, newest first."""

    shortInterest: Optional[int]  # Shares sold short and not yet covered.
    daysToCover: Optional[float]  # shortInterest divided by avgDailyVolume, in days.
    avgDailyVolume: Optional[int]  # Shares.
    settlementDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.


class ShortInterest(TypedDict, total=False):
    """Short interest history from :meth:`SentiSenseClient.get_short_interest`.

    An unknown ticker returns an empty ``dataPoints`` and ``count`` 0, not an error.
    """

    ticker: str
    count: int  # Number of entries in dataPoints.
    dataPoints: List[ShortInterestDataPoint]


class FloatInfo(TypedDict, total=False):
    """Free float from :meth:`SentiSenseClient.get_float`.

    An unknown ticker returns every field other than ``ticker`` as ``None``.
    ``freeFloat`` 0 means the symbol has no free float, as for funds such as SPY.
    """

    ticker: str
    freeFloat: Optional[int]  # Shares.
    freeFloatPercent: Optional[float]  # Percentage points: 92.1 means 92.1%.
    effectiveDate: Optional[str]  # "YYYY-MM-DD" or "YYYY-MM-DD HH:mm:ss", by data source.


class ShortVolumeDataPoint(TypedDict, total=False):
    """One trading day in a short volume result's ``dataPoints``, newest first."""

    shortVolume: Optional[int]  # Shares sold short that day on the reporting venues.
    totalVolume: Optional[int]  # Shares traded on the same venues, not consolidated volume.
    shortVolumeRatio: Optional[float]  # Percentage points: 41.04 means 41.04%.
    date: Optional[str]  # ISO calendar day, YYYY-MM-DD.


class ShortVolume(TypedDict, total=False):
    """Daily short volume from :meth:`SentiSenseClient.get_short_volume`.

    An unknown ticker returns an empty ``dataPoints`` and ``count`` 0, not an error.
    """

    ticker: str
    count: int  # Number of entries in dataPoints.
    dataPoints: List[ShortVolumeDataPoint]


class ActivistPosition(TypedDict, total=False):
    """One NEW or INCREASED stake by an activist filer.

    Rows of :meth:`SentiSenseClient.get_activist_positions`.
    """

    filerCik: str
    filerName: str
    ticker: str
    companyName: str
    shares: int
    valueUsd: int
    changeType: str  # NEW or INCREASED.
    sharesChange: int
    sharesChangePct: float  # 0 for a new position.
    filedDate: str  # Date the 13F was filed.
    reportDate: str  # Reporting quarter date.


class InstitutionSummary(TypedDict, total=False):
    """One institution in :meth:`SentiSenseClient.list_institutions`, rolled up by parent filer."""

    cik: str
    urlSlug: str  # Pass to get_institution_detail.
    displayName: str
    filerCategory: Optional[str]  # None when unclassified.
    totalValueUsd: int  # AUM in USD for the quarter, across the filer group.
    holdingsCount: int  # Distinct equity tickers held this quarter.
    multiCikRollup: bool
    childCikCount: int  # 0 when not a rollup.


class InstitutionList(TypedDict, total=False):
    """The page :meth:`SentiSenseClient.list_institutions` returns."""

    quarter: str  # Quarter of the AUM snapshot, e.g. "2026Q1".
    totalCount: int  # Institutions matching the filters, before paging.
    offset: int
    limit: int
    institutions: List[InstitutionSummary]


class PoliticianDirectoryEntry(TypedDict, total=False):
    """One member in :meth:`SentiSenseClient.get_politician_directory`: identity, no trade data."""

    urlSlug: str
    displayName: str
    chamber: str  # SENATE or HOUSE.
    party: str
    state: str  # Two-letter state code.
    bioguideId: str
    imageUrl: Optional[str]
    former: bool  # True for a member who has left Congress.
    servedUntil: Optional[str]  # Year the member left, e.g. "2021"; None for a sitting member.


class PoliticianDirectory(TypedDict, total=False):
    """The page :meth:`SentiSenseClient.get_politician_directory` returns."""

    totalCount: int  # Members matching the filter, before paging.
    members: List[PoliticianDirectoryEntry]


class AnalystConsensus(TypedDict, total=False):
    """The consensus, the ``data`` of :meth:`SentiSenseClient.get_analyst_consensus`.

    The five rating counts are PRO only. A free preview sends 0 or ``None`` for them and
    lists them in the result's ``withheld_fields``, so check there before you read a
    zero. ``targetMedian`` and ``recommendationMean`` are ``None`` there. ``numberOfAnalysts`` counts the analysts
    who published a price target, a separate group from the five rating counts.
    ``recommendationMean`` runs 1.0 to 5.0, lower is more bullish. ``consensusLabel`` is
    ``None`` whenever ``recommendationMean`` is.
    """

    ticker: str
    companyName: Optional[str]
    currentPrice: Optional[float]  # Reference price captured with the snapshot, not the live quote.
    targetLow: Optional[float]
    targetMean: Optional[float]
    targetHigh: Optional[float]
    targetMedian: Optional[float]
    numberOfAnalysts: int
    upsidePercent: Optional[float]  # Percent, from currentPrice to targetMean.
    consensusLabel: Optional[str]  # STRONG_BUY, BUY, HOLD, SELL or STRONG_SELL.
    recommendationMean: Optional[float]
    strongBuy: Optional[int]
    buy: Optional[int]
    hold: Optional[int]
    sell: Optional[int]
    strongSell: Optional[int]
    updatedAtEpoch: Optional[int]  # Epoch seconds.


class AnalystConsensusHistoryPoint(TypedDict, total=False):
    """One daily observation of the consensus, in a consensus history's ``history``.

    ``targetMedian``, ``recommendationMean`` and the five rating counts are ``None`` in
    the free preview. ``countsObserved`` is ``False`` when the panel did not come back
    that day and the counts are carried forward.
    """

    snapshotDate: str  # ISO calendar day, YYYY-MM-DD, America/New_York.
    observedAtEpoch: int  # Epoch seconds.
    countsObserved: bool
    currentPrice: Optional[float]
    targetLow: Optional[float]
    targetMean: Optional[float]
    targetMedian: Optional[float]
    targetHigh: Optional[float]
    numberOfAnalysts: int
    upsidePercent: Optional[float]
    recommendationMean: Optional[float]
    strongBuy: Optional[int]
    buy: Optional[int]
    hold: Optional[int]
    sell: Optional[int]
    strongSell: Optional[int]
    consensusLabel: Optional[str]


#: The consensus history, the ``data`` of :meth:`SentiSenseClient.get_analyst_consensus_history`.
#: ``from`` and ``to`` (ISO ``YYYY-MM-DD``) are the inclusive window served, and are Python
#: keywords, so read them as ``data["from"]`` and ``data["to"]``. ``count`` is the number of
#: rows in ``history``, which is ordered by ``snapshotDate`` ascending.
AnalystConsensusHistory = TypedDict(
    "AnalystConsensusHistory",
    {
        "ticker": str,
        "from": str,
        "to": str,
        "count": int,
        "history": List[AnalystConsensusHistoryPoint],
    },
    total=False,
)


class AnalystCalledItCall(TypedDict, total=False):
    """One same-direction price target revision recorded for a move, in ``calls``."""

    firm: str
    analystName: Optional[str]  # None when the publisher named nobody.
    attribution: str  # firm or analyst.
    priceTarget: Optional[float]
    priorPriceTarget: Optional[float]
    publishedOn: str  # ISO calendar day, YYYY-MM-DD.
    daysBeforeMove: int  # Calendar days from publication to the start of the move.


class AnalystCalledItMove(TypedDict, total=False):
    """A move of 20% or more over five sessions and the calls recorded before it."""

    insightId: str
    generatedAt: int  # Epoch seconds.
    moveStartDate: str  # ISO calendar day, YYYY-MM-DD.
    moveEndDate: str  # ISO calendar day, YYYY-MM-DD.
    movePct: float  # Signed percent.
    moveWindowSessions: int
    lookbackDays: int
    coveringFirms: int
    revisedWithMove: int
    revisedAgainstMove: int
    leftUnchanged: int
    calls: List[AnalystCalledItCall]  # PRO: every call; free: up to five on the newest move.


class AnalystCalledIt(TypedDict, total=False):
    """The ``data`` of :meth:`SentiSenseClient.get_analyst_called_it`: moves newest first."""

    ticker: str
    count: int  # Moves returned.
    moves: List[AnalystCalledItMove]


class AnalystRef(TypedDict, total=False):
    """A named analyst on a note."""

    slug: Optional[str]  # None when we hold no profile for the analyst.
    name: str


class AnalystNote(TypedDict, total=False):
    """One price target note."""

    publishedDate: str  # ISO calendar day, YYYY-MM-DD.
    analyst: Optional[AnalystRef]  # None when the report named nobody.
    priceTarget: Optional[float]
    adjPriceTarget: Optional[float]  # Split-adjusted.
    priceWhenPosted: Optional[float]
    newsTitle: Optional[str]
    newsUrl: Optional[str]
    newsPublisher: Optional[str]


class AnalystFirmRating(TypedDict, total=False):
    """A firm's most recent rating action, published at firm level."""

    rating: Optional[str]
    priorRating: Optional[str]
    actionType: Optional[str]  # UPGRADE, DOWNGRADE, INITIATE, REITERATE or OTHER.
    date: Optional[str]  # ISO calendar day, YYYY-MM-DD.


class AnalystCoverageAnalyst(TypedDict, total=False):
    """A named analyst on a firm's desk, in a coverage row's ``analysts``."""

    slug: Optional[str]  # None for a named analyst we hold no profile for.
    name: str
    noteCount: int
    firstNote: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    lastNote: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    latestPriceTarget: Optional[float]


class AnalystCoverageFirm(TypedDict, total=False):
    """One firm covering the ticker, in a coverage result's ``coverage``.

    A firm that covers through rating actions alone has ``noteCount`` 0, empty
    ``analysts``, ``None`` for ``firstNote``, ``lastNote`` and ``latestNote``, and its
    ``firmRating`` set.
    """

    firm: str
    analysts: List[AnalystCoverageAnalyst]  # Possibly empty: not every note names one.
    noteCount: int
    attributedNoteCount: int
    unattributedNoteCount: int
    firstNote: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    lastNote: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    latestNote: Optional[AnalystNote]
    firmRating: Optional[AnalystFirmRating]


class AnalystRatingBuckets(TypedDict, total=False):
    """Covering firms counted by the tier of their current rating, before the free truncation."""

    buy: int
    hold: int
    sell: int
    unrated: int  # No current rating on record, or a grade not recognised.
    total: int  # Every covering firm.


class AnalystCoverage(TypedDict, total=False):
    """The ``data`` of :meth:`SentiSenseClient.get_analyst_coverage`.

    ``firmCount`` counts firms with at least one price target note or one rating action
    in the window; ``ratingOnlyFirmCount`` of them have rating actions alone.
    ``ratingBuckets`` is a different population from the consensus endpoint's rating
    counts, so do not reconcile the two.
    """

    ticker: str
    windowDays: int  # Window applied after clamping.
    asOf: str  # ISO calendar day, YYYY-MM-DD.
    firmCount: int
    ratingOnlyFirmCount: int
    ratingBuckets: AnalystRatingBuckets
    namedAnalystCount: int
    noteCount: int
    attributedNoteCount: int
    unattributedNoteCount: int
    attributionNote: str
    coverage: List[AnalystCoverageFirm]  # PRO: every firm; free: 5.


class AnalystFirmTenure(TypedDict, total=False):
    """One firm an analyst has published under, most recent first."""

    firm: str
    firstSeen: str  # ISO calendar day, YYYY-MM-DD.
    lastSeen: str  # ISO calendar day, YYYY-MM-DD.
    mostRecent: bool


class AnalystCoverageBookEntry(TypedDict, total=False):
    """One ticker in an analyst's coverage book."""

    ticker: str
    noteCount: int
    firstNote: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    lastNote: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    latestPriceTarget: Optional[float]
    latestFirm: Optional[str]


class AnalystProfile(TypedDict, total=False):
    """The ``data`` of :meth:`SentiSenseClient.get_analyst_profile`: call history, no score."""

    slug: str
    name: str
    role: str  # sell_side_equity.
    mostRecentFirm: Optional[str]
    firms: List[AnalystFirmTenure]
    firstSeen: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    lastSeen: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    noteCount: int
    tickerCount: int
    coverage: List[AnalystCoverageBookEntry]  # PRO: the full book; free: 5 tickers.


class AnalystCall(TypedDict, total=False):
    """One row of an analyst's call history, from :meth:`SentiSenseClient.get_analyst_calls`."""

    publishedDate: str  # ISO calendar day, YYYY-MM-DD.
    ticker: str
    firm: str  # The firm the analyst published under at the time.
    priceTarget: Optional[float]
    adjPriceTarget: Optional[float]  # Split-adjusted.
    priceWhenPosted: Optional[float]
    newsTitle: Optional[str]
    newsUrl: Optional[str]
    newsPublisher: Optional[str]


class OntologyEntity(TypedDict, total=False):
    """A popular ontology entity, from :meth:`SentiSenseClient.get_popular_entities`.

    Address it by ``urlSlug`` and label it with ``displayName``.
    """

    displayName: str
    type: str  # PERSON, ORGANIZATION, ...
    urlSlug: Optional[str]
    relatedStock: Optional[str]  # Ticker of the most closely associated stock.


class MarketMoodSignal(TypedDict, total=False):
    """One sub-signal of the Market Mood, in ``market["signals"]``. Match on ``key``."""

    # social_sentiment, market_direction, fear_gauge, social_momentum, spy_trend or options_flow.
    key: str
    label: str
    value: float  # 0 to 100.
    change: Optional[float]  # vs about 7 days ago; None when history is insufficient.


class MarketMoodHistoryPoint(TypedDict, total=False):
    """One day of Market Mood history, in ``market["history"]``.

    A sub-signal is ``None`` on a day it had no reading, so guard each one.
    """

    date: str  # ISO calendar day, YYYY-MM-DD, New York.
    timestamp: int  # Epoch milliseconds.
    score: float
    socialSentiment: Optional[float]
    marketDirection: Optional[float]
    fearGauge: Optional[float]  # Risk appetite, read from the VIX, inverted.
    socialMomentum: Optional[float]
    spyTrend: Optional[float]
    optionsFlow: Optional[float]


class MarketMoodMarket(TypedDict, total=False):
    """The market-wide composite, in a Market Mood result's ``market``."""

    currentScore: Optional[float]  # 0 to 100; None when there is no data.
    phase: str  # One of seven bands, "Extreme Fear" to "Extreme Greed"; "---" when no score.
    weeklyChange: Optional[float]  # vs about 7 days ago; None when history is insufficient.
    signals: List[MarketMoodSignal]  # Up to 6, only those in the latest reading.
    history: List[MarketMoodHistoryPoint]


class MarketMoodSectorSummary(TypedDict, total=False):
    """One sector's Market Mood summary, in ``sectors``."""

    currentScore: float
    phase: str
    weeklyChange: Optional[float]  # vs about 7 days ago; None when history is insufficient.


class MarketMood(TypedDict, total=False):
    """The Market Mood composite from :meth:`SentiSenseClient.get_market_mood`.

    ``sectors`` maps a sector name to its summary.
    """

    market: MarketMoodMarket
    sectors: Dict[str, MarketMoodSectorSummary]


class StoryPerspectiveView(TypedDict, total=False):
    """One side of an aspect's perspective. An empty side has empty text and confidence 0."""

    hook: str
    risksOrCatalysts: List[str]
    conclusion: str
    confidence: float


class StoryAspectPerspective(TypedDict, total=False):
    """One aspect of a story with its bull and bear views, in ``aspectPerspectives``."""

    aspectName: str
    aspectType: str
    bullishView: StoryPerspectiveView
    bearishView: StoryPerspectiveView


class StoryEventTypeShare(TypedDict, total=False):
    """One event class a story's headlines report, in ``eventTypes``, largest share first."""

    type: str  # EARNINGS, GUIDANCE, MA, DEAL, ...
    share: float  # Fraction of the story's classified headlines in this class.


class StoryRelatedEntity(TypedDict, total=False):
    """An entity related to a story, in ``relatedEntities``."""

    entityId: str
    name: str
    ticker: Optional[str]
    type: str
    isPrimary: bool
    frequency: Optional[int]


class StoryTimelineEntry(TypedDict, total=False):
    """One dated update on a story, in ``timeline``, newest first."""

    publishedAt: int  # Epoch milliseconds, unlike most timestamps in this package.
    updateType: str  # INITIAL, UPDATE or CORRECTION.
    content: str  # Markdown; [docN] references resolve through citationLinks.


class StoryDetail(TypedDict, total=False):
    """The full detail of one story, from :meth:`SentiSenseClient.get_story_detail`.

    A flat object, not a preview envelope. The text fields are AI-written markdown;
    ``narrativeBody`` cites sources as ``[docN]``, which ``citationLinks`` maps to article
    URLs. ``bullishView`` and ``bearishView`` are ``""`` when the sources hold no case on
    that side, never ``None``. ``primaryEventType`` is absent when no classified headline
    reports an event, and ``eventTypes`` is absent when no headline was classified.
    """

    id: str
    createdAt: int  # Epoch milliseconds.
    lastUpdatedAt: Optional[int]  # Epoch milliseconds.
    title: str
    summarizedContent: str
    narrativeBody: str
    bullishView: str
    bearishView: str
    aspectPerspectives: List[StoryAspectPerspective]
    citationLinks: Dict[str, str]
    averageSentiment: float  # -1.0 to 1.0.
    momentumScore: Optional[float]
    aiConfidence: Optional[float]
    clusterSize: int  # Number of source articles.
    sourcesList: List[str]
    primaryCategory: Optional[str]
    primaryEventType: str
    eventTypes: List[StoryEventTypeShare]
    publishersList: List[str]
    primaryPublisher: Optional[str]
    topPublishers: List[str]
    tickers: List[str]
    displayTickers: List[str]  # For display only; read symbols from tickers.
    primaryEntityNames: List[str]
    relatedEntities: List[StoryRelatedEntity]
    archived: bool
    totalDocuments: int
    storySource: str  # ORIGINAL or AI.
    isLive: bool
    timeline: List[StoryTimelineEntry]


class ServingMetricScalar(TypedDict, total=False):
    """The nested reading of a value metric, at ``metricValue["value"]``."""

    value: float
    valueType: str


class ServingMetricValue(TypedDict, total=False):
    """The full reading of a metric point, in ``metricValue``.

    For a count metric (``mentions``) ``value`` is the number itself; for a value metric
    (``sentiment``) it is a :class:`ServingMetricScalar`. Prefer the point's flat
    ``value`` to walking this.
    """

    value: Union[float, ServingMetricScalar]
    type: str
    valueType: str
    properties: Dict[str, Any]  # Per-metric extras where one exists, e.g. bull, bear, directional.


class ServingMetric(TypedDict, total=False):
    """One point from :meth:`SentiSenseClient.get_metrics`, ascending by ``timestamp``.

    ``value`` is the flattened scalar reading: the polarity for ``sentiment``, the count
    for ``mentions``. It is absent when the point has no reading, which is not 0.
    """

    timestamp: int  # Epoch milliseconds.
    metricType: str  # Canonical upper-case name, e.g. SENTIMENT.
    value: float
    metricValue: ServingMetricValue


class MetricDistribution(TypedDict, total=False):
    """A metric broken down by dimension, from :meth:`SentiSenseClient.get_metrics_distribution`.

    ``valueType`` says what each number in ``distribution`` is: ``"SHARE_PERCENT"`` for a
    count metric (a percentage share, summing to about 100) and ``"MEAN"`` for a value
    metric (the mean reading on the metric's own scale). ``distribution`` is empty when
    there is no eligible data.
    """

    metricType: str
    timestamp: int  # Epoch milliseconds: when the distribution was computed.
    dimension: str
    dimensionDisplayName: Optional[str]
    distribution: Dict[str, float]
    granularity: Optional[str]
    valueType: str  # SHARE_PERCENT or MEAN.


#: What :meth:`SentiSenseClient.get_metrics_mean_by` groups a metric by: ``"source"``
#: (News, Reddit, X, YouTube and the other tracked sources), ``"publisher"``, or ``"type"``
#: (the entity's own reading, under the key ``"root"``). Case-sensitive.
MetricDimension = Literal["source", "publisher", "type"]

#: The two baselines :meth:`SentiSenseClient.get_metrics_baselines` can return.
MetricBaselineType = Literal["HISTORICAL_WEEKLY", "PEER_WEEKLY"]


class MetricBaselineDay(TypedDict, total=False):
    """One day inside a :class:`MetricBaselineWeek`.

    ``baselineValue`` is a mean over the metric rows stored for that day, breakdown rows
    included, so it is not in the unit of :meth:`SentiSenseClient.get_metrics` (see
    :class:`MetricBaselineWeek`).
    """

    dayOfWeek: str  # "MONDAY" through "SUNDAY".
    baselineValue: float  # Mean of the day's stored rows, in the row unit.
    dataPoints: int  # Stored rows behind baselineValue (rows, not days).
    # True when enough data stands behind the value to read it as a baseline:
    # at least 3 stored rows for a historical baseline, enough contributing peers for a peer one.
    hasReliableData: bool


class MetricBaselineWeek(TypedDict, total=False):
    """One week of a :class:`MetricBaseline`.

    Units: ``averageValue`` and each day's ``baselineValue`` are plain means over the metric
    rows stored for the entity in that week or on that day, breakdown rows (per source and so
    on) included. They are not in the unit of :meth:`SentiSenseClient.get_metrics`: for
    ``"mentions"`` they typically sit several to more than ten times below the daily counts.
    To judge whether a day is unusual, compare it with the metric's own trailing daily
    values, such as the 30-day median from ``get_metrics``.
    """

    weekOf: str  # ISO week label, e.g. "2026-W50".
    averageValue: float  # Mean of the week's stored rows, in the row unit.
    dataPoints: int  # Stored rows behind averageValue (rows, not days).
    weekStartTimestamp: int  # Epoch milliseconds.
    dailyData: List[MetricBaselineDay]  # Only the days that have rows; may be absent.


class MetricBaseline(TypedDict, total=False):
    """One baseline series: the entity against its own past, or against comparable entities."""

    metricType: str
    baselineType: str  # HISTORICAL_WEEKLY or PEER_WEEKLY.
    peerGroup: Optional[str]  # Peer group behind PEER_WEEKLY; None on HISTORICAL_WEEKLY.
    weeklyData: List[MetricBaselineWeek]  # Oldest first.
    lastUpdated: int  # Epoch milliseconds: when the baseline was last recomputed.


class MetricBaselines(TypedDict, total=False):
    """Weekly baselines for one entity's metric, from :meth:`SentiSenseClient.get_metrics_baselines`.

    ``baselines`` maps ``"HISTORICAL_WEEKLY"`` and ``"PEER_WEEKLY"`` to a
    :class:`MetricBaseline`; a type is absent when no baseline has been computed for it yet,
    and ``availableBaselines`` lists the keys present (empty when none). ``showByDefault`` is
    a display hint for charts.
    """

    metricType: str
    availableBaselines: List[str]
    defaultBaseline: str  # HISTORICAL_WEEKLY.
    showByDefault: bool
    baselines: Dict[str, MetricBaseline]


# ── Base ────────────────────────────────────────────────────


#: Instance attribute holding the response keys a model does not declare. It is
#: not a dataclass field, so ``==``, ``repr()`` and ``dataclasses.asdict()`` stay
#: field-based. Set only when there is at least one such key.
_EXTRA_ATTR = "_extra_fields"
_NO_EXTRA: Mapping[str, Any] = MappingProxyType({})
_DECLARED: Dict[type, FrozenSet[str]] = {}
_NONE_REMOVED: Mapping[str, str] = MappingProxyType({})


def _declared_fields(cls: type) -> FrozenSet[str]:
    names = _DECLARED.get(cls)
    if names is None:
        names = frozenset(f.name for f in dataclasses.fields(cls))
        _DECLARED[cls] = names
    return names


def _extra_of(obj: Any) -> Mapping[str, Any]:
    # Read the instance dict directly: this runs inside ``__getattr__``, so it must
    # never trigger attribute lookup itself (no recursion on half-built objects).
    try:
        return object.__getattribute__(obj, "__dict__").get(_EXTRA_ATTR) or _NO_EXTRA
    except AttributeError:
        return _NO_EXTRA


_SLASHED_ID = re.compile(r"kb/([^/]+)/([^/]+)")


def _public_id(value: Any) -> Any:
    """An entity id in its one spelling, ``kb-person-65``, from that or the older ``kb/person/65``."""
    old = _SLASHED_ID.fullmatch(value) if isinstance(value, str) else None
    return f"kb-{old.group(1)}-{old.group(2)}" if old else value


def _removed_message(name: str, instead: str) -> str:
    return f"{name!r} was removed in sentisense 1.0.0. {instead}"


class _Row(Dict[str, Any]):
    """A plain response dictionary without the keys 1.0.0 removed, which says so when asked for one."""

    _removed: Mapping[str, str] = MappingProxyType({})

    def __missing__(self, key: str) -> Any:
        if key in self._removed:
            raise KeyError(_removed_message(key, self._removed[key]))
        raise KeyError(key)

    def get(self, key: str, default: Any = None) -> Any:  # type: ignore[override]
        if key in self._removed and key not in self:
            raise KeyError(_removed_message(key, self._removed[key]))
        return super().get(key, default)


def _without(row: Any, removed: Mapping[str, str]) -> Any:
    """``row`` without the ``removed`` keys, each mapped to what to use instead."""
    if not isinstance(row, dict):
        return row
    kept = _Row((key, value) for key, value in row.items() if key not in removed)
    kept._removed = removed
    return kept


def _with_extra(obj: Any, data: Any) -> Any:
    """Keep the keys of ``data`` that ``obj``'s class does not declare.

    Every ``from_dict`` returns through this helper, so a key the API adds before
    the model declares it stays readable instead of being dropped. Nested models
    keep their own keys through their own ``from_dict``.
    """
    if obj is None or not isinstance(data, dict):
        return obj
    declared = _declared_fields(type(obj))
    for name in ("kbEntityId", "entityId"):
        if name in declared:
            setattr(obj, name, _public_id(getattr(obj, name)))
    removed = type(obj)._REMOVED
    extra = {k: v for k, v in data.items() if k not in declared and k not in removed}
    if extra:
        object.__setattr__(obj, _EXTRA_ATTR, extra)
    return obj


def _plain(value: Any) -> Any:
    """``value`` with every model inside it turned into a plain dictionary."""
    if isinstance(value, (APIModel, PreviewResult)):
        return value.to_dict()
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _same_name(name: str, candidates: Iterable[str]) -> Optional[str]:
    """The candidate that is ``name`` in another spelling (``current_price``, ``currentPrice``)."""
    folded = name.replace("_", "").lower()
    for candidate in candidates:
        if candidate != name and candidate.replace("_", "").lower() == folded:
            return candidate
    return None


@dataclass
class APIModel:
    """Base class providing dict-style access on dataclass instances.

    Keys the response carries but the model does not declare are kept: read them
    with ``obj.get("key")``, ``obj["key"]``, ``"key" in obj`` or ``obj.key``, or
    list them with :attr:`extra_fields`. Declared fields always take precedence.
    An object built with its constructor rather than ``from_dict`` has none.
    """

    #: Names 1.0.0 removed from this model, each with what to use instead. They are never read
    #: from a response, and asking for one says so.
    _REMOVED = _NONE_REMOVED

    def __getitem__(self, key: str) -> Any:
        extra = _extra_of(self)
        if key in extra:
            return extra[key]
        return getattr(self, key)

    def get(self, key: str, default: Any = None) -> Any:
        extra = _extra_of(self)
        if key in extra:
            return extra[key]
        if key in type(self)._REMOVED:
            raise AttributeError(_removed_message(key, type(self)._REMOVED[key]))
        return getattr(self, key, default)

    def __contains__(self, key: str) -> bool:
        return key in _extra_of(self) or hasattr(self, key)

    if not TYPE_CHECKING:
        # Hidden from type checkers so a misspelled declared field is still flagged;
        # typed code reads undeclared keys with ``.get()`` or ``extra_fields``.
        def __getattr__(self, name: str) -> Any:
            # Runs only after normal lookup failed, so declared fields, methods and
            # properties always win. Private and dunder names are never answered from
            # the response, which keeps copy, pickle and hasattr probes ordinary.
            if not name.startswith("_"):
                extra = _extra_of(self)
                if name in extra:
                    return extra[name]
                if name in type(self)._REMOVED:
                    raise AttributeError(_removed_message(name, type(self)._REMOVED[name]))
            message = f"{type(self).__name__!r} object has no attribute {name!r}"
            if not name.startswith("_"):
                meant = _same_name(name, [*_declared_fields(type(self)), *_extra_of(self)])
                if meant:
                    message += f". Did you mean {meant!r}?"
            raise AttributeError(message)

    @property
    def extra_fields(self) -> Mapping[str, Any]:
        """The response keys this model does not declare, as received.

        A read-only mapping, empty when there are none. A key here is reachable but
        not yet part of the typed model, so read it with ``.get()``.
        """
        return MappingProxyType(dict(_extra_of(self)))

    def to_dict(self) -> Dict[str, Any]:
        """This object as a plain dictionary, ready for ``json.dumps``.

        Keys are the API's own field names. Nested models are converted too, fields the
        model does not declare are included, and a declared field the response did not
        carry has its default, usually ``None``.
        """
        plain = {f.name: _plain(getattr(self, f.name)) for f in dataclasses.fields(self)}
        plain.update((key, _plain(value)) for key, value in _extra_of(self).items())
        return plain

    @classmethod
    def from_dict(cls, data: dict) -> "APIModel":
        """Construct from a JSON dict, keeping undeclared keys in :attr:`extra_fields`."""
        if data is None:
            return None  # type: ignore[return-value]
        known = _declared_fields(cls)
        return _with_extra(cls(**{k: v for k, v in data.items() if k in known}), data)


# ── Preview wrapper ─────────────────────────────────────────


@dataclass
class DossierAllowance(APIModel):
    """A free key's monthly allowance of full options dossiers, as one call left it.

    Read it from :attr:`PreviewResult.dossier_allowance` on a free key's options
    summary, when the response carries it; it can be absent, and ``None`` then means
    unknown, not zero left. The allowance belongs to the account, so every key on it
    draws from one count, and
    another request can spend it before your next call: ``is_preview`` says what a
    response is, ``remaining`` only what this call left.
    """

    limit: Optional[int] = None
    """Full dossiers the account receives per calendar month."""
    remaining: Optional[int] = None
    """Full dossiers left after this call, never negative: ``0`` on the last full dossier
    and on every preview. On a sample company's summary it is the count as it stands,
    unchanged by that call."""
    resetsAt: Optional[int] = None
    """When the allowance next resets, Unix epoch seconds: the start of the first day of
    next month, Eastern time."""


class PreviewResult(Generic[T]):
    """Transparent proxy wrapping auto-unwrapped API data with preview metadata.

    Access the underlying data via ``.data``, or directly via attribute or item
    access for object-wrapped results. Check ``.is_preview`` and
    ``.preview_reason`` for tier information. ``.total_count`` is the number of
    items that exist behind the response: on a preview it is the size of the full
    dataset, so you can show "showing N of total_count"; on a paged endpoint it is
    the size of the whole matching set on every tier, so compare it against the
    page you were handed to decide whether to fetch the next ``offset``. It is
    ``None`` only on endpoints that return everything and therefore have no page
    to count past.

    ``.upgrade`` is set only on a preview and tells you how to lift the gate:
    a dict with ``plan``, ``message``, ``price``, ``url`` and ``relay``. Show
    ``message`` and ``url`` to your user rather than hard-coding a price, since
    the copy and the offer are set server-side. It is ``None`` on a full
    response, and every key inside it should be read with ``.get()``. On a
    ``PRO_REQUIRED`` preview it may also carry ``sampleTickers``, a list of the
    sample companies whose full data a free key can read.

    ``.withheld_fields`` (wire key ``withheldFields``) lists the sorted, distinct
    paths the Free preview masked, omitted or shortened, such as ``data.kpis``.
    An empty list means nothing was withheld. An absent field gives ``None``.

    ``.sample_company`` (wire key ``sampleCompany``) is ``True`` only when a free
    key received real, full data because the ticker is one of the sample
    companies, and ``None`` otherwise. It never marks placeholder data.

    ``.dossier_allowance`` (wire key ``dossierAllowance``) is set, when available, only
    on options summary responses for a free key, full dossiers, previews and sample
    companies alike: a :class:`DossierAllowance` with how many full dossiers the key's
    account has left this calendar month (``remaining`` of ``limit``) and when the
    count resets (``resetsAt``, Unix epoch seconds). It is ``None`` when the response
    does not carry it, as on every PRO key, a delisted ticker, a summary with no
    snapshot and every other endpoint.

    For list-wrapped endpoints (e.g. ``get_politician_members()``), prefer
    ``result.data``, ``list(result)``, or ``for item in result`` over
    attribute access, since a list has no named fields to delegate to.

    ``.to_dict()`` gives the whole result back as plain data, under the API's own names.
    """

    withheld_fields: Optional[List[str]] = None

    if not TYPE_CHECKING:
        # Defaults for an object restored without these attributes, such as one pickled or
        # cached by a version that predates them. Without them the lookup would fall
        # through to the payload and raise. Every constructed object sets its own value.
        # Hidden from type checkers so the attributes type exactly as before.
        total_count = None
        upgrade = None
        sample_company = None
        dossier_allowance = None

    def __init__(
        self,
        data: T,
        is_preview: bool,
        preview_reason: Optional[str],
        total_count: Optional[int] = None,
        upgrade: Optional[dict] = None,
        sample_company: Optional[bool] = None,
        dossier_allowance: Optional[DossierAllowance] = None,
        withheld_fields: Optional[List[str]] = None,
    ):
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "is_preview", is_preview)
        object.__setattr__(self, "preview_reason", preview_reason)
        object.__setattr__(self, "total_count", total_count)
        object.__setattr__(self, "upgrade", upgrade)
        object.__setattr__(self, "sample_company", sample_company)
        object.__setattr__(self, "dossier_allowance", dossier_allowance)
        object.__setattr__(self, "withheld_fields", withheld_fields)

    @property
    def data(self) -> T:
        """The unwrapped API payload. Works for both list and object responses."""
        return object.__getattribute__(self, "_data")

    def __getattr__(self, name: str) -> Any:
        data = object.__getattribute__(self, "_data")
        try:
            return getattr(data, name)
        except AttributeError:
            # Fall back to dict-style access when the wrapped data is a plain dict
            # (e.g. endpoints not yet migrated to a typed dataclass). Keeps the proxy's
            # "transparent" promise honest regardless of response shape.
            if isinstance(data, dict) and name in data:
                return data[name]
            if name.startswith("_") or name in getattr(type(data), "_REMOVED", ()):
                raise
        raise AttributeError(self._missing_attribute(name, data))

    def _missing_attribute(self, name: str, data: Any) -> str:
        """What to say when neither this result nor its payload has ``name``."""
        message = f"{type(self).__name__!r} object has no attribute {name!r}"
        meant = _same_name(name, vars(self))
        if meant:
            return f"{message}. Did you mean {meant!r}?"
        if isinstance(data, Mapping):
            meant = _same_name(name, [key for key in data if isinstance(key, str)])
            if meant:
                return f"{message}. The payload spells it {meant!r}: read result.data[{meant!r}]"
            keys = [repr(key) for key in data]
            listed = ", ".join(keys[:12]) + (", ..." if len(keys) > 12 else "")
            return (
                f"{message}, and its payload has no such key. The payload is a dictionary in "
                f"result.data, with keys {listed or '(none)'}"
            )
        if isinstance(data, list):
            return f"{message}. The payload is a list of {len(data)} rows: loop over it, or use result.data"
        if data is None:
            return f"{message}, and the response carries no data (result.data is None)"
        meant = _same_name(name, _declared_fields(type(data)) if dataclasses.is_dataclass(data) else ())
        if meant:
            return f"{message}. The payload spells it {meant!r}: read result.data.{meant}"
        return f"{message}, and neither does its payload, a {type(data).__name__!r} in result.data"

    def to_dict(self) -> Dict[str, Any]:
        """The envelope and its payload as plain data, ready for ``json.dumps``.

        Keys are the API's own names (``isPreview``, ``totalCount``, ``data``). Envelope
        fields the response did not carry are left out.
        """
        plain: Dict[str, Any] = {
            "isPreview": self.is_preview,
            "previewReason": self.preview_reason,
            "data": _plain(self.data),
        }
        for name, value in vars(self).items():
            if value is not None and name not in ("_data", "is_preview", "preview_reason"):
                head, *rest = name.split("_")
                plain[head + "".join(word.title() for word in rest)] = _plain(value)
        return plain

    def __getitem__(self, key: Any) -> Any:
        return self._data[key]  # type: ignore[index]

    def __contains__(self, key: Any) -> bool:
        # Membership follows the payload: a key of an object or dict payload, an
        # item of a list payload. A None payload contains nothing.
        data = self._data
        return False if data is None else key in data  # type: ignore[operator]

    def __iter__(self) -> Iterator:
        data = self._data
        # A None payload (e.g. an uncovered or unknown ticker) iterates as empty.
        return iter(()) if data is None else iter(data)  # type: ignore[arg-type]

    def __len__(self) -> int:
        data = self._data
        return 0 if data is None else len(data)  # type: ignore[arg-type]

    def __bool__(self) -> bool:
        # Truthiness follows the payload: a None payload or an empty list/dict is
        # falsy, an object payload is truthy. Defined explicitly so ``if result:``
        # never falls through to ``__len__`` on a payload that has no length.
        return bool(self._data)

    def __repr__(self) -> str:
        return f"PreviewResult(is_preview={self.is_preview}, data={self._data!r})"


# ── Stock types ─────────────────────────────────────────────


@dataclass
class ExtendedHoursInfo(APIModel):
    """Pre-market or after-hours session view embedded in price / quote responses.

    Present only when the snapshot sees pre-market (04:00-09:30 ET) or after-hours
    (16:00-20:00 ET) activity. ``change`` and ``changePercent`` are server-computed
    versus the regular-session ``currentPrice``.
    """

    session: str = ""  # "pre" or "post"
    price: Optional[float] = None
    change: Optional[float] = None
    changePercent: Optional[float] = None


def _with_extended_hours(quote: Any) -> Any:
    """Turn a price's raw ``extendedHours`` object into :class:`ExtendedHoursInfo`."""
    if quote is not None and isinstance(quote.extendedHours, dict):
        quote.extendedHours = ExtendedHoursInfo.from_dict(quote.extendedHours)
    return quote


@dataclass
class StockPrice(APIModel):
    """Latest stock price data, delayed 15 minutes.

    ``currentPrice`` is always the regular-session price (the most recent
    regular-session value during RTH, most recent regular-session close
    otherwise). ``extendedHours`` is populated only during pre-market or
    after-hours sessions.

    ``priceAsOf`` is when the market data behind ``currentPrice`` is from, in
    Unix milliseconds. Read it for freshness rather than ``timestamp``, which is
    when the response was served and therefore always reads as now. It is
    ``None`` outside regular hours and whenever the upstream data carries no
    time of its own, so treat ``None`` as unknown age, not as fresh.
    """

    ticker: str = ""
    # Always sent: an account without market prices is refused this method instead.
    currentPrice: float = None  # type: ignore[assignment]
    change: float = None  # type: ignore[assignment]
    changePercent: float = None  # type: ignore[assignment]
    previousClose: float = None  # type: ignore[assignment]
    volume: int = None  # type: ignore[assignment]
    timestamp: int = 0
    extendedHours: Optional[ExtendedHoursInfo] = None
    # Appended so that any positional construction of this dataclass keeps
    # binding the same arguments.
    priceAsOf: Optional[int] = None
    # Listing lifecycle. ``None`` for an ordinarily listed stock, which is almost every
    # ticker. ``"DELISTED"`` means the company no longer trades publicly and EVERY price
    # field above is frozen at the last trade before ``delistedDate``: it is not a live
    # price, and ``changePercent`` should not be rendered as a market move.
    # ``"PENDING_DELISTING"`` means a merger or take-private is scheduled but the stock
    # still trades normally, so the figures above ARE current; treat it as informational,
    # not as a data-quality warning.
    listingStatus: Optional[str] = None
    # ISO date (YYYY-MM-DD) trading stopped. ``None`` unless ``listingStatus`` is DELISTED.
    delistedDate: Optional[str] = None
    # Why it delisted: "acquired", "take_private", "bankruptcy", "exchange_rule", "merged".
    delistingReason: Optional[str] = None
    # Cache expiration in Unix epoch seconds.
    expiresEpochSecond: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "StockPrice":
        return _with_extended_hours(super().from_dict(data))  # type: ignore[return-value]


@dataclass
class StockQuote(APIModel):
    """Aggregate quote snapshot from GET /api/v1/stocks/{ticker}/quote.

    Combines the latest price (delayed 15 minutes), today OHLC, 52-week range,
    market cap, and key fundamentals into a single payload. All fields except ``ticker`` may be
    ``None`` when the upstream data source is unavailable.

    ``currentPrice`` is always the regular-session price. ``extendedHours`` is
    populated only during pre-market or after-hours sessions; see
    :class:`ExtendedHoursInfo` for the nested shape.

    ``priceAsOf`` is when the market data behind ``currentPrice`` is from, in
    Unix milliseconds. Read it for freshness rather than ``timestamp``, which is
    when the response was served and therefore always reads as now. It is
    ``None`` outside regular hours and whenever the upstream data carries no
    time of its own, so treat ``None`` as unknown age, not as fresh.

    ``reportedCurrency`` names the currency the filer reports in ("USD", "KRW",
    ...) and travels with the filing-derived fields (``epsTTM``, ``peRatio``).
    It is ``None`` when the quote carries no filing-derived data; that means the
    currency is unknown, not implicitly USD. Price fields are always quoted in
    the listing currency of the exchange, which for an ADR is USD even when the
    filer reports in something else, so never mix the two.
    """

    ticker: str = ""
    currentPrice: Optional[float] = None
    change: Optional[float] = None
    changePercent: Optional[float] = None
    volume: Optional[int] = None
    open: Optional[float] = None
    dayHigh: Optional[float] = None
    dayLow: Optional[float] = None
    previousClose: Optional[float] = None
    week52High: Optional[float] = None
    week52Low: Optional[float] = None
    marketCap: Optional[float] = None
    peRatio: Optional[float] = None
    epsTTM: Optional[float] = None
    dividendYield: Optional[float] = None
    movingAverage200Day: Optional[float] = None
    timestamp: Optional[int] = None
    extendedHours: Optional[ExtendedHoursInfo] = None
    # Appended rather than grouped with the filing-derived fields above so that any
    # positional construction of this dataclass keeps binding the same arguments.
    reportedCurrency: Optional[str] = None
    priceAsOf: Optional[int] = None
    # Listing lifecycle. ``None`` for an ordinarily listed stock, which is almost every
    # ticker. ``"DELISTED"`` means the company no longer trades publicly and EVERY price
    # field above is frozen at the last trade before ``delistedDate``: it is not a live
    # quote, and ``changePercent`` should not be rendered as a market move.
    # ``"PENDING_DELISTING"`` means a merger or take-private is scheduled but the stock
    # still trades normally, so the figures above ARE current; treat it as informational,
    # not as a data-quality warning.
    listingStatus: Optional[str] = None
    # ISO date (YYYY-MM-DD) trading stopped. ``None`` unless ``listingStatus`` is DELISTED.
    delistedDate: Optional[str] = None
    # Why it delisted: "acquired", "take_private", "bankruptcy", "exchange_rule", "merged".
    delistingReason: Optional[str] = None
    # Set on a fund ticker the ETF endpoints cover: API paths with the fund view, for
    # example ``["/api/v1/etfs/SPY/quote"]``, which adds AUM, expense ratio, NAV and
    # inception date (see ``get_etf_quote``). ``None`` for stocks and uncovered funds.
    seeInstead: Optional[List[str]] = None

    @classmethod
    def from_dict(cls, data: dict) -> "StockQuote":
        return _with_extended_hours(super().from_dict(data))  # type: ignore[return-value]


@dataclass
class SimilarStock(APIModel):
    """Peer/similar stock with optional price data."""

    _REMOVED = {"kbEntityId": "Use 'symbol'."}

    symbol: str = ""
    name: str = ""
    price: Optional[float] = None
    changePercent: Optional[float] = None


@dataclass
class ShareClass(APIModel):
    """One separately listed share class of a company.

    Carried in ``shareClasses`` on the stock profile and on the primary class's
    row of the detailed stock list, primary class first: ``GOOGL`` then
    ``GOOG``, ``BRK.B`` then ``BRK.A``, ``ZG`` then ``Z``.
    """

    ticker: str = ""
    primary: bool = False


@dataclass
class StockDetail(APIModel):
    """Stock with company name and entity metadata.

    The API names the company in two fields: ``simpleName`` is the short display
    name ("Agilent") and ``companyName`` is the legal name ("Agilent
    Technologies, Inc.").

    ``shareClasses`` is set only on the row of a company whose separately
    listed classes are tracked as one company, and lists every class, primary
    first (the ``GOOGL`` row lists ``GOOGL`` then ``GOOG``). The other classes
    have no row of their own. It is ``None`` on every other row.
    """

    _REMOVED = {"name": "Use 'simpleName' or 'companyName'."}

    ticker: str = ""
    simpleName: str = ""
    companyName: str = ""
    kbEntityId: Optional[str] = None
    urlSlug: Optional[str] = None
    brandColor: Optional[str] = None
    socialDominance: Optional[Dict[str, Any]] = None
    shareClasses: Optional[List[ShareClass]] = None

    def __post_init__(self) -> None:
        if self.shareClasses is not None:
            self.shareClasses = [
                sc if isinstance(sc, ShareClass) else ShareClass.from_dict(sc)
                for sc in self.shareClasses
            ]


@dataclass
class StockImage(APIModel):
    """Image URLs for one ticker. Returned by ``client.get_stock_images``.

    ``GET`` a URL to receive the image bytes. The image fetch itself needs no API key,
    so a URL works directly in an ``<img src>`` tag. URLs change when brand assets are
    refreshed, so re-read them rather than storing them long term.
    """

    # Square icon. For an ETF, the image of its fund family.
    iconUrl: Optional[str] = None
    # Company logo. None for an ETF, which has no company branding.
    logoUrl: Optional[str] = None


@dataclass
class MarketStatus(APIModel):
    """Market open/closed status."""

    status: str = ""  # "open" or "closed"
    timestamp: int = 0


# ── Stock graph types ───────────────────────────────────────


@dataclass
class GraphNode(APIModel):
    """One entity in a stock graph.

    ``slug`` is the identifier every edge and group refers to. It is the same
    ``urlSlug`` the metrics and documents endpoints accept, so a node can be passed
    straight to :meth:`~sentisense.SentiSenseClient.get_metrics`.
    """

    slug: str = ""
    displayName: str = ""
    type: str = ""  # e.g. "COMPANY", "PERSON", "PRODUCT_OR_SERVICE"
    category: Optional[str] = None
    """Product category, present only on PRODUCT_OR_SERVICE nodes when known."""


@dataclass
class GraphEdge(APIModel):
    """One typed relationship between two graph nodes, addressed by slug.

    ``type`` names the relationship (for example ``"LEADS"``, ``"FOUNDED"``,
    ``"PRODUCT_OF"``, ``"VARIANT_OF"``, ``"PEER"``). ``direction`` is ``"DIRECTED"``
    (``source`` relates to ``target``) or ``"BIDIRECTIONAL"``.

    ``properties`` holds string-valued attributes of the relationship, such as
    ``role`` and ``since`` on a ``LEADS`` edge or ``year`` on a ``FOUNDED`` edge. Keys
    vary by edge type and most edges carry none, so read them with ``.get()``. Values
    are strings even when they look numeric.
    """

    source: str = ""
    target: str = ""
    type: str = ""
    direction: str = ""
    properties: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "GraphEdge":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            source=data.get("source", ""),
            target=data.get("target", ""),
            type=data.get("type", ""),
            direction=data.get("direction", ""),
            properties=dict(data.get("properties") or {}),
        ), data)


@dataclass
class GraphProductFamily(APIModel):
    """A product family and the slugs of its variants (e.g. a phone line and its models)."""

    family: str = ""  # slug of the family's parent product
    members: List[str] = field(default_factory=list)  # slugs of the variants


@dataclass
class GraphGroups(APIModel):
    """The graph's nodes bucketed by role, each list holding node slugs."""

    people: List[str] = field(default_factory=list)
    products: List[str] = field(default_factory=list)
    productFamilies: List[GraphProductFamily] = field(default_factory=list)
    peers: List[str] = field(default_factory=list)
    organizations: List[str] = field(default_factory=list)
    publishers: List[str] = field(default_factory=list)
    topics: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "GraphGroups":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            people=list(data.get("people") or []),
            products=list(data.get("products") or []),
            productFamilies=[
                GraphProductFamily.from_dict(f) for f in (data.get("productFamilies") or [])
            ],
            peers=list(data.get("peers") or []),
            organizations=list(data.get("organizations") or []),
            publishers=list(data.get("publishers") or []),
            topics=list(data.get("topics") or []),
        ), data)


@dataclass
class GraphCounts(APIModel):
    """Node and edge totals for the returned graph, plus a node count per type."""

    nodes: int = 0
    edges: int = 0
    byType: Dict[str, int] = field(default_factory=dict)


@dataclass
class StockGraph(APIModel):
    """The ontology graph around one ticker. Returned by ``client.get_stock_graph``.

    ``root`` is the slug of the company node the traversal starts from. ``depth`` (1 or
    2) and ``cap`` (maximum nodes, 1 to 200) echo the request. ``truncated`` is true when
    the cap cut the traversal short. ``omitted`` counts nodes left out because they have
    no slug to address them by.

    Every identifier in ``nodes``, ``edges`` and ``groups`` is a slug, the same
    ``urlSlug`` handle the metrics and documents endpoints take.
    """

    ticker: str = ""
    root: str = ""
    depth: int = 1
    cap: int = 75
    truncated: bool = False
    omitted: int = 0
    counts: Optional[GraphCounts] = None
    groups: Optional[GraphGroups] = None
    nodes: List[GraphNode] = field(default_factory=list)
    edges: List[GraphEdge] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "StockGraph":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            ticker=data.get("ticker", ""),
            root=data.get("root", ""),
            depth=data.get("depth", 1),
            cap=data.get("cap", 75),
            truncated=bool(data.get("truncated", False)),
            omitted=data.get("omitted", 0),
            counts=GraphCounts.from_dict(data["counts"]) if data.get("counts") is not None else None,
            groups=GraphGroups.from_dict(data["groups"]) if data.get("groups") is not None else None,
            nodes=[GraphNode.from_dict(n) for n in (data.get("nodes") or [])],
            edges=[GraphEdge.from_dict(e) for e in (data.get("edges") or [])],
        ), data)


# ── Ontology types ──────────────────────────────────────────


@dataclass
class EntitySearchResult(APIModel):
    """One match from ``client.search_entities``. Matches arrive best first.

    Pass ``urlSlug`` to ``client.get_metrics`` as ``symbol`` to read the entity's
    sentiment, mentions or SentiSense Score over time.
    """

    name: str = ""  # display name
    # Canonical handle for the metrics endpoints' symbol argument.
    urlSlug: Optional[str] = None
    # "company", "country", "etf", "organization", "person", "product" or "topic".
    type: str = ""
    # Primary ticker for a company or ETF; None for every other entity.
    ticker: Optional[str] = None
    # Companies only: "public_tracked" (listed on a market we price), "public_untracked"
    # (listed on a market we do not price) or "private" (not listed). None for every other
    # entity type.
    listingCoverage: Optional[str] = None
    # The untracked listing as one string, e.g. "KRX: 005930". Set only when
    # listingCoverage is "public_untracked"; show it in place of a ticker.
    listing: Optional[str] = None


# ── Calendar types ──────────────────────────────────────────


@dataclass
class EarningsEvent(APIModel):
    """A single upcoming-earnings entry."""

    ticker: str = ""
    companyName: str = ""
    earningsDate: str = ""  # ISO calendar day "YYYY-MM-DD"
    earningsTime: str = ""  # before_open | after_close | during_market | unknown
    # Start of the earnings conference call as the company's own announcement states it: an ISO 8601
    # date-time WITH the UTC offset, e.g. "2026-11-19T10:00:00-05:00". It is an ISO string, not epoch
    # seconds (an exception to the usual timestamp convention). It can fall on the day after
    # earningsDate (a release after the close, a call the next morning). None when the row is not
    # confirmed, the announcement gives no time, or the company holds no call. Never derived from
    # earningsTime.
    callTime: Optional[str] = None
    # The https link the company's announcement gives for the call's webcast; None when it gives none.
    # Some links need a free registration, and some go live only shortly before the call. Filled only
    # on confirmed rows.
    webcastUrl: Optional[str] = None
    fiscalQuarter: Optional[str] = None
    confirmed: bool = False
    estimatedEps: Optional[float] = None
    estimatedRevenue: Optional[float] = None  # consensus revenue estimate
    actualEps: Optional[float] = None  # reported EPS; None until the company reports
    actualRevenue: Optional[float] = None  # reported revenue; None until the company reports
    epsSurprisePct: Optional[float] = None  # (actual - estimate) / abs(estimate) * 100; None if either is missing or the estimate is 0
    revenueSurprisePct: Optional[float] = None  # same formula on revenue
    epsBasis: Optional[str] = None  # "gaap" | "adjusted" | "unknown" for actualEps; None until the company reports


@dataclass
class CalendarMeta(APIModel):
    """Provenance for a calendar response."""

    generatedAt: Optional[int] = None  # epoch seconds
    windowStart: Optional[str] = None  # ISO date
    windowEnd: Optional[str] = None  # ISO date
    count: int = 0
    source: str = "sentisense"


@dataclass
class EarningsCalendar(APIModel):
    """Upcoming earnings calendar: events plus window metadata.

    ``latestReported`` is set only on a request filtered to one ticker: the most
    recent calendar row for that ticker dated on or before today (US Eastern),
    with the same fields as an event in ``earnings``. It is independent of the
    ``earnings`` window and its filters, so it can be present while ``earnings`` is
    empty. ``None`` when no row qualifies, and on market-wide requests.

    Note: no ``data`` field by design (it would shadow ``PreviewResult.data``).
    """

    earnings: List[EarningsEvent] = field(default_factory=list)
    metadata: Optional[CalendarMeta] = None
    latestReported: Optional[EarningsEvent] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EarningsCalendar":
        latest = data.get("latestReported")
        return _with_extra(cls(
            earnings=[EarningsEvent.from_dict(e) for e in data.get("earnings", [])],
            metadata=CalendarMeta.from_dict(data.get("metadata") or {}),
            latestReported=EarningsEvent.from_dict(latest) if isinstance(latest, dict) else None,
        ), data)


@dataclass
class CalendarListing(APIModel):
    """One calendar advertised by ``client.list_calendars()``."""

    type: Optional[str] = None
    """The calendar's id, e.g. ``"earnings"``."""
    path: Optional[str] = None
    """The API path that serves it, e.g. ``"/api/v1/calendar/earnings"``."""
    description: Optional[str] = None
    """One line on what the calendar holds."""


@dataclass
class CalendarListResponse(APIModel):
    """Discovery envelope returned by ``client.list_calendars()``.

    Iterate ``calendars`` rather than hardcoding paths. Today it lists one calendar,
    ``earnings``, which :meth:`SentiSenseClient.get_earnings_calendar` reads.
    """

    calendars: List[CalendarListing] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "CalendarListResponse":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            calendars=[CalendarListing.from_dict(c) for c in (data.get("calendars") or []) if c is not None],
        ), data)


# ── Earnings analysis report types ──────────────────────────


@dataclass
class EarningsKpiHighlight(APIModel):
    """One KPI card on a reported quarter.

    ``value`` and ``yoy`` are display strings, already formatted (``"$109.4B"``,
    ``"+16% YoY"``), not numbers to compute with. ``yoy`` is ``None`` when the
    quarter carries no year-over-year comparison for that line.
    """

    label: str = ""
    value: str = ""
    yoy: Optional[str] = None


@dataclass
class EarningsSource(APIModel):
    """A citation backing a reported quarter."""

    title: str = ""
    url: str = ""


@dataclass
class EarningsQuarter(APIModel):
    """One fiscal quarter of the earnings analysis report.

    The wire shape depends on the caller's tier, so branch on the envelope's
    ``is_preview`` rather than on field presence. ``fiscalPeriod``,
    ``reportDate``, ``headline``, ``hasTranscript``, ``generatedAt`` and
    ``source`` arrive on both tiers.

    PRO adds the bodies: ``summaryMd``, the full ``kpiHighlights``,
    ``guidance``, ``transcriptSummaryMd``, ``transcriptHighlights``,
    ``transcriptGeneratedAt`` and ``sources``.

    The FREE preview replaces those bodies with shape: up to two
    ``kpiHighlights`` cards (without ``yoy``) plus ``kpiHighlightCount``,
    the section titles in ``summaryTopics`` and ``transcriptTopics``, and
    ``hasGuidance`` with ``guidanceDirection`` in place of the guidance
    language. It never carries a body, a KPI history, or a guidance figure.

    Absence is explicit: a quarter with no call summary sets
    ``hasTranscript`` to ``False`` rather than dropping the concept, so a
    client can say "no call summary yet" instead of rendering nothing.
    """

    fiscalPeriod: str = ""
    reportDate: str = ""  # ISO calendar day "YYYY-MM-DD"
    headline: str = ""
    hasTranscript: bool = False
    generatedAt: Optional[int] = None  # epoch seconds
    source: Optional[str] = None  # "press_release" | "transcript"

    # PRO
    summaryMd: Optional[str] = None
    kpiHighlights: List[EarningsKpiHighlight] = field(default_factory=list)
    guidance: Optional[str] = None
    transcriptSummaryMd: Optional[str] = None
    transcriptHighlights: List[EarningsKpiHighlight] = field(default_factory=list)
    transcriptGeneratedAt: Optional[int] = None  # epoch seconds
    sources: List[EarningsSource] = field(default_factory=list)

    # FREE preview
    kpiHighlightCount: Optional[int] = None
    summaryTopics: List[str] = field(default_factory=list)
    transcriptTopics: List[str] = field(default_factory=list)
    hasGuidance: Optional[bool] = None
    guidanceDirection: Optional[str] = None  # RAISED | CUT | HELD | MIXED | None

    @classmethod
    def from_dict(cls, data: dict) -> "EarningsQuarter":
        known = {f.name for f in dataclasses.fields(cls)}
        nested = {"kpiHighlights", "transcriptHighlights", "sources"}
        base = {k: v for k, v in data.items() if k in known and k not in nested}
        return _with_extra(cls(
            **base,
            kpiHighlights=[
                EarningsKpiHighlight.from_dict(k) for k in (data.get("kpiHighlights") or [])
            ],
            transcriptHighlights=[
                EarningsKpiHighlight.from_dict(k)
                for k in (data.get("transcriptHighlights") or [])
            ],
            sources=[EarningsSource.from_dict(s) for s in (data.get("sources") or [])],
        ), data)


class EarningsSummariesResult(PreviewResult[List[EarningsQuarter]]):
    """The result of :meth:`~sentisense.SentiSenseClient.get_earnings_summaries`.

    Behaves exactly like :class:`PreviewResult` over a list of
    :class:`EarningsQuarter`, and adds ``.ticker`` from the response envelope:
    the listing the quarters' per-share figures (such as EPS highlights) are
    quoted for. Summaries are stored under a company's primary share class, so
    ``BRK-A`` answers ``"BRK.B"`` and ``GOOG`` answers ``"GOOGL"``. It is
    ``None`` on older responses that do not carry it.
    """

    def __init__(
        self,
        data: List[EarningsQuarter],
        is_preview: bool,
        preview_reason: Optional[str],
        total_count: Optional[int] = None,
        upgrade: Optional[dict] = None,
        ticker: Optional[str] = None,
        sample_company: Optional[bool] = None,
        withheld_fields: Optional[List[str]] = None,
    ):
        super().__init__(
            data, is_preview, preview_reason, total_count, upgrade, sample_company,
            withheld_fields=withheld_fields,
        )
        object.__setattr__(self, "ticker", ticker)


@dataclass
class RecentEarningsEntry(APIModel):
    """One company that reported inside the recent window."""

    ticker: str = ""
    fiscalPeriod: str = ""
    reportDate: str = ""  # ISO calendar day "YYYY-MM-DD"
    headline: str = ""
    hasTranscriptSummary: bool = False
    generatedAt: Optional[int] = None  # epoch seconds


@dataclass
class EarningsReaction(APIModel):
    """The measured session move following one earnings announcement."""

    reportDate: str = ""  # ISO calendar day "YYYY-MM-DD"
    timing: Optional[str] = None  # "AMC" | "BMO" | None; always present
    priorClose: Optional[float] = None
    nextClose: Optional[float] = None
    movePct: Optional[float] = None  # signed percent


@dataclass
class EarningsReactions(APIModel):
    """Up to twelve measured earnings reactions for one ticker, newest first."""

    ticker: str = ""
    asOf: str = ""  # ISO calendar day "YYYY-MM-DD"
    reactions: List[EarningsReaction] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "EarningsReactions":
        return _with_extra(cls(
            ticker=data.get("ticker", ""),
            asOf=data.get("asOf", ""),
            reactions=[
                EarningsReaction.from_dict(row) for row in data.get("reactions", [])
            ],
        ), data)


@dataclass
class EarningsStatisticsWindow(APIModel):
    """The calendar span covered by an earnings-statistics block."""

    key: str = ""
    kind: str = ""
    startDate: str = ""  # ISO calendar day "YYYY-MM-DD"
    endDate: str = ""  # ISO calendar day "YYYY-MM-DD"


@dataclass
class EarningsOutcomeStatistics(APIModel):
    """Counts, rates, and measured moves for one earnings outcome."""

    count: int = 0
    rate: Optional[float] = None
    withReaction: int = 0
    fell: Optional[int] = None
    rose: Optional[int] = None
    flat: Optional[int] = None
    fellRate: Optional[float] = None
    averageMovePct: Optional[float] = None  # signed percent


@dataclass
class EarningsStatisticsBaseline(APIModel):
    """Trailing comparison span for an earnings-statistics window."""

    window: EarningsStatisticsWindow = field(default_factory=EarningsStatisticsWindow)
    classifiedEvents: int = 0
    completedReactions: int = 0
    distinctTickers: int = 0
    beatRate: Optional[float] = None
    beatsFellRate: Optional[float] = None
    coverageRatio: Optional[float] = None
    sufficientData: bool = False

    @classmethod
    def from_dict(cls, data: dict) -> "EarningsStatisticsBaseline":
        known = {f.name for f in dataclasses.fields(cls)}
        base = {k: v for k, v in data.items() if k in known and k != "window"}
        return _with_extra(cls(
            **base,
            window=EarningsStatisticsWindow.from_dict(data.get("window") or {}),
        ), data)


@dataclass
class EarningsStatisticsDeviation(APIModel):
    """Signed differences from the trailing baseline."""

    beatRate: Optional[float] = None
    beatsFellRate: Optional[float] = None
    beatRateIsMaterial: bool = False
    beatsFellRateIsMaterial: Optional[bool] = None  # None when beatsFellRate is not sent.


@dataclass
class EarningsStatisticsThresholds(APIModel):
    """Publication and materiality thresholds used for the statistics."""

    minClassifiedEvents: int = 0
    minCoverageRatio: float = 0.0
    baselineWeeks: int = 0
    beatRateDeviation: float = 0.0
    reactionDivergence: float = 0.0


@dataclass
class EarningsStatistics(APIModel):
    """Market-wide earnings outcomes and their realized price reactions."""

    calculationVersion: str = ""
    asOf: int = 0  # epoch seconds
    window: EarningsStatisticsWindow = field(default_factory=EarningsStatisticsWindow)
    eventsInWindow: int = 0
    classifiedEvents: int = 0
    unclassifiedEvents: int = 0
    distinctTickers: int = 0
    completedReactions: int = 0
    pendingReactions: int = 0
    coverageRatio: Optional[float] = None
    sufficientData: bool = False
    insufficientDataReason: Optional[str] = None
    beat: EarningsOutcomeStatistics = field(default_factory=EarningsOutcomeStatistics)
    miss: EarningsOutcomeStatistics = field(default_factory=EarningsOutcomeStatistics)
    inline: EarningsOutcomeStatistics = field(default_factory=EarningsOutcomeStatistics)
    averageMovePct: Optional[float] = None  # signed percent
    baseline: Optional[EarningsStatisticsBaseline] = None
    deviation: Optional[EarningsStatisticsDeviation] = None
    thresholds: EarningsStatisticsThresholds = field(
        default_factory=EarningsStatisticsThresholds
    )

    @classmethod
    def from_dict(cls, data: dict) -> "EarningsStatistics":
        nested = {
            "window",
            "beat",
            "miss",
            "inline",
            "baseline",
            "deviation",
            "thresholds",
        }
        known = {f.name for f in dataclasses.fields(cls)}
        base = {k: v for k, v in data.items() if k in known and k not in nested}
        baseline = data.get("baseline")
        deviation = data.get("deviation")
        return _with_extra(cls(
            **base,
            window=EarningsStatisticsWindow.from_dict(data.get("window") or {}),
            beat=EarningsOutcomeStatistics.from_dict(data.get("beat") or {}),
            miss=EarningsOutcomeStatistics.from_dict(data.get("miss") or {}),
            inline=EarningsOutcomeStatistics.from_dict(data.get("inline") or {}),
            baseline=(
                EarningsStatisticsBaseline.from_dict(baseline)
                if baseline is not None
                else None
            ),
            deviation=(
                EarningsStatisticsDeviation.from_dict(deviation)
                if deviation is not None
                else None
            ),
            thresholds=EarningsStatisticsThresholds.from_dict(
                data.get("thresholds") or {}
            ),
        ), data)


@dataclass
class RankedReportedEarnings(APIModel):
    """One recently reported company in the earnings ranking."""

    ticker: str = ""
    reportDate: str = ""  # ISO calendar day "YYYY-MM-DD"
    fiscalPeriod: Optional[str] = None
    headline: Optional[str] = None
    hasTranscriptSummary: Optional[bool] = None
    estimateEps: Optional[float] = None
    actualEps: Optional[float] = None
    surprisePct: Optional[float] = None  # signed percent
    outcome: str = ""  # BEAT | MISS | INLINE | UNCLASSIFIED
    movePct: Optional[float] = None  # signed percent
    reactionPending: Optional[bool] = None
    liveReactionPct: Optional[float] = None  # signed percent while the session is open
    awaitingConsensus: Optional[bool] = None
    marketCap: Optional[float] = None  # dollars
    sentisenseScore7d: Optional[float] = None  # 7-day average Score, signed and unbounded
    scoreChange7d: Optional[float] = None  # 7-day average minus 30-day average, score units
    importance: Optional[float] = None  # 0 to 1; None when not sent
    # "SIGN_FLIP" when the estimate and the reported EPS sit on opposite sides of zero,
    # "OUTSIZED" when the surprise exceeds 100% of the absolute estimate or the estimate
    # is zero. When set, surprisePct is None: the estimate and the reported EPS are usually
    # on different bases, while estimateEps, actualEps and outcome are still served.
    surpriseFlag: Optional[str] = None
    # The extended-hours move, in signed percent against the report day's regular close.
    afterHoursReactionPct: Optional[float] = None


@dataclass
class RankedUpcomingEarnings(APIModel):
    """One upcoming company in the earnings ranking."""

    ticker: str = ""
    companyName: str = ""
    earningsDate: str = ""  # ISO calendar day "YYYY-MM-DD"
    earningsTime: str = ""  # before_open | after_close | during_market | unknown
    confirmed: bool = False
    estimatedEps: Optional[float] = None
    marketCap: Optional[float] = None  # dollars
    sentisenseScore7d: Optional[float] = None  # 7-day average Score, signed and unbounded
    scoreChange7d: Optional[float] = None  # 7-day average minus 30-day average, score units
    importance: float = 0.0  # 0 to 1


@dataclass
class RankedEarningsSection(APIModel, Generic[T]):
    """A ranked earnings window and the rows returned for it."""

    windowStart: str = ""  # ISO calendar day "YYYY-MM-DD"
    windowEnd: str = ""  # ISO calendar day "YYYY-MM-DD"
    totalInWindow: int = 0
    rows: List[T] = field(default_factory=list)


@dataclass
class RankedEarnings(APIModel):
    """Recently reported and upcoming earnings ranked by importance."""

    _REMOVED = {"rankingVersion": "Nothing replaces it: the order of the rows is the ranking."}

    asOf: int = 0  # epoch seconds
    reported: RankedEarningsSection[RankedReportedEarnings] = field(
        default_factory=RankedEarningsSection
    )
    upcoming: RankedEarningsSection[RankedUpcomingEarnings] = field(
        default_factory=RankedEarningsSection
    )

    @classmethod
    def from_dict(cls, data: dict) -> "RankedEarnings":
        reported = data.get("reported") or {}
        upcoming = data.get("upcoming") or {}
        return _with_extra(cls(
            asOf=data.get("asOf", 0),
            reported=_with_extra(RankedEarningsSection(
                windowStart=reported.get("windowStart", ""),
                windowEnd=reported.get("windowEnd", ""),
                totalInWindow=reported.get("totalInWindow", 0),
                rows=[
                    RankedReportedEarnings.from_dict(row)
                    for row in reported.get("rows", [])
                ],
            ), reported),
            upcoming=_with_extra(RankedEarningsSection(
                windowStart=upcoming.get("windowStart", ""),
                windowEnd=upcoming.get("windowEnd", ""),
                totalInWindow=upcoming.get("totalInWindow", 0),
                rows=[
                    RankedUpcomingEarnings.from_dict(row)
                    for row in upcoming.get("rows", [])
                ],
            ), upcoming),
        ), data)


# ── Insider types ───────────────────────────────────────────


@dataclass
class InsiderActivitySummary(APIModel):
    """Aggregated insider activity for a single ticker."""

    ticker: str = ""
    companyName: str = ""
    tradeCount: int = 0
    insiderCount: int = 0
    totalShares: int = 0
    totalValue: int = 0
    latestDate: str = ""
    latestInsider: str = ""
    latestTitle: str = ""


@dataclass
class InsiderActivity(APIModel):
    """Market-wide insider activity split into buys and sells."""

    buys: List[InsiderActivitySummary] = field(default_factory=list)
    sells: List[InsiderActivitySummary] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "InsiderActivity":
        return _with_extra(cls(
            buys=[InsiderActivitySummary.from_dict(b) for b in data.get("buys", [])],
            sells=[InsiderActivitySummary.from_dict(s) for s in data.get("sells", [])],
        ), data)


@dataclass
class InsiderTrade(APIModel):
    """Individual insider transaction from SEC Form 4."""

    ticker: str = ""
    companyName: str = ""
    insiderName: str = ""
    insiderTitle: str = ""
    insiderRelation: str = ""
    officer: bool = False
    director: bool = False
    tenPctOwner: bool = False
    transactionDate: str = ""
    filedDate: str = ""
    # Raw SEC Form 4 code. Only "P" and "S" are open-market trades; "F" is shares withheld
    # by the issuer to cover taxes at vest, which is a corporate mechanic rather than a
    # decision to sell. Tally discretionary buying and selling from this field.
    transactionCode: str = ""
    # "BUY" | "SELL" | "EXERCISE" | "AWARD" | "GIFT" | "OTHER". A simplification of
    # transactionCode, so code "F" arrives here as "SELL": filtering to BUY/SELL alone
    # overstates selling. Insider uses BUY/SELL, NOT the congress PURCHASE/SALE vocab.
    transactionType: str = ""
    securityTitle: str = ""
    # Set when the row was filed in a security other than the US listing `ticker` names,
    # e.g. "Common Shares (2330.TW)". None on the ordinary case. When it is set,
    # pricePerShare is None because the filed price is per foreign ordinary share.
    securityBasis: Optional[str] = None
    sharesTransacted: int = 0
    pricePerShare: Optional[float] = None
    totalValue: Optional[int] = None
    sharesOwnedAfter: Optional[int] = None
    directOwnership: bool = True
    rule10b51: bool = False
    # True when a plan bought the shares on the insider's behalf (code P).
    isPlanPurchase: Optional[bool] = None


@dataclass
class ClusterBuy(APIModel):
    """Cluster buy signal: 3+ insiders buying the same stock."""

    ticker: str = ""
    companyName: str = ""
    insiderCount: int = 0
    tradeCount: int = 0
    totalShares: int = 0
    totalValue: int = 0
    firstBuyDate: str = ""
    lastBuyDate: str = ""


# ── Politician types ────────────────────────────────────────


@dataclass
class AssetMetadata(APIModel):
    """Asset-type-specific detail on a congressional trade.

    ``None`` for plain ``Stock``/``ETF`` holdings. When present it is a
    discriminated ("oneOf") shape keyed by ``kind``. Today only options carry
    metadata: ``kind="OPTION"`` -> ``optionType`` (``"CALL"``/``"PUT"``),
    ``strikePrice`` (dollars), ``expirationDate`` (ISO ``"YYYY-MM-DD"``). Only
    the fields relevant to ``kind`` are present.
    """

    kind: Optional[str] = None  # discriminator; currently only "OPTION"
    # OPTION variant
    optionType: Optional[str] = None  # "CALL" or "PUT"
    strikePrice: Optional[float] = None  # strike in dollars
    expirationDate: Optional[str] = None  # ISO "YYYY-MM-DD"


@dataclass
class CongressTrade(APIModel):
    """Congressional STOCK Act trade disclosure."""

    politicianName: str = ""
    firstName: str = ""
    lastName: str = ""
    chamber: str = ""  # "SENATE" or "HOUSE"
    party: str = ""
    state: str = ""
    bioguideId: str = ""
    ticker: str = ""
    assetDescription: str = ""
    # "PURCHASE" | "SALE" | "EXCHANGE" | "OTHER". Congress uses PURCHASE/SALE, NOT the insider
    # endpoint's BUY/SELL vocab (a filter written for one returns zero on the other).
    transactionType: str = ""
    transactionDate: str = ""
    disclosureDate: str = ""
    amountRange: str = ""
    amountMin: int = 0
    amountMax: int = 0
    owner: str = ""
    urlSlug: str = ""
    imageUrl: Optional[str] = None
    assetType: Optional[str] = None  # "Stock", "ETF", or "Stock Option"
    # Structured asset detail (None for plain Stock/ETF). For options carries
    # optionType/strikePrice/expirationDate under kind="OPTION".
    assetMetadata: Optional[AssetMetadata] = None
    disclosureDelayDays: Optional[int] = None
    sentiSenseScore: Optional[float] = None

    @classmethod
    def from_dict(cls, data: dict) -> "CongressTrade":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        if data.get("assetMetadata"):
            kwargs["assetMetadata"] = AssetMetadata.from_dict(data["assetMetadata"])
        return _with_extra(cls(**kwargs), data)


@dataclass
class PoliticianSummary(APIModel):
    """Politician profile with trading summary statistics."""

    urlSlug: str = ""
    displayName: str = ""
    firstName: str = ""
    lastName: str = ""
    chamber: str = ""
    party: str = ""
    state: str = ""
    bioguideId: str = ""
    totalTrades: int = 0
    purchaseCount: int = 0
    saleCount: int = 0
    imageUrl: Optional[str] = None
    kbEntityId: Optional[str] = None
    latestTradeDate: Optional[str] = None
    sentiSenseScore: Optional[float] = None
    #: True for a member who has left Congress. The members roster serves only sitting
    #: members, so this reads True only on a member detail or directory response. Render
    #: the tense accordingly ("Former Senator").
    former: bool = False
    #: Year the member left Congress, e.g. ``"2021"``. None for a sitting member.
    servedUntil: Optional[str] = None


@dataclass
class PoliticianDetail(APIModel):
    """Full politician profile with recent trades and top tickers."""

    profile: Optional[PoliticianSummary] = None
    recentTrades: List[CongressTrade] = field(default_factory=list)
    topTickers: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "PoliticianDetail":
        return _with_extra(cls(
            profile=PoliticianSummary.from_dict(data["profile"]) if data.get("profile") else None,
            recentTrades=[CongressTrade.from_dict(t) for t in data.get("recentTrades", [])],
            topTickers=data.get("topTickers", []),
        ), data)


# ── Insight types ───────────────────────────────────────────


@dataclass
class InsightDocRef(APIModel):
    """Source document referenced by an insight."""

    url: str = ""
    type: str = ""  # "News", "X", "Reddit", "YouTube", etc.


@dataclass
class Insight(APIModel):
    """AI-generated trading signal."""

    insightType: str = ""
    insightText: str = ""
    confidence: float = 0.0
    urgency: str = ""  # "low", "medium", "high"
    generatedAt: int = 0
    insightId: Optional[str] = None
    category: Optional[str] = None  # "SENTIMENT", "TRENDING", "TECHNICAL", "FUNDAMENTAL", "PERSONALIZED"
    docRefs: Optional[List[InsightDocRef]] = None
    #: The ticker the insight is about. ``None`` for a market-wide insight.
    ticker: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "Insight":
        doc_refs = None
        if data.get("docRefs"):
            doc_refs = [InsightDocRef.from_dict(r) for r in data["docRefs"]]
        known = {f.name for f in dataclasses.fields(cls)}
        base = {k: v for k, v in data.items() if k in known and k != "docRefs"}
        return _with_extra(cls(**base, docRefs=doc_refs), data)


# ── Document types ──────────────────────────────────────────


@dataclass
class SentimentEntry(APIModel):
    """Per-entity sentiment classification within a document."""

    entityId: str = ""
    entityType: str = ""
    sentiment: str = ""
    ticker: Optional[str] = None
    name: Optional[str] = None


@dataclass
class Document(APIModel):
    """News or social media document with sentiment metrics."""

    id: str = ""
    url: str = ""
    source: str = ""
    published: int = 0
    averageSentiment: float = 0.0
    reliability: float = 0.0
    sourceName: Optional[str] = None
    sentiment: Optional[List[SentimentEntry]] = None

    @classmethod
    def from_dict(cls, data: dict) -> "Document":
        sentiments = None
        if data.get("sentiment"):
            sentiments = [SentimentEntry.from_dict(s) for s in data["sentiment"]]
        known = {f.name for f in dataclasses.fields(cls)}
        base = {k: v for k, v in data.items() if k in known and k != "sentiment"}
        return _with_extra(cls(**base, sentiment=sentiments), data)


@dataclass
class MatchedEntity(APIModel):
    """An entity a document search resolved to, in ``DocumentSearchResponse.matchedEntities``."""

    entityType: str = ""  # COMPANY, ETF, PERSON, PRODUCT, ...
    name: Optional[str] = None
    ticker: Optional[str] = None  # None for an entity with no listing of its own.
    urlSlug: Optional[str] = None


@dataclass
class DocumentSearchResponse(APIModel):
    """Wrapped document search response with metadata.

    ``matchedEntities`` lists the entities the query resolved to. It is set by
    ``search_documents`` and ``get_documents_by_entity``, as an empty list when nothing
    matched, and ``None`` on the other document methods.
    """

    _REMOVED = {"searchTicker": "Use 'matchedEntities', or the ticker you asked for."}

    documents: List[Document] = field(default_factory=list)
    totalCount: int = 0
    source: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    matchedEntities: Optional[List[MatchedEntity]] = None

    @classmethod
    def from_dict(cls, data: dict) -> "DocumentSearchResponse":
        matched = data.get("matchedEntities")
        return _with_extra(cls(
            documents=[Document.from_dict(d) for d in data.get("documents", [])],
            totalCount=data.get("totalCount", 0),
            source=data.get("source"),
            startDate=data.get("startDate"),
            endDate=data.get("endDate"),
            matchedEntities=None if matched is None else [MatchedEntity.from_dict(m) for m in matched],
        ), data)


@dataclass
class StoryCluster(APIModel):
    """News story cluster metadata."""

    id: str = ""
    title: str = ""
    clusterSize: int = 0
    averageSentiment: float = 0.0
    clusteredAt: int = 0  # epoch seconds when our pipeline assembled the cluster
    #: How the story was authored: ``"ORIGINAL"`` for an editorially authored
    #: SentiSense Original, ``"AI"`` for a pipeline-generated story. ``None`` only
    #: when the field is absent, which is what an older API build answers.
    storySource: Optional[str] = None
    #: True while a story is still being revised as the event develops. ``None``
    #: when the field is absent, which is what an older API build answers, so treat
    #: ``None`` as "not known" rather than as False.
    isLive: Optional[bool] = None


@dataclass
class Story(APIModel):
    """AI-curated news story with impact score and tickers."""

    _REMOVED = {"clusterId": "Use 'id'."}

    cluster: Optional[StoryCluster] = None
    #: Stable story id. Pass it to :meth:`SentiSenseClient.get_story_detail` for the
    #: full narrative.
    id: Optional[str] = None
    #: Human-formatted labels for display, e.g. ``"Apple Inc (AAPL)"``. For display
    #: only; do not parse symbols out of these. Use ``tickers`` programmatically.
    displayTickers: List[str] = field(default_factory=list)
    #: Bare ticker symbols for programmatic use, e.g. ``"AAPL"``. Use these to filter
    #: or look up stocks.
    tickers: List[str] = field(default_factory=list)
    impactScore: float = 0.0
    brokeAt: Optional[int] = None
    primaryEntityNames: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "Story":
        cluster = StoryCluster.from_dict(data["cluster"]) if data.get("cluster") else None
        known = {f.name for f in dataclasses.fields(cls)}
        base = {k: v for k, v in data.items() if k in known and k != "cluster"}
        # The story id comes from ``id``, or from the cluster summary when a response
        # has no top-level id.
        base["id"] = base.get("id") or (cluster.id if cluster else None) or None
        return _with_extra(cls(**base, cluster=cluster), data)


# ── Market types ────────────────────────────────────────────


@dataclass
class MarketSummary(APIModel):
    """AI-generated market summary."""

    #: Not populated by the API (always 0); retained so existing consumers keep working.
    totalMentions: int = 0
    #: Not populated by the API (always empty); retained so existing consumers keep working.
    topActiveStocks: List[str] = field(default_factory=list)
    lastUpdated: int = 0
    headline: Optional[str] = None
    expandedContent: Optional[str] = None
    generatedAt: Optional[int] = None


# ── Sentiment rollups ───────────────────────────────────────
#
# Market-wide news-and-social tone across the covered US stock universe, precomputed once
# a day. Reading one never recomputes it, so ``generatedAt`` is the freshness signal. The
# server omits a field it cannot fill, so each one defaults to ``None``.


@dataclass
class SentimentBreadthBucket(APIModel):
    """One day of market-wide sentiment breadth.

    Each covered stock casts one vote by its mean sentiment. The stock-weighted fields
    (``bullish``, ``neutral``, ``bearish`` and their ``Pct`` forms) count one vote per
    stock; the ``MentionPct`` fields weight the same votes by each stock's mention volume.
    When the two disagree, a few heavily covered names are carrying the tone.
    """

    date: Optional[str] = None
    """New York calendar day of this bucket, ISO date (``YYYY-MM-DD``)."""
    coveredStocks: Optional[int] = None
    """Stocks with a reading that cleared the snapshot's ``minMentions``: the breadth
    denominator."""
    totalMentions: Optional[int] = None
    """Summed mention volume across those stocks."""
    bullish: Optional[int] = None
    """Covered stocks classified bullish."""
    neutral: Optional[int] = None
    """Covered stocks classified neutral."""
    bearish: Optional[int] = None
    """Covered stocks classified bearish."""
    bullishPct: Optional[float] = None
    """Bullish share of covered stocks, in percent (``0`` to ``100``)."""
    neutralPct: Optional[float] = None
    """Neutral share of covered stocks, in percent."""
    bearishPct: Optional[float] = None
    """Bearish share of covered stocks, in percent."""
    netBreadth: Optional[float] = None
    """``bullishPct`` minus ``bearishPct``, in percentage points (``-100`` to ``100``)."""
    bullishMentionPct: Optional[float] = None
    """Bullish share of mentions rather than of stocks, in percent."""
    neutralMentionPct: Optional[float] = None
    """Neutral share of mentions, in percent."""
    bearishMentionPct: Optional[float] = None
    """Bearish share of mentions, in percent."""
    sentimentDispersion: Optional[float] = None
    """Population standard deviation of per-stock sentiment polarity (``-1`` to ``1``)
    across the covered stocks. High means stocks disagree with each other, low means one
    shared mood. ``None`` when fewer than two stocks are covered."""


@dataclass
class SentimentBreadth(APIModel):
    """Market-wide sentiment breadth, returned by ``client.get_sentiment_breadth()``.

    The daily share of the covered US stock universe leaning bullish, neutral or bearish:
    the tone analogue of an advance/decline line. ``latest`` is the newest entry of
    ``series``. Before the first pipeline run of a new snapshot, ``latest`` is ``None``
    and ``series`` is empty.
    """

    schemaVersion: Optional[str] = None
    """Snapshot schema version."""
    generatedAt: Optional[int] = None
    """When the rollup was computed, Unix epoch seconds."""
    asOf: Optional[str] = None
    """New York calendar day the snapshot represents, ISO date (``YYYY-MM-DD``)."""
    minMentions: Optional[int] = None
    """Minimum mention volume for a stock to count toward breadth."""
    latest: Optional[SentimentBreadthBucket] = None
    """Today's bucket: the newest entry of ``series``."""
    series: List[SentimentBreadthBucket] = field(default_factory=list)
    """Daily buckets, oldest to newest."""

    @classmethod
    def from_dict(cls, data: dict) -> "SentimentBreadth":
        if data is None:
            return None  # type: ignore[return-value]
        latest = data.get("latest")
        return _with_extra(cls(
            schemaVersion=data.get("schemaVersion"),
            generatedAt=data.get("generatedAt"),
            asOf=data.get("asOf"),
            minMentions=data.get("minMentions"),
            latest=SentimentBreadthBucket.from_dict(latest) if isinstance(latest, dict) else None,
            series=[SentimentBreadthBucket.from_dict(b) for b in (data.get("series") or []) if isinstance(b, dict)],
        ), data)


@dataclass
class SentimentStockRef(APIModel):
    """A member stock named on a sector row, with its own sentiment polarity."""

    ticker: Optional[str] = None
    value: Optional[float] = None
    """That stock's sentiment polarity, ``-1`` to ``1``."""


@dataclass
class SentimentSectorScoreShift(APIModel):
    """One stock's SentiSense Score shift inside its own sector, from a sector row's ``scoreShifts``.

    ``scoreChange7d`` compares two averages that end on the same day: the 7-day average
    Score minus the 30-day average Score. It is not the change since a week ago.
    """

    ticker: Optional[str] = None
    companyName: Optional[str] = None
    category: Optional[str] = None
    """``"improving"`` or ``"deteriorating"``."""
    score30d: Optional[float] = None
    """The stock's 30-day average SentiSense Score."""
    score30dLabel: Optional[str] = None
    """Band label for ``score30d``."""
    score7d: Optional[float] = None
    """The stock's 7-day average SentiSense Score."""
    score7dLabel: Optional[str] = None
    """Band label for ``score7d``."""
    scoreChange7d: Optional[float] = None
    """``score7d`` minus ``score30d``, in Score points, computed before rounding. The two averages and
    the difference are rounded independently, so the printed fields can differ by 0.0001."""
    mentions7d: Optional[int] = None
    """Mentions of the stock over the last 7 days."""


@dataclass
class SentimentSectorMostMentioned(APIModel):
    """One of a sector's most mentioned stocks, from a sector row's ``mostMentioned``.

    A mention count measures attention only and says nothing about direction.
    """

    ticker: Optional[str] = None
    companyName: Optional[str] = None
    mentions7d: Optional[int] = None
    """Mentions of the stock over the last 7 days."""
    mentionShare: Optional[float] = None
    """``mentions7d`` as a share of the sector's ``totalMentions``, from ``0`` to ``1``,
    rounded down to 4 decimals so a sector's shares never add up past ``1``."""
    score7d: Optional[float] = None
    """The stock's 7-day average SentiSense Score. Omitted when the stock has none."""
    score7dLabel: Optional[str] = None
    """Band label for ``score7d``. Omitted with it."""


@dataclass
class SentimentSector(APIModel):
    """One GICS sector's news-and-social tone, measured against the market's own tone.

    Financial news reads positive as a genre, so an absolute sector reading is bullish on
    most days; compare sectors on ``consensusVsMarket``. A negative ``consensusVsMarket``
    means the sector runs cooler than the market, not that it is bearish.
    ``consensusRatio`` and ``consensusVsMarket`` are tone ratios on their own scale, not
    SentiSense Scores, so do not read them with the Score's bands.
    """

    sector: Optional[str] = None
    """GICS level-1 display name, e.g. ``"Information Technology"``."""
    meanSentiment: Optional[float] = None
    """Mean sentiment polarity across covered member stocks, ``-1`` to ``1``."""
    label: Optional[str] = None
    """Tone label for ``meanSentiment``: ``"Bullish"``, ``"Neutral"`` or ``"Bearish"``."""
    meanScore: Optional[float] = None
    """Mean SentiSense Score across covered members: conviction-weighted, signed, with no
    fixed range."""
    scoreLabel: Optional[str] = None
    """Band label for ``meanScore``."""
    consensusRatio: Optional[float] = None
    """The sector's own directional-consensus ratio over its members' summed bullish and
    bearish mentions, between ``-1`` and ``1``."""
    consensusVsMarket: Optional[float] = None
    """``consensusRatio`` minus the snapshot's ``marketConsensusRatio``. Positive means the
    sector runs hotter than the market over the same window, negative cooler."""
    consensusLabel: Optional[str] = None
    """Band label for ``consensusVsMarket``: ``"Hotter than market"``,
    ``"In line with market"`` or ``"Cooler than market"``."""
    bullMentions: Optional[int] = None
    """Summed bullish member mentions for the window."""
    bearMentions: Optional[int] = None
    """Summed bearish member mentions for the window."""
    stockCount: Optional[int] = None
    """Member stocks that had a sentiment reading."""
    totalMentions: Optional[int] = None
    """Summed mention volume across those stocks."""
    topStock: Optional[SentimentStockRef] = None
    """The most bullish member stock."""
    bottomStock: Optional[SentimentStockRef] = None
    """The most bearish member stock."""
    scoreShifts: Optional[List[SentimentSectorScoreShift]] = None
    """The sector's own largest SentiSense Score shifts: up to 5 ``"improving"`` stocks,
    largest first, then up to 5 ``"deteriorating"``, most negative first. Only stocks that
    clear the movers board's mention floor and carry both averaged Scores appear. An empty
    list means no stock in the sector qualified that day; ``None`` means the snapshot
    predates this field."""
    mostMentioned: Optional[List[SentimentSectorMostMentioned]] = None
    """Up to 5 of the sector's most mentioned stocks over the last 7 days, most mentioned
    first. An empty list means no covered stock had a mention; ``None`` means the snapshot
    predates this field."""

    @classmethod
    def from_dict(cls, data: dict) -> "SentimentSector":
        if data is None:
            return None  # type: ignore[return-value]
        known = _declared_fields(cls)
        kwargs = {k: v for k, v in data.items() if k in known}
        for name in ("topStock", "bottomStock"):
            ref = data.get(name)
            kwargs[name] = SentimentStockRef.from_dict(ref) if isinstance(ref, dict) else None
        for name, item_type in (
            ("scoreShifts", SentimentSectorScoreShift),
            ("mostMentioned", SentimentSectorMostMentioned),
        ):
            items = data.get(name)
            kwargs[name] = (
                [item_type.from_dict(i) for i in items if isinstance(i, dict)]
                if isinstance(items, list)
                else None
            )
        return _with_extra(cls(**kwargs), data)


@dataclass
class SentimentSectors(APIModel):
    """Per-sector sentiment, returned by ``client.get_sentiment_sectors()``.

    The 11 GICS sectors compared against the covered market's own news-and-social tone.
    ``sectors`` is empty before the first pipeline run of a new snapshot.
    """

    schemaVersion: Optional[str] = None
    """Snapshot schema version."""
    generatedAt: Optional[int] = None
    """When the rollup was computed, Unix epoch seconds."""
    asOf: Optional[str] = None
    """New York calendar day the snapshot represents, ISO date (``YYYY-MM-DD``)."""
    narrative: Optional[str] = None
    """One-line summary naming the hottest and coolest sector and the covered stock count."""
    marketConsensusRatio: Optional[float] = None
    """The whole covered universe's directional-consensus ratio for the window, between
    ``-1`` and ``1``: the reference each sector's ``consensusVsMarket`` is measured against."""
    sectors: List[SentimentSector] = field(default_factory=list)
    """One row per GICS sector."""

    @classmethod
    def from_dict(cls, data: dict) -> "SentimentSectors":
        if data is None:
            return None  # type: ignore[return-value]
        known = _declared_fields(cls)
        kwargs = {k: v for k, v in data.items() if k in known and k != "sectors"}
        kwargs["sectors"] = [
            SentimentSector.from_dict(s) for s in (data.get("sectors") or []) if isinstance(s, dict)
        ]
        return _with_extra(cls(**kwargs), data)


# ── Metric slices ───────────────────────────────────────────


@dataclass
class MetricSlice(APIModel):
    """One dimension a metric can be split by, from ``client.get_metrics_slices()``."""

    metricType: Optional[str] = None
    """The metric type the slice applies to."""
    dimension: Optional[str] = None
    """The dimension key, e.g. ``"source"``: the ``dimension`` that
    ``client.get_metrics_distribution()`` takes."""
    values: List[str] = field(default_factory=list)
    """The dimension's values present in the data, in no set order."""
    displayName: Optional[str] = None
    """Human-readable dimension label."""

    @classmethod
    def from_dict(cls, data: dict) -> "MetricSlice":
        if data is None:
            return None  # type: ignore[return-value]
        known = _declared_fields(cls)
        kwargs = {k: v for k, v in data.items() if k in known and k != "values"}
        kwargs["values"] = list(data.get("values") or [])
        return _with_extra(cls(**kwargs), data)


# ── News event counts and headline scores ───────────────────
#
# Plain dictionaries at runtime: these TypedDicts name the wire keys. The envelope and
# level keys ``from`` and ``to`` are Python keywords, so those two types use the
# functional TypedDict form; read them as ``data["from"]`` and ``data["to"]``.


class EventCategory(TypedDict, total=False):
    """One entry of ``categories`` on an event-counts result.

    ``eventTypes`` are the story event types the category groups, the same values as a
    story's ``eventTypes``. Categories come in display order.
    """

    key: str
    name: str
    eventTypes: List[str]


class EventCountsDay(TypedDict, total=False):
    """One closed US Eastern day of an event-counts result, in ``days``.

    ``headlines`` counts the news headlines tagged to the entity that day (every news
    headline of the day on the market route). ``classified`` counts those the events model
    placed in a category or in no event, ``noEvent`` those that report no event, and
    ``withEvent`` is ``classified - noEvent``, the sum of ``categories``. ``categories``
    holds every category key, zero included.
    """

    date: str  # ISO calendar day, YYYY-MM-DD, US Eastern.
    headlines: int
    classified: int
    noEvent: int
    withEvent: int
    categories: Dict[str, int]


#: The dictionary in an event-counts result's ``data``, from
#: :meth:`SentiSenseClient.get_event_counts` and :meth:`SentiSenseClient.get_market_event_counts`.
#: ``from`` and ``to`` are the window's first and last closed day (ISO ``YYYY-MM-DD``); ``asOf``
#: is the newest day in ``days`` and ``None`` when none is served. ``timezone`` is
#: ``"America/New_York"``. ``coverageStart`` is the first day served when the window reaches
#: back before the day the events model began covering the entity's headlines, else ``None``.
#: ``entity`` is the identifier as sent, or ``"market"``. ``days`` are oldest first, and a day
#: not counted yet is absent.
EventCounts = TypedDict(
    "EventCounts",
    {
        "entity": str,
        "from": str,
        "to": str,
        "asOf": Optional[str],
        "timezone": str,
        "coverageStart": Optional[str],
        "categories": List[EventCategory],
        "days": List[EventCountsDay],
    },
    total=False,
)


#: One level of a headline score, lowest first: headlines scored in ``[from, to)`` on the
#: 0 to 100 scale, ``to`` ``None`` for the top level. ``strong`` says whether the level counts
#: toward the day's ``strong``.
HeadlineScoreLevel = TypedDict(
    "HeadlineScoreLevel",
    {
        "name": str,
        "from": float,
        "to": Optional[float],
        "strong": bool,
    },
    total=False,
)


class HeadlineScore(TypedDict, total=False):
    """One score definition in a headline-scores result's ``scores``.

    A headline is strong on the score when it scores ``strongFrom`` or more on the 0 to 100
    scale; ``strongLabel`` says what that means in words. ``levels`` run lowest first, and a
    headline scored below the lowest level counts in ``rated`` only.
    """

    key: str
    name: str
    strongFrom: float
    strongLabel: str
    levels: List[HeadlineScoreLevel]


class HeadlineScoreCounts(TypedDict, total=False):
    """One score on one day, in ``days[i]["scores"][key]``.

    ``rated`` counts the headlines that received the score, ``strong`` those at or above
    ``strongFrom`` (the sum of the strong levels), and ``levels`` the headlines per level,
    in the order of the score's ``levels``.
    """

    rated: int
    strong: int
    levels: List[int]


class HeadlineScoresDay(TypedDict, total=False):
    """One closed US Eastern day of a headline-scores result, in ``days``.

    ``rated`` counts the headlines the decision models scored, at most ``headlines``.
    ``strongHeadlines`` counts a headline once however many scores were strong on it, so it
    can be less than the sum of the scores' ``strong``.
    """

    date: str  # ISO calendar day, YYYY-MM-DD, US Eastern.
    headlines: int
    rated: int
    strongHeadlines: int
    scores: Dict[str, HeadlineScoreCounts]


#: The dictionary in a headline-scores result's ``data``, from
#: :meth:`SentiSenseClient.get_headline_scores` and
#: :meth:`SentiSenseClient.get_market_headline_scores`. The envelope keys are those of
#: :data:`EventCounts`; ``scores`` holds the score definitions in display order.
HeadlineScores = TypedDict(
    "HeadlineScores",
    {
        "entity": str,
        "from": str,
        "to": str,
        "asOf": Optional[str],
        "timezone": str,
        "coverageStart": Optional[str],
        "scores": List[HeadlineScore],
        "days": List[HeadlineScoresDay],
    },
    total=False,
)


# ── Institutional types ─────────────────────────────────────


@dataclass
class Quarter(APIModel):
    """Available 13F reporting quarter.

    The list from ``get_institutional_quarters()`` is newest first, so its first
    entry is usually the quarter that is still filing. Pick a quarter by its flag,
    never by position::

        filed = [q for q in quarters if not q.get("pending")]
        latest_date = filed[0]["reportDate"]
    """

    value: str = ""
    label: str = ""
    reportDate: str = ""
    pending: bool = False
    """``True`` through the effective SEC filing deadline day in New York (45 days
    after quarter end, rolled past weekends and federal holidays). Filings may still
    be arriving, so a holders or activist request for this quarter returns few rows
    or none."""
    ownershipEligible: bool = False
    """``True`` from the New York calendar day after the effective filing deadline.
    It does not certify that every institution filed."""
    ownershipEligibleAt: Optional[str] = None
    """ISO date (New York calendar day) on which the quarter becomes eligible, the
    day after the effective filing deadline."""


@dataclass
class InstitutionalFlow(APIModel):
    """Institutional flow data for a single ticker."""

    ticker: str = ""
    companyName: str = ""
    totalSharesBought: int = 0
    totalSharesSold: int = 0
    netSharesChange: int = 0
    newPositions: int = 0
    increasedPositions: int = 0
    decreasedPositions: int = 0
    soldOutPositions: int = 0
    indexFundNetChange: int = 0
    hedgeFundNetChange: int = 0
    # Net share change contributed by each remaining filer category this quarter.
    activistNetChange: int = 0
    pensionNetChange: int = 0
    bankNetChange: int = 0
    insuranceNetChange: int = 0
    mutualFundNetChange: int = 0
    sovereignWealthNetChange: int = 0
    endowmentNetChange: int = 0
    conglomerateNetChange: int = 0
    activistActivity: bool = False
    reportDate: str = ""
    # Quarterly average closing price used to weight the dollar flow. None when no
    # price is cached for this (quarter, ticker) yet.
    avgClosePrice: Optional[float] = None
    # Dollar-weighted net flow: netSharesChange × avgClosePrice. 0 when avgClosePrice
    # is missing, so clients should fall back to displaying netSharesChange.
    dollarFlowUsd: float = 0.0


@dataclass
class InstitutionalFlows(APIModel):
    """Market flows split into inflows and outflows.

    When ``report_date`` is omitted from the request, the server returns the latest
    available quarter and populates ``reportDate`` here so callers know which quarter
    they received. ``isPending`` is True for a still-open 13F filing window (within 45
    days of quarter end), where only early filers are represented; ``filerCount`` and
    ``baselineFilerCount`` then give the coverage (e.g. 578 of 8789 filers). All three
    coverage fields are None on a fully-filed quarter and on legacy responses.
    """

    inflows: List[InstitutionalFlow] = field(default_factory=list)
    outflows: List[InstitutionalFlow] = field(default_factory=list)
    reportDate: Optional[str] = None
    isPending: Optional[bool] = None
    filerCount: Optional[int] = None
    baselineFilerCount: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "InstitutionalFlows":
        return _with_extra(cls(
            inflows=[InstitutionalFlow.from_dict(f) for f in data.get("inflows", [])],
            outflows=[InstitutionalFlow.from_dict(f) for f in data.get("outflows", [])],
            reportDate=data.get("reportDate"),
            isPending=data.get("isPending"),
            filerCount=data.get("filerCount"),
            baselineFilerCount=data.get("baselineFilerCount"),
        ), data)


@dataclass
class InstitutionalBondFlow(APIModel):
    """One company's convertible bonds as institutions reported them for a 13F quarter.

    Rows are grouped by the equity ticker the bonds belong to, largest total value first.
    ``bondTickers`` is one comma-joined string on the wire, not a list.
    """

    baseTicker: Optional[str] = None
    """The equity ticker the bonds belong to, e.g. ``"ABNB"``."""
    companyName: Optional[str] = None
    positionCount: Optional[int] = None
    """Institutional positions in this company's bonds."""
    totalValue: Optional[int] = None
    """Total value of those positions, in US dollars."""
    netSharesChange: Optional[int] = None
    """Net change in the shares or units held."""
    bondTickers: Optional[str] = None
    """The bond notations held, in ONE comma-joined string rather than a list, e.g.
    ``"ABNB 0 03/15/26, ABNB 0.5 06/15/27"``. Split it yourself:
    ``[t.strip() for t in flow.bondTickers.split(",")]``."""
    hedgeFundCount: Optional[int] = None
    """Hedge funds holding these bonds."""


@dataclass
class InstitutionalOptionFlow(APIModel):
    """One ticker's call and put positions as institutions reported them for a 13F quarter.

    These are the option positions institutions disclose on their quarterly 13F filings,
    not the market's options activity: for implied volatility, put/call volume and open
    interest, use ``client.get_options_overview()`` and
    ``client.get_stock_options_summary()``. Rows come largest total option value first.
    """

    ticker: Optional[str] = None
    companyName: Optional[str] = None
    callValue: Optional[int] = None
    """Total value of the call option positions, in US dollars."""
    putValue: Optional[int] = None
    """Total value of the put option positions, in US dollars."""
    callPositions: Optional[int] = None
    """Number of call option positions."""
    putPositions: Optional[int] = None
    """Number of put option positions."""
    callNetChange: Optional[int] = None
    """Net change in call option shares."""
    putNetChange: Optional[int] = None
    """Net change in put option shares."""
    hedgeFundCount: Optional[int] = None
    """Hedge funds with options in this ticker."""


@dataclass
class HoldersHistoryQuarter(APIModel):
    """One quarter of a stock's 13F ownership history.

    ``holderCount`` and the share and value totals roll multi-filer managers up into
    one holder the same way ``get_stock_holders()`` does, so a settled quarter here
    agrees with that quarter's holders response. The flow fields repeat the
    ``get_institutional_flows()`` arithmetic for this one ticker.

    A quarter with ``status`` ``"filing"`` holds only the institutions that have
    filed so far, so its counts and totals are partial.
    """

    reportDate: str = ""
    """Quarter end, ISO date (``YYYY-MM-DD``)."""
    value: str = ""
    """Quarter id in ``YYYYQN`` form, e.g. ``"2026Q2"``."""
    label: str = ""
    """Display label, e.g. ``"Q2 2026"``."""
    status: str = ""
    """``"settled"`` once the quarter's filing deadline has passed, ``"filing"`` before."""
    pending: bool = False
    """``True`` while ``status`` is ``"filing"``; same rule as ``Quarter.pending``."""
    holderCount: int = 0
    """Institutional holders, with multi-filer managers counted once."""
    totalInstitutionalShares: int = 0
    """Shares held by all reporting institutions."""
    totalInstitutionalValue: int = 0
    """Reported value of those shares, in US dollars."""
    sharesOutstanding: Optional[int] = None
    """The share class's shares outstanding as last filed on the day the quarter
    settles (today, while it is still filing). ``None`` for ADRs and other
    unsupported security types, when no dated per-class count exists, or when
    institutions report more than 150% of it, which signals a unit mismatch."""
    institutionalOwnershipPct: Optional[float] = None
    """``totalInstitutionalShares`` as a percent of ``sharesOutstanding`` (``84.94``
    means 84.94%). Can pass 100 because lent shares are reported by both lender and
    buyer. ``None`` whenever ``sharesOutstanding`` is ``None``."""
    netSharesChange: int = 0
    """Shares bought minus shares sold over the quarter, summed across filers."""
    totalSharesBought: int = 0
    """Sum of share increases across filers that added or opened a position."""
    totalSharesSold: int = 0
    """Sum of share decreases across filers that trimmed or reported a zero position,
    as a positive number."""
    newPositions: int = 0
    """Filer positions opened this quarter."""
    increasedPositions: int = 0
    """Filer positions added to."""
    decreasedPositions: int = 0
    """Filer positions trimmed."""
    soldOutPositions: int = 0
    """Filers that reported this position at zero shares. A filer that leaves the
    position out of its filing entirely is not counted here."""
    avgClosePrice: Optional[float] = None
    """The quarter's average closing price, in US dollars. ``None`` when the quarter
    is unpriced."""
    dollarFlowUsd: Optional[float] = None
    """``netSharesChange * avgClosePrice``, in US dollars. ``None`` when
    ``avgClosePrice`` is ``None``, never a stand-in zero."""


@dataclass
class HoldersHistory(APIModel):
    """A stock's 13F ownership by quarter, newest first.

    Quarters with no holdings for the security, such as those before it listed,
    are omitted, so ``quarters`` can be shorter than the window you asked for and
    is empty for a ticker with no 13F coverage.
    """

    ticker: str = ""
    """The security answered for, in SentiSense's spelling (``BRK.B``, ``GOOG``).

    Ownership is per share class, because 13F filings report each class under its own
    CUSIP: ``GOOG`` is Alphabet's Class C and ``GOOGL`` its Class A. It can differ from
    the ticker you asked for: ``BRKB`` answers ``BRK.B``, and a recognized former ticker
    answers the company's current one. It is not the raw 13F key the filings are recorded under. Two
    classes are answered separately and must not be added together as the issuer's
    holders."""
    quarters: List[HoldersHistoryQuarter] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "HoldersHistory":
        return _with_extra(cls(
            ticker=data.get("ticker", ""),
            quarters=[HoldersHistoryQuarter.from_dict(q) for q in data.get("quarters") or []],
        ), data)


class StockHoldersResult(PreviewResult[Dict[str, Any]]):
    """The result of :meth:`~sentisense.SentiSenseClient.get_stock_holders`.

    A :class:`PreviewResult` subclass that reads like one over the holders payload, so
    ``result["holders"]``, ``result.holders`` and ``result.data`` read as before, except
    that the three attribute names below are the envelope's fields: a payload key of the
    same name is read with ``result["resolution"]``-style item access. It adds three
    fields from the response envelope that say how the ticker you passed was answered,
    each ``None`` when the response does not carry it:

    - ``requested_ticker``: the ticker as you passed it, trimmed and upper-cased.
    - ``resolution``: how it resolved. ``"exact"``: the security's own ticker.
      ``"spelling"``: a separator variant (``BRKB`` or ``BRK-B`` for ``BRK.B``).
      ``"share_class"``: a separately listed class, answered with that class's own
      roster (``GOOG``, ``BRK.A``). ``"rename"``: a former ticker, answered with the
      company's current one (``FB`` for ``META``).
    - ``stored_ticker``: the raw 13F key, the symbol this quarter's filings are recorded
      under (``BRKB``, or a renamed company's old ticker). It is not for display or
      joins: use the payload's ``ticker`` for those.
    """

    requested_ticker: Optional[str]
    resolution: Optional[str]
    stored_ticker: Optional[str]

    if not TYPE_CHECKING:
        # Defaults for an object restored without these attributes, as on PreviewResult.
        requested_ticker = None
        resolution = None
        stored_ticker = None

    def __init__(
        self,
        data: Dict[str, Any],
        is_preview: bool,
        preview_reason: Optional[str],
        total_count: Optional[int] = None,
        upgrade: Optional[dict] = None,
        sample_company: Optional[bool] = None,
        dossier_allowance: Optional[DossierAllowance] = None,
        *,
        requested_ticker: Optional[str] = None,
        resolution: Optional[str] = None,
        stored_ticker: Optional[str] = None,
        withheld_fields: Optional[List[str]] = None,
    ):
        super().__init__(
            data, is_preview, preview_reason, total_count, upgrade, sample_company,
            dossier_allowance, withheld_fields=withheld_fields,
        )
        object.__setattr__(self, "requested_ticker", requested_ticker)
        object.__setattr__(self, "resolution", resolution)
        object.__setattr__(self, "stored_ticker", stored_ticker)


@dataclass
class InstitutionPositionPoint(APIModel):
    """One filing's holding of one ticker, from an institution's history."""

    reportDate: str = ""
    """Quarter end, ISO date (``YYYY-MM-DD``)."""
    shares: int = 0
    valueUsd: int = 0
    """Position value in US dollars."""


@dataclass
class InstitutionHistoryQuarter(APIModel):
    """One filing of an institution's 13F book.

    Fields marked "AVAILABLE only" are ``None`` unless ``comparisonStatus`` is
    ``"AVAILABLE"``, meaning the filing compares with the immediately preceding
    quarter. They are absent, not zero, otherwise: a zero would claim the
    institution did not trade. The flow figures are estimates from two quarter-end
    snapshots, not reported cash flow.
    """

    reportDate: str = ""
    """Quarter end, ISO date (``YYYY-MM-DD``)."""
    value: str = ""
    """Quarter id in ``YYYYQN`` form, e.g. ``"2026Q2"``."""
    label: str = ""
    """Display label, e.g. ``"Q2 2026"``."""
    status: str = ""
    """``"settled"`` once the quarter's filing deadline has passed, ``"filing"`` before."""
    comparisonStatus: Optional[str] = None
    """``"AVAILABLE"``, or one of the other values documented for the institution detail."""
    comparisonReportDate: Optional[str] = None
    """The preceding quarter used for the comparison; ``None`` when none applies."""
    totalValueUsd: int = 0
    """Reported equity value of the filing, in US dollars."""
    positionsHeld: int = 0
    top10Pct: Optional[float] = None
    """Share of ``totalValueUsd`` in the ten largest positions, in percent."""
    newPositions: Optional[int] = None
    """AVAILABLE only. Positions opened."""
    increasedPositions: Optional[int] = None
    """AVAILABLE only. Positions added to."""
    decreasedPositions: Optional[int] = None
    """AVAILABLE only. Positions trimmed."""
    soldOutPositions: Optional[int] = None
    """AVAILABLE only. Positions exited."""
    boughtUsd: Optional[int] = None
    """AVAILABLE only. Shares added (new and increased positions) valued at this filing's prices."""
    trimmedUsd: Optional[int] = None
    """AVAILABLE only. Shares sold from positions still held, valued at this filing's prices."""
    exitedUsd: Optional[int] = None
    """AVAILABLE only. Positions exited, at the previous filing's value."""
    netFlowUsd: Optional[int] = None
    """AVAILABLE only. ``boughtUsd - trimmedUsd - exitedUsd``."""
    priceEffectUsd: Optional[int] = None
    """AVAILABLE only. The change in ``totalValueUsd`` since the previous filing minus
    ``netFlowUsd``: the remainder after trading, mostly price moves. It also absorbs
    rounding, the different price bases of exits (previous filing) and trades (this
    filing), and positions whose change could not be restated."""


@dataclass
class InstitutionHistory(APIModel):
    """An institution's 13F book filing by filing, newest first.

    ``positions`` is ``None`` unless tickers were requested. Each requested ticker
    maps to its filings newest first; a filing in which the institution did not hold
    the ticker is absent from the list.
    """

    filerCik: str = ""
    urlSlug: str = ""
    displayName: str = ""
    quarters: List[InstitutionHistoryQuarter] = field(default_factory=list)
    positions: Optional[Dict[str, List[InstitutionPositionPoint]]] = None

    @classmethod
    def from_dict(cls, data: dict) -> "InstitutionHistory":
        raw_positions = data.get("positions")
        positions = None
        if isinstance(raw_positions, dict):
            positions = {
                ticker: [InstitutionPositionPoint.from_dict(p) for p in points or []]
                for ticker, points in raw_positions.items()
            }
        return _with_extra(cls(
            filerCik=data.get("filerCik", ""),
            urlSlug=data.get("urlSlug", ""),
            displayName=data.get("displayName", ""),
            quarters=[InstitutionHistoryQuarter.from_dict(q) for q in data.get("quarters") or []],
            positions=positions,
        ), data)


# ── Options types ───────────────────────────────────────────
#
# Every reading in this family is end of day, and every percentile is measured against
# that ticker's OWN trailing history rather than against other tickers. Fields the server
# cannot compute are omitted from the JSON entirely, so each one defaults to ``None``:
# an omitted percentile means "not enough history yet", never zero.


@dataclass
class OptionsOiFollowUp(APIModel):
    """The open-interest follow-up for one contract, as carried by an aggregate's
    ``unusualOi`` list: the same fields an unusual contract carries, keyed by symbol."""

    contract: Optional[str] = None
    oiPrior: Optional[int] = None
    oiNext: Optional[int] = None
    oiChange: Optional[int] = None
    oiConfirmation: Optional[str] = None
    """``opened``, ``closed``, ``mixed``, ``pending`` or ``unmatched``."""
    oiObservedAt: Optional[int] = None
    """Open-interest observation time in UTC epoch seconds."""
    oiVintage: Optional[str] = None
    """``prior_settle``, ``settled`` or ``next_session``."""


@dataclass
class OptionsAggregate(APIModel):
    """One session's options aggregate for a ticker.

    Shared by the dossier's ``latest`` and by every element of an
    :class:`OptionsHistory` series, so a chart built off one reads the other. ``date``
    is the session the aggregate describes; on ``latest`` it is the dossier's ``asOf``.

    A session whose primary end-of-day chain arrived with a whole side missing can be
    completed from a secondary feed. Its premium figures are then valued at each
    contract's last trade of the session instead of the closing mark, unless a complete
    primary chain later replaces it.
    """

    date: Optional[str] = None
    callVol: Optional[int] = None
    """Calls traded in the session itself."""
    putVol: Optional[int] = None
    """Puts traded in the session itself."""
    callOi: Optional[int] = None
    """Call open interest going into the session, counted at the previous close."""
    putOi: Optional[int] = None
    """Put open interest going into the session, counted at the previous close."""
    pcVol: Optional[float] = None
    """Put/call volume ratio. Omitted when call volume is zero."""
    pcOi: Optional[float] = None
    """Put/call open-interest ratio of ``putOi`` to ``callOi``: open interest going into
    the session, counted at the previous close."""
    vwIv: Optional[float] = None
    """Volume-weighted implied volatility."""
    atmIv: Optional[float] = None
    """At-the-money implied volatility as a fraction, so ``0.42`` is 42%. Read on the
    listed expiry closest to 30 calendar days out, with no interpolation to a constant
    maturity."""
    skew25d: Optional[float] = None
    """``iv25p - iv25c``, a fraction on the same scale as implied volatility (``0.03`` is
    3 IV points): positive means puts are bid up relative to calls. Read on the listed
    expiry closest to 30 calendar days out, with no interpolation to a constant
    maturity."""
    atmIv60: Optional[float] = None
    """Roughly 60-day at-the-money implied volatility: the term structure."""
    atmIv90: Optional[float] = None
    """Roughly 90-day at-the-money implied volatility."""
    iv25c: Optional[float] = None
    """25-delta call implied volatility, read on the listed expiry closest to 30 calendar
    days out, with no interpolation to a constant maturity."""
    iv25p: Optional[float] = None
    """25-delta put implied volatility, read on the listed expiry closest to 30 calendar
    days out, with no interpolation to a constant maturity."""
    expectedMove1d: Optional[float] = None
    """Calibrated 90% expected move over 1 trading session, as a fraction of price,
    so ``0.0407`` is 4.07%. ``k * atmIv * sqrt(h / 252)`` with an empirical ``k``."""
    expectedMove5d: Optional[float] = None
    """The same calibrated 90% range over 5 trading sessions."""
    expectedMove20d: Optional[float] = None
    """The same calibrated 90% range over 20 trading sessions."""
    expectedMove1s1d: Optional[float] = None
    """One-sigma expected move over 1 trading session, ``atmIv * sqrt(h / 252)``:
    the industry convention, with no calibration applied."""
    expectedMove1s5d: Optional[float] = None
    """One-sigma expected move over 5 trading sessions."""
    expectedMove1s20d: Optional[float] = None
    """One-sigma expected move over 20 trading sessions."""
    netDelta: Optional[float] = None
    notionalVol: Optional[float] = None
    """Estimated premium activity this session in USD: volume times the closing mark
    times 100, summed across the chain. A mark-based valuation, not observed execution
    spending; a session completed from a secondary feed is valued at each contract's
    last trade instead."""
    contracts: Optional[int] = None
    maxUnusualPremium: Optional[float] = None
    """Largest unusual-contract premium this session in USD; zero when none qualified.
    Valued at the closing mark, an estimate rather than money paid; a session completed
    from a secondary feed is valued at each contract's last trade instead."""
    maxUnusualPremiumEx0dte: Optional[float] = None
    """Premium of the session's highlight contract: the largest qualifying premium with
    an expiry at least one day after the session. Zero when the session was evaluated and
    none qualified; ``None`` on sessions recorded before this rule existed."""
    unusualOi: Optional[List[OptionsOiFollowUp]] = None
    """Open-interest follow-up for the session's unusual contracts, plus its highlight
    contract when that is not one of them. ``None`` until the follow-up has been read."""

    @classmethod
    def from_dict(cls, data: dict) -> "OptionsAggregate":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known and k != "unusualOi"}
        if data.get("unusualOi") is not None:
            kwargs["unusualOi"] = [OptionsOiFollowUp.from_dict(u) for u in data["unusualOi"]]
        return _with_extra(cls(**kwargs), data)


@dataclass
class OptionsContext(APIModel):
    """Percentiles of an :class:`OptionsAggregate`, against the ticker's own history.

    A percentile whose trailing window holds too few observations is omitted while the
    baseline builds, which is why a covered ticker can answer with readings and no
    percentiles at all.
    """

    pcVolPctl1y: Optional[float] = None
    pcVolPctl5y: Optional[float] = None
    pcOiPctl1y: Optional[float] = None
    ivRank1y: Optional[float] = None
    """Where today's at-the-money implied volatility sits in its own trailing year, 0-100."""
    skewPctl1y: Optional[float] = None
    unusualPremiumPctl1y: Optional[float] = None
    """Percentile of the session's largest unusual premium in the trailing year, 0-100."""
    observations1y: Optional[int] = None


@dataclass
class OptionsWall(APIModel):
    """One open-interest concentration at a strike."""

    strike: Optional[float] = None
    oi: Optional[int] = None


@dataclass
class OptionsOiWalls(APIModel):
    """Open-interest wall structure for the dossier's expiry, up to three walls a side."""

    expiry: Optional[str] = None
    maxPain: Optional[float] = None
    callWalls: List[OptionsWall] = field(default_factory=list)
    putWalls: List[OptionsWall] = field(default_factory=list)
    totalCallOi: Optional[int] = None
    """Call open interest summed across every strike of the expiry, when present.
    ``None`` on snapshots built before the field existed."""
    totalPutOi: Optional[int] = None
    """Put open interest summed across every strike of the expiry, when present.
    ``None`` on snapshots built before the field existed."""
    maxPainCallOi: Optional[int] = None
    """Call open interest at the ``maxPain`` strike, when present, even when that
    strike is not one of the walls. ``0`` when no calls are open there; ``None`` on
    snapshots built before the field existed."""
    maxPainPutOi: Optional[int] = None
    """Put open interest at the ``maxPain`` strike, when present, even when that
    strike is not one of the walls. ``0`` when no puts are open there; ``None`` on
    snapshots built before the field existed."""

    @classmethod
    def from_dict(cls, data: dict) -> "OptionsOiWalls":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            expiry=data.get("expiry"),
            maxPain=data.get("maxPain"),
            callWalls=[OptionsWall.from_dict(w) for w in (data.get("callWalls") or [])],
            putWalls=[OptionsWall.from_dict(w) for w in (data.get("putWalls") or [])],
            totalCallOi=data.get("totalCallOi"),
            totalPutOi=data.get("totalPutOi"),
            maxPainCallOi=data.get("maxPainCallOi"),
            maxPainPutOi=data.get("maxPainPutOi"),
        ), data)


@dataclass
class OptionsUnusualContract(APIModel):
    """A contract whose session volume far exceeds its open interest: fresh positioning."""

    contract: Optional[str] = None
    """Exchange-style option symbol, e.g. ``"NVDA260821C00200000"``."""
    type: Optional[str] = None
    """Side of the contract. Arrives lower case, so compare case-insensitively."""
    strike: Optional[float] = None
    expiry: Optional[str] = None
    dte: Optional[int] = None
    """Days to expiry."""
    volume: Optional[int] = None
    oi: Optional[int] = None
    volOiRatio: Optional[float] = None
    premium: Optional[float] = None
    """Estimated premium in USD: volume times the closing mark times 100, an estimate at
    the mark rather than money paid. A session completed from a secondary feed is valued
    at the contract's last trade instead."""
    oiPrior: Optional[int] = None
    oiNext: Optional[int] = None
    oiChange: Optional[int] = None
    oiConfirmation: Optional[str] = None
    """``opened``, ``closed``, ``mixed``, ``pending`` or ``unmatched``."""
    oiObservedAt: Optional[int] = None
    """Open-interest observation time in UTC epoch seconds."""
    oiVintage: Optional[str] = None
    """``prior_settle``, ``settled`` or ``next_session``."""


@dataclass
class OptionsIntradayFlow(APIModel):
    """A ticker's row on today's intraday options board, reduced to counts and the
    board's own clock. It carries no contract symbol, strike, price or premium.

    The board is rebuilt every 15 minutes during the session from 15-minute delayed
    chains; the contract-level board itself is in the SentiSense app, not the API.
    """

    unusualCount: Optional[int] = None
    """Contracts on the ticker's row passing the unusual rule so far this session, up to 5."""
    firstSeenEt: Optional[str] = None
    """Earliest board cycle that flagged one of them, ``"HH:mm ET"``. ``None`` when none."""
    firstSeenAt: Optional[int] = None
    """``firstSeenEt`` as Unix epoch seconds."""
    flowPctl1y: Optional[float] = None
    """Percentile (0-100) of the ticker's intraday highlight contract against its own
    history. Present only for highlighted tickers, and ``None`` while that history holds
    fewer than 60 sessions."""
    asOfEt: Optional[str] = None
    """The board's snapshot time, ``"HH:mm ET"``."""
    asOf: Optional[int] = None
    """The same instant as Unix epoch seconds. Unlike the dossier's own ``asOf``, which is
    an ISO date, this one is a timestamp."""
    live: Optional[bool] = None
    """``True`` while the board updates during the session, ``False`` once it has stopped."""
    delayMinutes: Optional[int] = None
    """How far the board's chain data trails the market, in minutes."""


@dataclass
class OptionsIntradayBoardCapability(APIModel):
    """Where the intraday options board lives and who can open it. Describes the board,
    not the data: ``apiData`` is ``False`` because its rows are app-only."""

    available: Optional[bool] = None
    """``True`` when the app offers the board."""
    access: Optional[str] = None
    """Who can open the board in the app: ``"signed_in_pro"`` (any signed-in PRO account)
    or ``"power_user"`` (an early-access group). Compare as a string; new values may appear."""
    apiData: Optional[bool] = None
    """``False``: the board's rows are app-only, and the API serves only the derived fields."""
    delayMinutes: Optional[int] = None
    """The board's data delay, in minutes."""
    url: Optional[str] = None
    """The Options page in the app."""


@dataclass
class OptionsCapabilities(APIModel):
    """Product capabilities that ride the options responses."""

    intradayBoard: Optional[OptionsIntradayBoardCapability] = None

    @classmethod
    def from_dict(cls, data: dict) -> "OptionsCapabilities":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            intradayBoard=OptionsIntradayBoardCapability.from_dict(data.get("intradayBoard")),
        ), data)


@dataclass
class OptionsSummary(APIModel):
    """The end-of-day options dossier for one stock or ETF.

    ``asOf`` is the latest completed session and the data refreshes the following
    morning, so this is positioning rather than a quote feed. The exception is the
    intraday session fields (``intradayFlow``, ``largePrintCount``, ``largestPrintPctl``
    and ``capabilities``), which are the same on every tier, previews included, and are
    ``None`` when their source is absent: ``intradayFlow`` before the day's first board
    or when the ticker has no row on it.

    A free key that has spent its monthly dossier allowance receives the headline
    preview instead: ``asOf``, ``sentiment`` and the six flat readings ``ivRank1y``,
    ``atmIv``, ``expectedMove1d``, ``pcVol``, ``pcVolPctl1y`` and ``maxPain``, with
    ``latest``, ``context`` and ``oiWalls`` left ``None`` and ``unusual`` empty.
    """

    asOf: Optional[str] = None
    sentiment: Optional[float] = None
    """Positioning lean for the session, roughly -1 to 1, negative for put-heavy."""
    latest: Optional[OptionsAggregate] = None
    context: Optional[OptionsContext] = None
    oiWalls: Optional[OptionsOiWalls] = None
    unusual: List[OptionsUnusualContract] = field(default_factory=list)
    """Top contracts by premium."""
    intradayFlow: Optional[OptionsIntradayFlow] = None
    """The ticker's row on today's intraday board."""
    largePrintCount: Optional[int] = None
    """Large prints for the ticker (one contract's fills clustered into a single order
    after the close) in the latest published prints session, up to 25; ``0`` when it has
    none."""
    largestPrintPctl: Optional[float] = None
    """Highest percentile (0-100) among those prints, each print's premium against the
    ticker's own trailing prints. ``None`` when none is scored."""
    capabilities: Optional[OptionsCapabilities] = None
    """Where the intraday board lives and who can open it."""
    listingStatus: Optional[str] = None
    """DELISTED marks a frozen last dossier; absent for listed or pending symbols."""
    delistedDate: Optional[str] = None
    """ISO day (YYYY-MM-DD) trading stopped; absent when the date is unknown."""
    # Headline preview. Once a free key has spent its monthly dossier allowance the
    # summary answers with a preview whose readings sit directly on the payload, with no
    # ``latest``, ``context`` or ``oiWalls`` wrapper. These six fields carry that cut; on
    # a full dossier they stay ``None`` and the same readings live in the nested objects.
    ivRank1y: Optional[float] = None
    """Headline preview only: ``context.ivRank1y`` on a full dossier."""
    atmIv: Optional[float] = None
    """Headline preview only: ``latest.atmIv`` on a full dossier."""
    expectedMove1d: Optional[float] = None
    """Headline preview only: ``latest.expectedMove1d`` on a full dossier."""
    pcVol: Optional[float] = None
    """Headline preview only: ``latest.pcVol`` on a full dossier."""
    pcVolPctl1y: Optional[float] = None
    """Headline preview only: ``context.pcVolPctl1y`` on a full dossier."""
    maxPain: Optional[float] = None
    """Headline preview only: ``oiWalls.maxPain`` on a full dossier."""

    @classmethod
    def from_dict(cls, data: dict) -> "OptionsSummary":
        if data is None:
            return None  # type: ignore[return-value]
        # `is not None`, never truthiness: a ticker whose baseline is still building sends
        # `context: {}`, an empty-but-present object. Treated as falsy that becomes a None
        # context, which reads as "the server said nothing about percentiles" when it in
        # fact said "there are none yet". Same for the other nested objects.
        return _with_extra(cls(
            asOf=data.get("asOf"),
            sentiment=data.get("sentiment"),
            latest=(
                OptionsAggregate.from_dict(data["latest"])
                if data.get("latest") is not None
                else None
            ),
            context=(
                OptionsContext.from_dict(data["context"])
                if data.get("context") is not None
                else None
            ),
            oiWalls=(
                OptionsOiWalls.from_dict(data["oiWalls"])
                if data.get("oiWalls") is not None
                else None
            ),
            unusual=[OptionsUnusualContract.from_dict(u) for u in (data.get("unusual") or [])],
            intradayFlow=(
                OptionsIntradayFlow.from_dict(data["intradayFlow"])
                if data.get("intradayFlow") is not None
                else None
            ),
            largePrintCount=data.get("largePrintCount"),
            largestPrintPctl=data.get("largestPrintPctl"),
            capabilities=(
                OptionsCapabilities.from_dict(data["capabilities"])
                if data.get("capabilities") is not None
                else None
            ),
            listingStatus=data.get("listingStatus"),
            delistedDate=data.get("delistedDate"),
            ivRank1y=data.get("ivRank1y"),
            atmIv=data.get("atmIv"),
            expectedMove1d=data.get("expectedMove1d"),
            pcVol=data.get("pcVol"),
            pcVolPctl1y=data.get("pcVolPctl1y"),
            maxPain=data.get("maxPain"),
        ), data)


@dataclass
class OptionsHistory(APIModel):
    """The daily options aggregates for one ticker as a time series, oldest first.

    Unlike the dossier, this never reports no coverage with a null payload: an uncovered
    ticker, an unknown symbol and a covered ticker with nothing stored yet all answer with
    this object and an empty ``series``, so check the list rather than the payload.

    ``window`` echoes what the server actually served, which need not be what was asked
    for: an unrecognised value clamps to ``"1y"``, and a free key is held at ``"1y"``
    whatever it requests, except on a sample company.
    """

    ticker: Optional[str] = None
    window: Optional[str] = None
    series: List[OptionsAggregate] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "OptionsHistory":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            ticker=data.get("ticker"),
            window=data.get("window"),
            series=[OptionsAggregate.from_dict(s) for s in (data.get("series") or [])],
        ), data)


@dataclass
class OptionsOverviewRow(APIModel):
    """One ticker's row on the market-wide options radar.

    A row whose baseline is still building carries its raw readings with the percentiles
    and ``interestScore`` omitted, so missing scores mean "not enough history yet".
    """

    ticker: Optional[str] = None
    name: Optional[str] = None
    """Company name, or the fund name on an ETF row. Omitted when unmapped."""
    sector: Optional[str] = None
    """Sector on a stock row. On an ETF row this carries the fund's asset class
    (``"Equity"``, ``"Bond"``, ``"Commodity"``, ...) rather than a sector, so the two
    boards' values must not feed one sector breakdown."""
    asOf: Optional[str] = None
    sentiment: Optional[float] = None
    """Options-implied positioning lean, roughly -1 to 1, negative for put-heavy."""
    interestScore: Optional[float] = None
    """Composite 0-100 blend of how extreme this row's readings are."""
    pcVol: Optional[float] = None
    pcVolPctl1y: Optional[float] = None
    atmIv: Optional[float] = None
    """At-the-money implied volatility as a fraction (``0.42`` is 42%), read on the listed
    expiry closest to 30 calendar days out, with no interpolation to a constant maturity."""
    ivRank1y: Optional[float] = None
    skew25d: Optional[float] = None
    """25-delta skew, ``iv25p - iv25c``, a fraction on the same scale as implied volatility
    (``0.03`` is 3 IV points). Read on the listed expiry closest to 30 calendar days out,
    with no interpolation to a constant maturity."""
    skewPctl1y: Optional[float] = None
    notionalVol: Optional[float] = None
    """Estimated premium activity this session in USD: volume times the closing mark
    times 100, summed. A mark-based valuation, not observed execution spending; a session
    completed from a secondary feed is valued at each contract's last trade instead."""
    ivMove20: Optional[float] = None
    """Signed change of ``atmIv`` against its ~20-session mean. Rank by absolute value."""
    expectedMove1d: Optional[float] = None
    """Calibrated 90% expected move over 1 trading session, as a fraction of price."""
    expectedMove5d: Optional[float] = None
    """The same calibrated 90% range over 5 trading sessions."""
    expectedMove20d: Optional[float] = None
    """The same calibrated 90% range over 20 trading sessions."""
    expectedMove1s1d: Optional[float] = None
    """One-sigma expected move over 1 trading session: the industry convention."""
    expectedMove1s5d: Optional[float] = None
    """One-sigma expected move over 5 trading sessions."""
    expectedMove1s20d: Optional[float] = None
    """One-sigma expected move over 20 trading sessions."""
    observations1y: Optional[int] = None
    unusualCount: Optional[int] = None
    maxVolOiRatio: Optional[float] = None
    maxUnusualPremium: Optional[float] = None
    """Largest premium (USD) among the row's unusual contracts, valued at the closing
    mark rather than money paid; a session completed from a secondary feed is valued at
    each contract's last trade instead."""
    wallSide: Optional[str] = None
    """Side of the single heaviest open-interest wall, ``"call"`` or ``"put"``."""
    wallStrike: Optional[float] = None
    wallShare: Optional[float] = None
    """That wall's share of its own side's open interest, 0 to 1."""


@dataclass
class OptionsHighlight(APIModel):
    """One ticker's highest-premium unusual contract in the completed session."""

    ticker: Optional[str] = None
    contract: Optional[str] = None
    type: Optional[str] = None
    strike: Optional[float] = None
    expiry: Optional[str] = None
    dte: Optional[int] = None
    volume: Optional[int] = None
    oi: Optional[int] = None
    volOiRatio: Optional[float] = None
    premium: Optional[float] = None
    """Estimated premium in USD: volume times the closing mark times 100, an estimate at
    the mark rather than money paid. A session completed from a secondary feed is valued
    at the contract's last trade instead."""
    premiumPctl1y: Optional[float] = None
    """Percentile against this ticker's trailing-year largest daily unusual premiums."""
    oiPrior: Optional[int] = None
    oiNext: Optional[int] = None
    oiChange: Optional[int] = None
    oiConfirmation: Optional[str] = None
    oiObservedAt: Optional[int] = None
    """Open-interest observation time in UTC epoch seconds."""
    oiVintage: Optional[str] = None
    asOf: Optional[str] = None
    publishedAt: Optional[str] = None
    """UTC ISO timestamp when the build published this highlight."""
    session: Optional[str] = None
    """``completed`` for an end-of-day session."""


@dataclass
class OptionsOverview(APIModel):
    """The market-wide options radar: two separately-ranked boards plus their aggregates.

    ``rows`` is the covered stock universe and ``etfRows`` is the covered ETF universe,
    each already sorted by ``interestScore`` descending with unscored building-baseline
    rows last. Do not concatenate them. Every reading behind a row's score is a percentile
    of that ticker's own past, so an ETF's 90th percentile and a stock's 90th percentile
    are measured against different histories and a combined ranking means nothing.

    The aggregates split the same way: ``medianIvRank``, ``marketPcVol``, ``extremeCount``
    and ``coverageCount`` describe the stock board alone, and the ``etf``-prefixed fields
    describe the ETF board. A free key receives the top 25 rows and the top 3 session
    highlights of each board, plus every aggregate for both; ``etfTotalCount`` then
    reports the full ETF board the way the envelope's ``total_count`` reports the full
    stock board.

    ``intradayActiveCount``, ``intradayRanking`` and ``capabilities`` summarize today's
    intraday board across stocks, dated by ``intradayAsOf`` (epoch seconds) and
    ``intradayAsOfEt``. They are the same on every tier and are ``None`` before the day's
    first board.
    """

    asOf: Optional[str] = None
    medianIvRank: Optional[float] = None
    marketPcVol: Optional[float] = None
    extremeCount: Optional[int] = None
    coverageCount: Optional[int] = None
    rows: List[OptionsOverviewRow] = field(default_factory=list)
    etfRows: List[OptionsOverviewRow] = field(default_factory=list)
    highlights: List[OptionsHighlight] = field(default_factory=list)
    etfHighlights: List[OptionsHighlight] = field(default_factory=list)
    etfMedianIvRank: Optional[float] = None
    etfMarketPcVol: Optional[float] = None
    etfExtremeCount: Optional[int] = None
    etfCoverageCount: Optional[int] = None
    etfTotalCount: Optional[int] = None
    builtAt: Optional[int] = None
    """When this board was built, Unix epoch seconds (UTC). Pair it with ``asOf``."""
    highlightPolicy: Optional[str] = None
    """The rule the stock ``highlights`` were chosen by, ``"ex0dte-v1"``. ``None`` when
    that list was built before the rule existed."""
    etfHighlightPolicy: Optional[str] = None
    """The same for ``etfHighlights``."""
    intradayActiveCount: Optional[int] = None
    """Stocks on today's intraday board with at least one unusual contract so far.
    Stock board only."""
    intradayRanking: Optional[List[str]] = None
    """Up to 25 of those tickers, most unusual for their own history first."""
    intradayAsOf: Optional[int] = None
    """Snapshot time of the intraday board ``intradayActiveCount`` and
    ``intradayRanking`` were read from, Unix epoch seconds. ``None`` with them."""
    intradayAsOfEt: Optional[str] = None
    """The same moment as ``"HH:mm ET"``. ``None`` with them."""
    capabilities: Optional[OptionsCapabilities] = None
    """Where the intraday board lives and who can open it."""

    @classmethod
    def from_dict(cls, data: dict) -> "OptionsOverview":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        nested = ("rows", "etfRows", "highlights", "etfHighlights", "capabilities",
                  "intradayRanking")
        kwargs = {k: v for k, v in data.items() if k in known and k not in nested}
        if data.get("intradayRanking") is not None:
            kwargs["intradayRanking"] = list(data["intradayRanking"])
        if data.get("capabilities") is not None:
            kwargs["capabilities"] = OptionsCapabilities.from_dict(data["capabilities"])
        kwargs["rows"] = [OptionsOverviewRow.from_dict(r) for r in (data.get("rows") or [])]
        kwargs["etfRows"] = [
            OptionsOverviewRow.from_dict(r) for r in (data.get("etfRows") or [])
        ]
        kwargs["highlights"] = [
            OptionsHighlight.from_dict(h) for h in (data.get("highlights") or [])
        ]
        kwargs["etfHighlights"] = [
            OptionsHighlight.from_dict(h) for h in (data.get("etfHighlights") or [])
        ]
        return _with_extra(cls(**kwargs), data)


@dataclass
class OptionsIntradayPoint(APIModel):
    """One ticker's numbers at one cycle of the intraday options board.

    Counts, a ratio, a percentile and a ticker-level implied volatility, as the board
    showed them at ``asOf``. It carries no contract symbol, strike, price, premium, open
    interest or print size. Readings the server cannot compute are omitted and parse as
    ``None``, never zero.
    """

    cycle: Optional[int] = None
    """The board's cycle number within the session, starting at 1."""
    asOf: Optional[int] = None
    """The cycle's snapshot time, Unix epoch seconds."""
    asOfEt: Optional[str] = None
    """The same moment as ``"HH:mm ET"``."""
    callVol: Optional[int] = None
    """Calls traded so far this session, across the chain."""
    putVol: Optional[int] = None
    """Puts traded so far this session."""
    pcVol: Optional[float] = None
    """``putVol / callVol``. ``None`` when ``callVol`` is 0."""
    unusualCount: Optional[int] = None
    """Contracts passing the unusual rule so far this session, up to 5: the same count as
    ``intradayFlow.unusualCount`` on the dossier."""
    maxPremiumPctl1y: Optional[float] = None
    """Percentile (0-100) of the ticker's largest qualifying unusual contract so far this
    session (same-day expiries excluded) against its own trailing year. ``None`` when
    nothing qualifies, and while that history holds fewer than 60 sessions."""
    atmIv: Optional[float] = None
    """At-the-money implied volatility as a fraction (``0.42`` is 42%), read on the listed
    expiry closest to 30 calendar days out. Its rule is related to the end-of-day
    ``atmIv``'s but not identical, so the two can differ on the same chain. ``None`` when
    unavailable, for example when that expiry has no usable contract."""


@dataclass
class OptionsIntradayHistory(APIModel):
    """One ticker's intraday options series for one session, oldest cycle first.

    The board is rebuilt every 15 minutes from 15-minute delayed chains, from 09:45 to
    16:15 ET, so a full session holds 27 cycles. ``cycles`` counts the session's stored
    cycles. A ticker has a point only on the cycles where it was on the board, so
    ``series`` can be shorter than ``cycles``, and the gaps show in each point's
    ``cycle`` and ``asOf``.

    No data is an empty ``series``, not a ``None`` payload: a weekend, a holiday, a
    session before the history was kept, a ticker outside the board and an unknown symbol
    all answer with this object and nothing in ``series``.
    """

    ticker: Optional[str] = None
    """Canonical ticker."""
    session: Optional[str] = None
    """The trading session served, ISO date (Eastern)."""
    live: Optional[bool] = None
    """``True`` while that session's board is still updating (today, before the close);
    ``False`` for a completed or past session."""
    delayMinutes: Optional[int] = None
    """How far the chain data behind each point trails the market, in minutes."""
    cycles: Optional[int] = None
    """Number of stored cycles in the session. ``series`` has fewer points when the
    ticker was not on the intraday board for some of them."""
    missingCycles: Optional[List[int]] = None
    """Cycle numbers of the session with no stored history, ascending: a cycle that
    published no board, or one whose history was lost. This ticker's numbers at those
    cycles are unknown, not zero. A gap seen right after a cycle publishes can clear on
    a later read. ``None`` when there are none."""
    series: List[OptionsIntradayPoint] = field(default_factory=list)
    """One point per stored cycle that carried this ticker, oldest first."""

    @classmethod
    def from_dict(cls, data: dict) -> "OptionsIntradayHistory":
        if data is None:
            return None  # type: ignore[return-value]
        missing = data.get("missingCycles")
        return _with_extra(cls(
            ticker=data.get("ticker"),
            session=data.get("session"),
            live=data.get("live"),
            delayMinutes=data.get("delayMinutes"),
            cycles=data.get("cycles"),
            missingCycles=list(missing) if missing is not None else None,
            series=[
                OptionsIntradayPoint.from_dict(p)
                for p in (data.get("series") or [])
                if p is not None
            ],
        ), data)


# ── SentiSense Rating types ─────────────────────────────────
#
# The SentiSense Rating is an informational, relative rank: it places a stock against the
# other stocks rated on the same day, across seven dimensions. It is a research signal, not a
# recommendation, and it carries no directive meaning about any security. Methodology:
# https://sentisense.ai/methodology/#sentisense-rating


@dataclass
class RatingSubLeg(APIModel):
    """One constituent leg behind a dimension's percentile.

    Only the smart-money dimension carries legs today; every other dimension omits the
    field entirely, so an empty list means "this dimension has no legs", never "the legs
    were all zero".
    """

    key: Optional[str] = None
    """Stable snake_case identifier, e.g. ``"inst_13f"``."""
    label: Optional[str] = None
    raw: Optional[float] = None
    """The leg's natural-scale reading. ``None`` when the leg had no data."""
    unit: Optional[str] = None
    """``"%"`` for a percentage, ``"ratio"`` for a scale-free balance."""


@dataclass
class RatingDimension(APIModel):
    """One of the seven dimensions the composite is blended from.

    **All seven always arrive, in a fixed order, whether or not they had data.** An absent
    dimension is a full row with ``present`` false and ``percentile`` ``None``; the server
    never drops it, precisely so a client cannot mistake a gap for a rating built on fewer
    dimensions. Read ``present`` before reading ``percentile``, and never substitute zero for
    a ``None``: zero is the bottom of the cross-section, absence is not a position on it.
    """

    key: Optional[str] = None
    """Stable snake_case identifier: ``crowd``, ``smart_money``, ``options``,
    ``analysts``, ``fundamentals``, ``earnings`` or ``technicals``.

    ``technicals`` reads where the price sits versus its own history: its distance from
    its 200-day and 50-day averages, its twelve-month path, and how calm or violent its
    recent sessions have been, with calmer ranking higher. Its ``raw`` is the distance
    from the 200-day average in percent. It describes the current trend state and
    forecasts nothing."""
    label: Optional[str] = None
    """Display label, owned by the API so every surface agrees on the wording."""
    percentile: Optional[float] = None
    """The dimension's cross-sectional rank, 0 to 100. ``None`` when absent."""
    raw: Optional[float] = None
    """The natural-scale reading behind the percentile, when the dimension has one."""
    rawLabel: Optional[str] = None
    """What ``raw`` means and in what unit, e.g. ``"Operating margin, percent"``."""
    present: bool = False
    """Whether this dimension had data for this stock."""
    subLegs: List[RatingSubLeg] = field(default_factory=list)
    """Constituent legs, currently smart-money only. Empty for every other dimension."""

    @classmethod
    def from_dict(cls, data: dict) -> "RatingDimension":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known and k != "subLegs"}
        kwargs["subLegs"] = [RatingSubLeg.from_dict(s) for s in (data.get("subLegs") or [])]
        return _with_extra(cls(**kwargs), data)


@dataclass
class RatingFlag(APIModel):
    """One anomaly flag evaluated alongside the rating.

    Flags are informational and never move the composite. A flag the run could not
    evaluate is absent from the list rather than reported inactive.
    """

    key: Optional[str] = None
    """Stable snake_case identifier, e.g. ``"unusual_options_flow"``."""
    label: Optional[str] = None
    active: bool = False


@dataclass
class RiskAdjustment(APIModel):
    """One graded deduction applied to a rated stock's score.

    Each condition is graded rather than binary, so ``points`` is the share of the
    12-point maximum this one actually cost. The list carries only the conditions that
    were active, and ``penaltyPoints`` is the sum of these.
    """

    condition: Optional[str] = None
    """Which condition, by the same stable key ``riskConditions`` reports."""
    points: Optional[float] = None
    """Points deducted, to one decimal, up to 12 for a single condition."""


@dataclass
class StockRating(APIModel):
    """The SentiSense Rating for one stock: where it ranks against the day's rated set.

    **One model, two shapes, and ``rated`` is the field to branch on.** A rated stock
    carries ``score``, ``letter``, ``percentile``, ``composite``, ``ratedCount`` and
    ``methodologyVersion``; an unrated one carries ``reason``, ``dimensionsPresent`` and
    ``presentDimensions`` instead, and leaves the first group ``None``. ``dimensions``,
    ``flags``, ``asOf`` and ``disclaimer`` arrive either way, so a card can render the
    composition of a stock that has no grade.

    **Three numbers on a rated stock, answering different questions.** ``percentile`` is
    the rank of the blended signals against the day's rated set. ``score`` is
    ``percentile - sum(a.points for a in riskAdjustments)``, floored at 10 when fewer
    than five dimensions are available and at 0 otherwise, and it is the number
    ``letter`` is the band of. ``bucketLetter`` is the band the percentile alone would
    fall in, so comparing the two letters shows what the conditions cost;
    ``riskAdjustments`` itemises that cost and ``penaltyPoints`` totals it. All five are
    absent on a response served before they shipped, which is why they are optional
    here.

    The rating is a *relative* research signal, informational and educational only. It
    ranks a stock against the others rated that day; it is not financial, investment or
    trading advice and it is not a recommendation about any security. Carry
    ``disclaimer`` wherever you display a grade. Methodology:
    https://sentisense.ai/methodology/#sentisense-rating

    For the daily history of ``score``, ask the metrics time series for the
    ``"sentisense_rating"`` metric with this ``kbEntityId`` or the ticker; see
    :meth:`~sentisense.client.SentiSenseClient.get_metrics`.
    """

    _REMOVED = {"betaNotice": "Nothing replaces it: it was always empty."}

    ticker: Optional[str] = None
    kbEntityId: Optional[str] = None
    """The stock's ontology id, e.g. ``"kb-company-1"``. Addresses the metrics
    time series without a second lookup."""
    rated: bool = False
    """Whether a grade exists for this stock on ``asOf``. Branch on this."""
    score: Optional[float] = None
    """The headline number, 0 to 100 with one decimal, and the number ``letter`` is the
    band of. ``score = percentile - sum(a.points for a in riskAdjustments)``, floored at
    10 when fewer than five dimensions are available and at 0 otherwise. ``None`` when
    not rated, and also on a response served before this field shipped."""
    letter: Optional[str] = None
    """``"A"``, ``"B"``, ``"C"``, ``"D"`` or ``"F"``: the band ``score`` falls in, at
    edges 90, 70, 30 and 10. ``None`` when not rated. Served as stored, so read it rather
    than deriving your own edges."""
    bucketLetter: Optional[str] = None
    """The band ``percentile`` alone would fall in, so a difference from ``letter`` is
    exactly what the risk conditions cost. ``None`` when not rated, and also on a
    response served before this field shipped."""
    percentile: Optional[float] = None
    """Rank of ``composite`` among the day's rated stocks, 0 to 100. ``None`` when not
    rated. This stays the true rank of the blended signals: the risk conditions are
    subtracted from ``score``, never from here."""
    composite: Optional[float] = None
    """The weighted blend before ranking, in [-1, +1]. ``None`` when not rated."""
    riskConditions: List[str] = field(default_factory=list)
    """Which risk conditions were active, by stable snake_case key. The vocabulary is
    ``thin_coverage``, ``weak_dimension``, ``unprofitable``, ``no_fundamentals``,
    ``high_leverage``, ``unseasoned_listing``, ``small_market_cap``,
    ``thin_liquidity``, ``extended_price``, ``insider_selling`` and
    ``institutional_outflow``. Empty when none were active, and also on a response
    served before this field shipped."""
    riskAdjustments: List[RiskAdjustment] = field(default_factory=list)
    """The same conditions with the points each one actually cost, since a condition is
    graded rather than binary and can cost anything up to 12. Empty when none were
    active, and also on a response served before this field shipped."""
    penaltyPoints: Optional[float] = None
    """The sum of ``riskAdjustments`` points, to one decimal: how far ``score`` sits
    below ``percentile`` before the floor applies. ``None`` when not rated, and also on a
    response served before this field shipped."""
    ratedCount: Optional[int] = None
    """How many stocks were rated that day: the rank's denominator."""
    asOf: Optional[str] = None
    """The New York calendar day this answer describes, ``"YYYY-MM-DD"``."""
    methodologyVersion: Optional[str] = None
    """The weights and floors in force when the row was written, e.g.
    ``"2026.09-v1"``. ``None`` when not rated."""
    reason: Optional[str] = None
    """Why the stock has no grade. ``None`` when rated. One of ``"stale"`` (a row exists
    but the nightly has not written recently, an operational gap rather than a coverage
    one), ``"not_rated_today"`` (no row and no refusal on record: an ETF, a ticker outside
    the swept universe, or one that entered coverage after the last run),
    ``"insufficient_dimensions"`` or ``"insufficient_coverage_weight"`` (the run looked and
    declined to grade)."""
    dimensionsPresent: Optional[int] = None
    """How many of the seven dimensions had data. ``None`` when rated."""
    presentDimensions: List[str] = field(default_factory=list)
    """Which dimensions had data, by ``key``. Empty when rated."""
    dimensions: List[RatingDimension] = field(default_factory=list)
    """Always all seven, in a fixed order, absent ones with ``present`` false."""
    flags: List[RatingFlag] = field(default_factory=list)
    disclaimer: Optional[str] = None
    """The standard financial disclaimer. Display it alongside the grade."""
    companyName: Optional[str] = None
    """The company the ticker resolved to. ``None`` when no name is held for it."""

    @classmethod
    def from_dict(cls, data: dict) -> "StockRating":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        nested = {
            "dimensions",
            "flags",
            "presentDimensions",
            "riskConditions",
            "riskAdjustments",
        }
        kwargs = {k: v for k, v in data.items() if k in known and k not in nested}
        kwargs["presentDimensions"] = list(data.get("presentDimensions") or [])
        kwargs["riskConditions"] = list(data.get("riskConditions") or [])
        kwargs["riskAdjustments"] = [
            RiskAdjustment.from_dict(a) for a in (data.get("riskAdjustments") or [])
        ]
        kwargs["dimensions"] = [
            RatingDimension.from_dict(d) for d in (data.get("dimensions") or [])
        ]
        kwargs["flags"] = [RatingFlag.from_dict(f) for f in (data.get("flags") or [])]
        return _with_extra(cls(**kwargs), data)


# ── KPI types ───────────────────────────────────────────────


@dataclass
class KpiDataPoint(APIModel):
    """One period value in a KPI time series."""

    period: str = ""           # e.g. "Q2 FY2026"
    date: str = ""             # ISO date, e.g. "2025-12-27"
    value: float = 0.0
    isEstimate: Optional[bool] = None  # preliminary flag, often null


@dataclass
class KpiSeries(APIModel):
    """A single KPI time series for a company."""

    id: str = ""               # e.g. "iphone_revenue"
    name: str = ""             # e.g. "iPhone Revenue"
    category: str = ""         # e.g. "product_revenue", "segment_revenue"
    unit: str = ""             # e.g. "USD"
    displayFormat: str = ""    # e.g. "currency_abbreviated"
    chartType: str = ""        # e.g. "bar", "line"
    values: List[KpiDataPoint] = field(default_factory=list)
    sourceRef: Optional[str] = None
    discontinued: Optional[bool] = None
    discontinuedNote: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "KpiSeries":
        values = [KpiDataPoint.from_dict(v) for v in data.get("values", [])]
        known = {f.name for f in dataclasses.fields(cls)}
        base = {k: v for k, v in data.items() if k in known and k != "values"}
        return _with_extra(cls(**base, values=values), data)


@dataclass
class CompanyKpis(APIModel):
    """Full KPI payload for a company. Returned by ``client.get_company_kpis``."""

    ticker: str = ""
    companyName: str = ""
    cik: Optional[str] = None
    lastUpdated: str = ""
    kpis: List[KpiSeries] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "CompanyKpis":
        kpis = [KpiSeries.from_dict(k) for k in data.get("kpis", [])]
        known = {f.name for f in dataclasses.fields(cls)}
        base = {k: v for k, v in data.items() if k in known and k != "kpis"}
        return _with_extra(cls(**base, kpis=kpis), data)


@dataclass
class KpiCoverageEntry(APIModel):
    """One ticker with curated KPI coverage. Returned by ``client.list_kpi_coverage``."""

    ticker: str = ""
    companyName: str = ""
    lastUpdated: str = ""
    kpiCount: int = 0
    # True for the sample companies, None otherwise. Mirrors the wire key like its siblings.
    sampleCompany: Optional[bool] = None


@dataclass
class KpiCoverage(APIModel):
    """Coverage listing envelope: count + list of covered tickers."""

    count: int = 0
    tickers: List[KpiCoverageEntry] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "KpiCoverage":
        return _with_extra(cls(
            count=data.get("count", 0),
            tickers=[KpiCoverageEntry.from_dict(t) for t in data.get("tickers", [])],
        ), data)


@dataclass
class KpiTypeEntry(APIModel):
    """Lightweight KPI metadata tuple. Returned by ``client.get_kpi_types``."""

    id: str = ""
    name: str = ""
    category: str = ""
    chartType: str = ""


# ── Fundamentals types ───────────────────────────────────────


@dataclass
class FundamentalsPeriod(APIModel):
    """One reporting period from the fundamentals catalog.

    Returned by ``client.get_fundamentals_periods``. Carries the authoritative
    fiscal labeling as filed with the SEC, useful for mapping a period-end
    ``date`` to its fiscal quarter/year (or driving a period picker).

    Mirrors the Node SDK's ``FundamentalsPeriod``, and additionally exposes
    ``periodEndDate``/``filingDate``/``timeframe`` from the wire response.
    """

    fiscalPeriod: str = ""           # "Q1".."Q4", "FY", or "TTM"
    fiscalYear: str = ""             # e.g. "2026" (string on the wire)
    periodEndDate: str = ""          # ISO date, e.g. "2025-10-26"
    filingDate: Optional[str] = None  # ISO date the report was filed
    timeframe: Optional[str] = None  # "quarterly" or "annual"


class FundamentalsLineSource(TypedDict, total=False):
    """Where one statement line of a period was read from, in ``lineSources``.

    Only lines read from the company's own SEC filing are listed.
    """

    source: str  # Always "SEC".
    accession: str  # SEC accession number of the filing, "0000000000-00-000000".
    filed: str  # ISO calendar day the filing was filed, YYYY-MM-DD.


class FundamentalsStatement(TypedDict, total=False):
    """Wire keys of one period from :meth:`SentiSenseClient.get_fundamentals_history`.

    ``get_fundamentals`` returns the same object for a single period. The client
    returns plain dictionaries, typed with this TypedDict. Amounts are in
    ``reportedCurrency`` (absent when unknown, never implicitly USD) and a ``None``
    value means unavailable, never zero. The trailing, price and market fields at
    the end are ``None`` on every history row and filled only by ``get_fundamentals``.

    Provenance: ``lineSources``, ``sourceRef`` and ``secFiled`` are present only on a
    period with lines from the company's own SEC filing and are absent, not ``None``,
    on every other period, so read them with ``.get()``. ``lineSources`` lists those
    lines, keyed by field name; a line not listed came from the data provider.
    ``sourceRef`` (an accession number) and ``secFiled`` (ISO date) name the newest
    filing behind them.
    """

    ticker: str
    fiscalPeriod: Optional[str]  # "Q1".."Q4" on quarterly rows, "FY" on annual rows.
    fiscalYear: Optional[str]  # The filer's own fiscal-year label.
    periodEndDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    periodMonths: Optional[int]  # 3, 6 or 12.
    filingDate: Optional[str]  # ISO calendar day, YYYY-MM-DD.
    companyName: Optional[str]
    revenue: Optional[float]
    costOfRevenue: Optional[float]
    grossProfit: Optional[float]
    operatingIncome: Optional[float]
    netIncome: Optional[float]
    bottomLineNetIncome: Optional[float]
    eps: Optional[float]
    epsBasic: Optional[float]
    epsDiluted: Optional[float]
    weightedAverageSharesBasic: Optional[int]
    weightedAverageSharesDiluted: Optional[int]
    totalAssets: Optional[float]
    totalLiabilities: Optional[float]
    totalEquity: Optional[float]
    currentAssets: Optional[float]
    currentLiabilities: Optional[float]
    cash: Optional[float]
    debt: Optional[float]
    longTermDebt: Optional[float]
    operatingCashFlow: Optional[float]
    investingCashFlow: Optional[float]
    financingCashFlow: Optional[float]
    capitalExpenditure: Optional[float]  # Negative as an outflow.
    freeCashFlow: Optional[float]
    grossMargin: Optional[float]  # Percent.
    operatingMargin: Optional[float]  # Percent.
    netMargin: Optional[float]  # Percent.
    currentRatio: Optional[float]
    debtToEquity: Optional[float]
    roe: Optional[float]  # Percent.
    roa: Optional[float]  # Percent.
    reportedCurrency: str
    fetchedAt: int  # Epoch seconds.
    preIpoFiling: Optional[Dict[str, Any]]
    epsBasisRepair: Optional[Dict[str, Any]]
    sourceRef: str
    secFiled: str  # ISO calendar day, YYYY-MM-DD.
    lineSources: Dict[str, FundamentalsLineSource]
    revenueTTM: Optional[float]
    netIncomeTTM: Optional[float]
    epsTTM: Optional[float]
    quartersIncluded: Optional[int]
    peRatio: Optional[float]
    pbRatio: Optional[float]
    psRatio: Optional[float]
    marketCap: Optional[float]
    currentPrice: Optional[float]


class FundamentalsHistory(TypedDict, total=False):
    """Wire keys of the dictionary :meth:`SentiSenseClient.get_fundamentals_history` returns.

    ``periods`` is newest first by ``periodEndDate`` and ``count`` is its length. A
    ticker with no statements (an ETF or fund, a very recent listing, an unknown
    symbol) answers with ``count`` 0, empty ``periods`` and an explanatory
    ``reason``.
    """

    ticker: str
    timeframe: str
    count: int
    reason: Optional[str]
    periods: List[FundamentalsStatement]


class FundamentalsPeTrailing(TypedDict, total=False):
    """The ``trailing`` block of :meth:`SentiSenseClient.get_fundamentals_pe`: P/E at the latest price.

    ``peRatio`` is ``None`` when ``notMeaningful`` is ``True`` (``epsTTM`` at or below
    zero, or a ratio above 1,000; ``epsTTM`` is still served) or when
    ``unavailableReason`` names why there is no figure.
    """

    basis: str  # GAAP_DILUTED.
    method: str  # TTM_QUARTERS_Q4_FROM_10K.
    priceAsOf: Optional[int]  # Epoch milliseconds; None when the price is undated.
    epsTTM: Optional[float]  # Trailing twelve-month diluted EPS, today's share basis.
    peRatio: Optional[float]
    notMeaningful: bool
    periodEndDate: Optional[str]  # ISO date: last day of the newest period in the window.
    q4Derived: bool  # True when Q4 is the annual report's EPS minus the first three quarters.
    statementsOverdue: bool  # True when the next report is past its filing deadline.
    unavailableReason: Optional[str]  # e.g. NO_STATEMENTS, NON_USD_STATEMENTS, NO_PRICE.


class FundamentalsPeFiscalYear(TypedDict, total=False):
    """One fiscal year's consensus in :class:`FundamentalsPeForward`, ``fy1`` or ``fy2``."""

    fiscalPeriodEnd: str  # ISO date: last day of the fiscal year.
    estimateMean: float  # The analysts' mean EPS estimate for the year.
    weight: Optional[float]  # The year's weight in epsNTM; None when there is no epsNTM.
    peRatio: Optional[float]
    notMeaningful: bool


class FundamentalsPeForward(TypedDict, total=False):
    """The ``forward`` block of :meth:`SentiSenseClient.get_fundamentals_pe`: consensus P/E now.

    Its price is the one behind ``trailing["priceAsOf"]``. ``fy1`` and ``fy2`` are PRO: a
    free key gets them for the sample companies and no ``fy1`` or ``fy2`` key for any
    other ticker, so read them with ``forward.get("fy1")``. Either is ``None`` when that
    year has no usable estimate.
    """

    basis: str  # ADJUSTED_CONSENSUS.
    method: str  # NTM_FY1_FY2_TIME_WEIGHTED.
    statistic: str  # MEAN.
    epsNTM: Optional[float]  # Mean EPS estimate for the next twelve months.
    peRatio: Optional[float]
    notMeaningful: bool
    estimatesRefreshedOn: Optional[str]  # ISO date.
    unavailableReason: Optional[str]  # e.g. NO_ESTIMATES, STALE_ESTIMATES.
    fy1: Optional[FundamentalsPeFiscalYear]  # PRO; absent on a free key except sample companies.
    fy2: Optional[FundamentalsPeFiscalYear]  # PRO; absent on a free key except sample companies.


class FundamentalsPePoint(TypedDict, total=False):
    """One point of the trailing P/E history, oldest first.

    The five period keys (``fiscalYear``, ``fiscalPeriod``, ``periodEndDate``,
    ``filingDate``, ``q4Derived``) are on quarterly and annual points only, and
    ``filingDate`` is absent when the filing date is unknown.
    """

    date: str  # ISO date of the session.
    epsTTM: Optional[float]  # From the filings public before that session.
    peRatio: Optional[float]  # That session's split-adjusted close over epsTTM.
    notMeaningful: bool
    fiscalYear: str
    fiscalPeriod: str  # In the labels of get_fundamentals_history.
    periodEndDate: str  # ISO date; joins periodEndDate on get_fundamentals_history.
    filingDate: str  # ISO date.
    q4Derived: bool


class FundamentalsPeHistory(TypedDict, total=False):
    """The ``history`` block of :meth:`SentiSenseClient.get_fundamentals_pe`."""

    range: Optional[str]  # The range used; None when from_date or to_date was sent.
    interval: str  # daily, weekly, quarterly or annual.
    priceBasis: str  # CLOSE_SPLIT_ADJUSTED.
    firstDate: Optional[str]  # ISO date; None when there are no points.
    lastDate: Optional[str]  # ISO date; None when there are no points.
    points: List[FundamentalsPePoint]


class FundamentalsPe(TypedDict, total=False):
    """Wire keys of the dictionary :meth:`SentiSenseClient.get_fundamentals_pe` returns.

    Trailing P/E is the price over diluted GAAP EPS for the last twelve months; forward P/E
    is the price over the analysts' mean EPS estimate for the next twelve months, a
    different basis. The response carries no prices.
    """

    ticker: str
    reportedCurrency: Optional[str]  # Currency of the statements; P/E needs US dollars.
    trailing: FundamentalsPeTrailing
    forward: FundamentalsPeForward
    history: FundamentalsPeHistory


# ── ETF types ────────────────────────────────────────────────


@dataclass
class EtfInfo(APIModel):
    """One row from ``client.list_etfs()``."""

    ticker: str = ""
    name: str = ""
    kbEntityId: Optional[str] = None
    urlSlug: Optional[str] = None
    issuer: Optional[str] = None
    trackedIndex: Optional[str] = None
    assetClass: Optional[str] = None
    # Curated landscape card image for the fund, suitable for a list row or a
    # profile header. Distinct from a square logo mark. None when the fund has
    # no curated image assigned.
    imageUrl: Optional[str] = None


@dataclass
class EtfHolding(APIModel):
    """One per-stock holding inside an ETF composition."""

    # The symbol as the issuer filed it. For an international fund this is the local
    # exchange code, not a US ticker, so resolve stocks with linkedTicker instead.
    ticker: str = ""
    name: Optional[str] = None
    weightPct: float = 0.0  # holding weight in the fund as a percentage (0-100)
    firstSeen: Optional[str] = None  # ISO date 'YYYY-MM-DD' when this holding first appeared
    # Listing venue the issuer reported, verbatim (e.g. 'NYSE', 'SIX Swiss Exchange').
    exchange: Optional[str] = None
    # The symbol as listed on `exchange`. Same value as ticker, named to make it clear
    # the symbol is venue-local and may not identify a US company.
    localTicker: Optional[str] = None
    # The US stock symbol this holding resolves to, or None when it cannot be resolved.
    linkedTicker: Optional[str] = None


@dataclass
class EtfMembership(APIModel):
    """One ETF that holds a given stock. Returned by ``client.get_stock_etfs``."""

    etfTicker: str = ""  # the fund's ticker
    etfName: str = ""  # the fund's name; the fund ticker when no name is known
    # The stock's weight in the fund as a percentage (0-100, so 7.1 means 7.1%). For a
    # company with several listed share classes it is the combined weight of all classes.
    weightPct: float = 0.0
    # ISO date 'YYYY-MM-DD' of this fund's holdings file. Per fund, so it can differ
    # between rows in one response. None when unknown.
    asOfDate: Optional[str] = None


@dataclass
class EtfHoldings(APIModel):
    """Full composition for an ETF. Returned by ``client.get_etf_holdings``."""

    ticker: str = ""
    issuer: str = ""
    issuerEndpoint: Optional[str] = None
    asOfDate: str = ""  # ISO date 'YYYY-MM-DD' from the issuer
    fetchedAt: Optional[int] = None  # epoch seconds when SentiSense refreshed the composition
    nextRefreshDue: str = ""  # ISO date 'YYYY-MM-DD' when the next refresh is scheduled
    totalHoldings: int = 0
    holdings: List[EtfHolding] = field(default_factory=list)
    partial: Optional[bool] = None
    totalKnownHoldings: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EtfHoldings":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            ticker=data.get("ticker", ""),
            issuer=data.get("issuer", ""),
            issuerEndpoint=data.get("issuerEndpoint"),
            asOfDate=data.get("asOfDate", ""),
            fetchedAt=data.get("fetchedAt"),
            nextRefreshDue=data.get("nextRefreshDue", ""),
            totalHoldings=data.get("totalHoldings", 0),
            holdings=[EtfHolding.from_dict(h) for h in data.get("holdings", [])],
            partial=data.get("partial"),
            totalKnownHoldings=data.get("totalKnownHoldings"),
        ), data)


@dataclass
class EtfQuote(APIModel):
    """Aggregate ETF quote snapshot. Returned by ``client.get_etf_quote``.

    The ETF counterpart of :class:`StockQuote`: the same price-side fields, with the
    earnings-derived rows (market cap, P/E, EPS) replaced by fund fundamentals:
    ``aum``, ``expenseRatio``, ``nav`` and ``inceptionDate``.

    The API omits a field when its value is unknown rather than sending ``null``, so
    every field except ``ticker`` defaults to ``None`` here. Treat ``None`` as unknown
    and render a placeholder or hide the row.

    Units: ``changePercent`` is in percentage points (``-0.21`` means -0.21%).
    ``dividendYield`` (trailing twelve months) and ``expenseRatio`` are fractions
    (``0.0099`` means 0.99%). ``aum`` and ``nav`` are US dollars. ``volume`` is shares.
    ``inceptionDate`` is an ISO date (``YYYY-MM-DD``).

    ``timestamp`` and ``priceAsOf`` are Unix MILLISECONDS. ``timestamp`` is when the
    response was assembled, so it always reads as now. ``priceAsOf`` is when the market
    data behind ``currentPrice`` is from; it is ``None`` outside regular hours and
    whenever the upstream data carries no time of its own, so treat ``None`` as unknown
    age, not as fresh.

    ``currentPrice`` is the regular-session price, delayed. ``extendedHours`` is a
    typed :class:`ExtendedHoursInfo` during pre-market and after-hours sessions and
    ``None`` otherwise.
    """

    ticker: str = ""
    currentPrice: Optional[float] = None
    change: Optional[float] = None
    changePercent: Optional[float] = None
    volume: Optional[int] = None
    open: Optional[float] = None
    dayHigh: Optional[float] = None
    dayLow: Optional[float] = None
    previousClose: Optional[float] = None
    week52High: Optional[float] = None
    week52Low: Optional[float] = None
    dividendYield: Optional[float] = None  # fraction, trailing twelve months
    aum: Optional[int] = None  # assets under management, USD
    expenseRatio: Optional[float] = None  # fraction (0.0009 means 0.09%)
    nav: Optional[float] = None  # net asset value per share, USD
    inceptionDate: Optional[str] = None  # ISO date 'YYYY-MM-DD'
    timestamp: Optional[int] = None  # epoch milliseconds, response assembly time
    priceAsOf: Optional[int] = None  # epoch milliseconds, age of the price data
    extendedHours: Optional[ExtendedHoursInfo] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EtfQuote":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        values = {k: v for k, v in data.items() if k in known and k != "extendedHours"}
        extended = data.get("extendedHours")
        values["extendedHours"] = (
            ExtendedHoursInfo.from_dict(extended) if isinstance(extended, dict) else None
        )
        return _with_extra(cls(**values), data)


@dataclass
class EtfAggregateCoverage(APIModel):
    """Coverage block embedded in every ETF aggregate response. Tells the consumer how
    much of fund AUM the underlying per-stock data covered."""

    holdingsCount: int = 0
    holdingsCovered: int = 0
    # Sum of weights (0-100) for the covered holdings, i.e. already in percent
    # units. A fund where 95% of AUM has per-stock coverage reports 95.0, not 0.95.
    weightCovered: float = 0.0
    partial: Optional[bool] = None
    totalKnownHoldings: Optional[int] = None


@dataclass
class WeightedConsensus(APIModel):
    """Holdings-weighted analyst consensus headline."""

    upsidePercent: float = 0.0
    consensusLabel: str = ""
    distribution: Dict[str, float] = field(default_factory=dict)
    totalAnalysts: int = 0


@dataclass
class EtfAnalystContributor(APIModel):
    """One per-holding contribution to the weighted analyst consensus."""

    ticker: str = ""
    weightPct: float = 0.0
    upsidePercent: float = 0.0
    consensusLabel: str = ""
    contributionPp: float = 0.0


@dataclass
class EtfAnalystAggregate(APIModel):
    """Top-level shape returned by ``client.get_etf_analyst_aggregate``."""

    ticker: str = ""
    asOfDate: str = ""  # ISO date 'YYYY-MM-DD'
    computedAt: Optional[int] = None  # epoch seconds
    coverage: Optional[EtfAggregateCoverage] = None
    weightedConsensus: Optional[WeightedConsensus] = None
    topContributors: List[EtfAnalystContributor] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "EtfAnalystAggregate":
        if data is None:
            return None  # type: ignore[return-value]
        tc = data.get("topContributors") or []
        return _with_extra(cls(
            ticker=data.get("ticker", ""),
            asOfDate=data.get("asOfDate", ""),
            computedAt=data.get("computedAt"),
            coverage=EtfAggregateCoverage.from_dict(data.get("coverage")) if data.get("coverage") else None,
            weightedConsensus=WeightedConsensus.from_dict(data.get("weightedConsensus")) if data.get("weightedConsensus") else None,
            topContributors=[EtfAnalystContributor.from_dict(c) for c in tc],
        ), data)


@dataclass
class WeightedNetFlow(APIModel):
    """Holdings-weighted SEC Form 4 net flow headline. ``netDollars`` is signed
    (negative = net selling across the fund's constituents)."""

    netDollars: int = 0
    buyDollars: int = 0
    sellDollars: int = 0
    buyTradeCount: int = 0
    sellTradeCount: int = 0
    distinctInsiderCount: int = 0


@dataclass
class EtfInsiderContributor(APIModel):
    """One per-holding contribution to the weighted insider net flow."""

    ticker: str = ""
    weightPct: float = 0.0
    netDollars: int = 0
    weightedNetDollars: int = 0
    tradeCount: int = 0


@dataclass
class EtfInsiderAggregate(APIModel):
    """Top-level shape returned by ``client.get_etf_insider_aggregate``."""

    ticker: str = ""
    asOfDate: str = ""  # ISO date 'YYYY-MM-DD'
    computedAt: Optional[int] = None  # epoch seconds
    lookbackDays: int = 30
    coverage: Optional[EtfAggregateCoverage] = None
    weightedNetFlow: Optional[WeightedNetFlow] = None
    topContributors: List[EtfInsiderContributor] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "EtfInsiderAggregate":
        if data is None:
            return None  # type: ignore[return-value]
        tc = data.get("topContributors") or []
        return _with_extra(cls(
            ticker=data.get("ticker", ""),
            asOfDate=data.get("asOfDate", ""),
            computedAt=data.get("computedAt"),
            lookbackDays=data.get("lookbackDays", 30),
            coverage=EtfAggregateCoverage.from_dict(data.get("coverage")) if data.get("coverage") else None,
            weightedNetFlow=WeightedNetFlow.from_dict(data.get("weightedNetFlow")) if data.get("weightedNetFlow") else None,
            topContributors=[EtfInsiderContributor.from_dict(c) for c in tc],
        ), data)


@dataclass
class EtfSentimentReading(APIModel):
    """One SentiSense Score reading. Used twice in the sentiment aggregate response
    (constituent-weighted and direct)."""

    sentiSenseScore: float = 0.0
    scoreLabel: str = ""
    asOfTimestamp: Optional[int] = None  # epoch seconds when the underlying metric was produced


@dataclass
class EtfSentimentAggregate(APIModel):
    """Top-level shape returned by ``client.get_etf_sentiment_aggregate``. **Beta**
    as of 2026-05-15: limited fund coverage, so expect 404 for funds outside the
    current coverage window."""

    ticker: str = ""
    asOfDate: str = ""  # ISO date 'YYYY-MM-DD'
    computedAt: Optional[int] = None  # epoch seconds
    coverage: Optional[EtfAggregateCoverage] = None
    constituentsWeighted: Optional[EtfSentimentReading] = None
    direct: Optional[EtfSentimentReading] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EtfSentimentAggregate":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            ticker=data.get("ticker", ""),
            asOfDate=data.get("asOfDate", ""),
            computedAt=data.get("computedAt"),
            coverage=EtfAggregateCoverage.from_dict(data.get("coverage")) if data.get("coverage") else None,
            constituentsWeighted=EtfSentimentReading.from_dict(data.get("constituentsWeighted")) if data.get("constituentsWeighted") else None,
            direct=EtfSentimentReading.from_dict(data.get("direct")) if data.get("direct") else None,
        ), data)


# ── Trackers ────────────────────────────────────────────────
#
# Trackers are observational data products. Every tracker (institution rankings,
# hedge-fund reported returns, social trackers, market monitoring
# dashboards) returns the same standardized `TrackerSnapshot` envelope.
# Dispatch on ``viewType`` to pick a renderer; consumers write one renderer per
# viewType and get every tracker for free.


@dataclass
class TrackerListing(APIModel):
    """Per-tracker discovery row returned by ``client.list_trackers()``."""

    trackerId: str = ""
    displayName: str = ""
    category: str = ""
    description: str = ""
    viewType: str = ""
    accessTier: str = ""  # "free" or "pro"; pro trackers truncate to a free preview for FREE callers
    methodologyAnchor: str = ""
    refreshIntervalSeconds: int = 0
    canonicalUrl: str = ""
    #: What this tracker accepts through ``get_tracker(..., filter=...)``: one
    #: :class:`TrackerFilter` per key, each with the complete list of accepted
    #: values. ``None`` on a tracker with no filters.
    filters: Optional[List["TrackerFilter"]] = None

    @classmethod
    def from_dict(cls, data: dict) -> "TrackerListing":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)} - {"filters"}
        listing = cls(**{k: v for k, v in data.items() if k in known})
        raw_filters = data.get("filters")
        if raw_filters is not None:
            listing.filters = [TrackerFilter.from_dict(f) for f in raw_filters if f is not None]
        return _with_extra(listing, data)


@dataclass
class TrackerFilter(APIModel):
    """One filter a tracker accepts, as listed by ``client.list_trackers()``.

    ``key`` is the filter name (e.g. ``"state"``) and ``values`` the complete
    list of accepted values. Pass them to ``get_tracker`` as
    ``filter={"state": "TX"}`` or ``filter="state:TX"``.
    """

    key: str = ""
    values: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "TrackerFilter":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(key=data.get("key", ""), values=list(data.get("values") or [])), data)


@dataclass
class TrackerListResponse(APIModel):
    """Discovery envelope returned by ``client.list_trackers()``."""

    trackers: List[TrackerListing] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "TrackerListResponse":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(trackers=[TrackerListing.from_dict(t) for t in data.get("trackers", [])]), data)


@dataclass
class TrackerMetricValue(APIModel):
    """A labeled quantitative reading attached to a row, geo region, or
    time-series point. ``value`` is ``Any`` because it can be a number or a
    status string ("Severe", "Resolved") without forcing a separate type."""

    label: str = ""
    value: Any = None
    unit: Optional[str] = None
    trend: Optional[str] = None
    #: Primary-source URL for this cell's value, when the tracker is citation-backed
    #: (e.g. hedge-fund reported returns). ``None`` for computed/uncited cells.
    sourceUrl: Optional[str] = None
    #: Short quote from the primary source supporting this cell's value.
    sourceQuote: Optional[str] = None
    #: The period this cell refers to (e.g. "2025", "2026-YTD"). Present when a
    #: cell's period varies per row, so the column header can stay year-agnostic.
    periodLabel: Optional[str] = None


@dataclass
class TrackerHeadlineMetric(APIModel):
    """Top-of-page stat tile. A tracker may have 0–N headline metrics."""

    label: str = ""
    value: Any = None
    unit: Optional[str] = None
    asOf: Optional[str] = None
    methodologyNote: Optional[str] = None
    trend: Optional[str] = None


@dataclass
class TrackerTableRow(APIModel):
    """One row of a ``viewType: "table"`` tracker (e.g. a leaderboard cell).

    Besides ``metrics``, a tracker may write named cells directly on the row.
    The common ones are typed below and are ``None`` when a row has no such
    value. Every other named cell (for example the ``market-heatmap`` columns
    such as ``marketCap`` or ``changePercent``) is kept in ``raw``, the row as
    received, and is readable with ``row.get("marketCap")`` or
    ``row["marketCap"]``.
    """

    rank: Optional[int] = None
    rowId: str = ""
    name: str = ""
    category: Optional[str] = None
    url: Optional[str] = None
    metrics: List[TrackerMetricValue] = field(default_factory=list)
    #: The stock symbol the row is about, when it is about one company.
    ticker: Optional[str] = None
    #: ISO calendar day (``YYYY-MM-DD``) a row's stated term ends, when it has one.
    endsDate: Optional[str] = None
    #: Two-letter state codes a record names (``data-center-moratoriums``
    #: company filings). A row appears under a ``state`` filter for each of them.
    statesNamed: Optional[List[str]] = None
    #: The row exactly as received, including named cells not typed above.
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    def __getitem__(self, key: str) -> Any:
        if not hasattr(self, key) and key in self.raw:
            return self.raw[key]
        return getattr(self, key)

    def get(self, key: str, default: Any = None) -> Any:
        if not hasattr(self, key):
            return self.raw.get(key, default)
        return getattr(self, key, default)

    def __contains__(self, key: str) -> bool:
        return hasattr(self, key) or key in self.raw

    @classmethod
    def from_dict(cls, data: dict) -> "TrackerTableRow":
        if data is None:
            return None  # type: ignore[return-value]
        states = data.get("statesNamed")
        return _with_extra(cls(
            rank=data.get("rank"),
            rowId=data.get("rowId", ""),
            name=data.get("name", ""),
            category=data.get("category"),
            url=data.get("url"),
            metrics=[TrackerMetricValue.from_dict(m) for m in (data.get("metrics") or []) if m is not None],
            ticker=data.get("ticker"),
            endsDate=data.get("endsDate"),
            statesNamed=list(states) if states is not None else None,
            raw=dict(data),
        ), data)


@dataclass
class TrackerGeoEntry(APIModel):
    """One geographic row for a ``viewType: "choropleth"`` tracker."""

    geoId: Optional[str] = None
    isoCode: Optional[str] = None
    fips: Optional[str] = None
    name: str = ""
    metrics: List[TrackerMetricValue] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "TrackerGeoEntry":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            geoId=data.get("geoId"),
            isoCode=data.get("isoCode"),
            fips=data.get("fips"),
            name=data.get("name", ""),
            metrics=[TrackerMetricValue.from_dict(m) for m in data.get("metrics", []) if m is not None],
        ), data)


@dataclass
class TrackerSnapshot(APIModel):
    """Standardized envelope every tracker returns. Exactly one of the payload
    fields (``rows``, ``geo``, ``timeSeries``) is populated based on ``viewType``;
    ``headline``, ``narrative`` are companion fields that may appear on any
    tracker. ``asOf`` is a free-form 'data as of' label (quarter, date, week)."""

    trackerId: str = ""
    scope: Optional[str] = None
    schemaVersion: str = ""
    displayName: str = ""
    description: Optional[str] = None
    viewType: str = ""
    asOf: Optional[str] = None
    generatedAt: Optional[str] = None
    generatedBy: Optional[str] = None
    narrative: Optional[str] = None
    headline: List[TrackerHeadlineMetric] = field(default_factory=list)
    geo: List[TrackerGeoEntry] = field(default_factory=list)
    rows: List[TrackerTableRow] = field(default_factory=list)
    # `timeSeries`, `events`, `signals`, `sources` aren't typed yet; they're
    # forward-compatible (Phase 3 trackers add them); access via .raw if needed.
    raw: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "TrackerSnapshot":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            trackerId=data.get("trackerId", ""),
            scope=data.get("scope"),
            schemaVersion=data.get("schemaVersion", ""),
            displayName=data.get("displayName", ""),
            description=data.get("description"),
            viewType=data.get("viewType", ""),
            asOf=data.get("asOf"),
            generatedAt=data.get("generatedAt"),
            generatedBy=data.get("generatedBy"),
            narrative=data.get("narrative"),
            headline=[TrackerHeadlineMetric.from_dict(h) for h in (data.get("headline") or []) if h is not None],
            geo=[TrackerGeoEntry.from_dict(g) for g in (data.get("geo") or []) if g is not None],
            rows=[TrackerTableRow.from_dict(r) for r in (data.get("rows") or []) if r is not None],
            raw=data,
        ), data)


# ── Indexes ─────────────────────────────────────────────────


@dataclass
class IndexListing(APIModel):
    """Per-index discovery row returned by ``client.list_indexes()``.

    ``canonicalUrl`` points at the *richest* view of the index, which is not
    always the detail route. Market Mood's entry points at ``/api/v2/market-mood``
    because that route carries a phase band, a weekly change, the per-signal
    breakdown and a per-sector map that the shared index envelope cannot hold.
    Every advertised ``indexId`` still resolves on ``client.get_index()``, so a
    generic client can iterate this listing without special-casing anything.
    """

    indexId: str = ""
    displayName: str = ""
    description: str = ""
    scale: str = ""  # "SENTIMENT" (signed, -1..+1) or "PERCENT_0_100"
    accessTier: str = ""  # "free" or "pro"; every index is "free" today
    canonicalUrl: str = ""


@dataclass
class IndexListResponse(APIModel):
    """Discovery envelope returned by ``client.list_indexes()``."""

    indexes: List[IndexListing] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "IndexListResponse":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(indexes=[IndexListing.from_dict(i) for i in (data.get("indexes") or []) if i is not None]), data)


@dataclass
class IndexConstituent(APIModel):
    """One entity's contribution to a basket index's headline value.

    ``staleness`` is ``FRESH`` (mentioned inside the lookback), ``CARRIED_FORWARD``
    (no mentions, last known value standing in), ``EXCLUDED`` (no usable reading,
    renormalized out), or ``OUT_OF_SEGMENT`` (not in the basket on this date, so
    ``weight`` is 0 and the row is present only for transparency).

    ``contribution`` is reserved by the API and currently returns ``None`` on
    every constituent. Do not build on it. To get the same number today, compute
    ``weight * value`` over the sum of ``weight`` across the constituents whose
    ``staleness`` is not ``EXCLUDED``.
    """

    kbEntityId: str = ""
    displayName: str = ""
    role: str = ""
    weight: float = 0.0
    value: Optional[float] = None
    mentionsCount: Optional[int] = None
    staleness: str = ""
    contribution: Optional[float] = None  # reserved; always None today
    link: Optional[str] = None


@dataclass
class IndexSnapshot(APIModel):
    """Latest reading for one index, returned by ``client.get_index()``.

    Two archetypes share this envelope, and the difference is load-bearing:

    * A **basket** index (``fed-sentiment``, ``ai-sentiment``) weight-averages
      tracked entities, so ``constituents``, ``basketSize``, ``coverage`` and
      ``totalMentions`` describe how the headline was built.
    * A **composite** index (``market-mood``) is built from signals rather than
      entities, so those four are ``None`` *by construction*, not because data is
      missing. Branch on them; do not treat ``None`` as an error.

    Compare ``coverage`` against ``basketSize`` on a basket index to spot a thin
    day before quoting the number.
    """

    indexId: str = ""
    displayName: str = ""
    asOf: str = ""  # YYYY-MM-DD; bucket start for weekly indexes
    value: Optional[float] = None
    scale: str = ""
    coverage: Optional[int] = None  # None on a composite index
    basketSize: Optional[int] = None  # None on a composite index
    totalMentions: Optional[int] = None  # None on a composite index
    methodologyNote: str = ""
    constituents: Optional[List[IndexConstituent]] = None  # None on a composite index

    @classmethod
    def from_dict(cls, data: dict) -> "IndexSnapshot":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known and k != "constituents"}
        raw = data.get("constituents")
        # Preserve the None/[] distinction: None means "not a basket", [] means
        # "a basket with nothing in it today". Collapsing them loses the archetype.
        kwargs["constituents"] = (
            None if raw is None
            else [IndexConstituent.from_dict(c) for c in raw if c is not None]
        )
        return _with_extra(cls(**kwargs), data)


@dataclass
class IndexHistoryPoint(APIModel):
    """One point on an index's scalar series.

    ``smoothed`` is the mean of the published ``value``s dated in the
    ``smoothingDays`` calendar days ending at this point, this point included,
    on the same scale as ``value``. It is ``None`` when fewer than 4 of those
    days have a reading, and on every point of an index that serves no smoothed
    line (``smoothingDays`` is ``None``).
    """

    date: str = ""  # YYYY-MM-DD
    value: Optional[float] = None
    smoothed: Optional[float] = None


@dataclass
class IndexHistoryResponse(APIModel):
    """Historical series returned by ``client.get_index_history()``.

    Point spacing follows the index, not the calendar: a weekly index emits one
    point per Monday-Sunday bucket, a daily index one per day, and Market Mood
    trading days only. Thin or low-coverage buckets are withheld rather than
    published, so ``history`` can be shorter than ``days`` and can contain gaps.
    Plot against ``date``; never assume a fixed interval, and never read a
    missing date as zero.
    """

    indexId: str = ""
    displayName: str = ""
    scale: str = ""
    days: int = 0
    history: List[IndexHistoryPoint] = field(default_factory=list)
    #: Calendar days behind each point's ``smoothed``: 7 for a daily index,
    #: ``None`` for an index that serves no smoothed line (weekly indexes, Market Mood).
    #: Appended so that any positional construction keeps binding the same arguments.
    smoothingDays: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "IndexHistoryResponse":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            indexId=data.get("indexId", ""),
            displayName=data.get("displayName", ""),
            scale=data.get("scale", ""),
            days=data.get("days", 0),
            smoothingDays=data.get("smoothingDays"),
            history=[IndexHistoryPoint.from_dict(p) for p in (data.get("history") or []) if p is not None],
        ), data)


# ── Screener ─────────────────────────────────────────────────


@dataclass
class ScreenerFieldOption(APIModel):
    """One selectable value of an ``ENUM`` screener field.

    ``value`` is the number a filter carries; ``label`` is display copy.
    """

    value: Optional[float] = None
    label: str = ""


@dataclass
class ScreenerField(APIModel):
    """One filterable field from ``client.get_screener_fields()``.

    Build a filter UI from this rather than hardcoding the field list, and new
    fields appear without a client release.

    ``type`` is ``NUMBER``, ``ENUM`` or ``STRING``:

    * ``NUMBER`` takes a scalar ``value`` and the comparison ops in ``ops``.
    * ``ENUM`` is an ordinal with a fixed set of readings; ``options`` carries
      them and ``ops`` is ``["EQ"]``.
    * ``STRING`` (ETF universe only) takes ``IN`` / ``NOT_IN`` against a
      ``values`` list, which is populated from the live universe rather than a
      static list, so the pickers stay current.

    ``quickValues`` are the thresholds worth offering as one-tap presets: on the
    SentiSense Score fields those are the band edges (5, 13, 23).
    """

    name: str = ""
    label: str = ""
    group: str = ""
    type: str = ""
    unit: Optional[str] = None
    ops: List[str] = field(default_factory=list)
    sortable: bool = False
    step: Optional[float] = None
    placeholder: Optional[str] = None
    description: str = ""
    options: Optional[List[ScreenerFieldOption]] = None  # ENUM fields only
    quickValues: Optional[List[str]] = None
    values: Optional[List[str]] = None  # STRING fields only

    @classmethod
    def from_dict(cls, data: dict) -> "ScreenerField":
        if data is None:
            return None  # type: ignore[return-value]
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known and k != "options"}
        raw = data.get("options")
        kwargs["options"] = (
            None if raw is None
            else [ScreenerFieldOption.from_dict(o) for o in raw if o is not None]
        )
        return _with_extra(cls(**kwargs), data)


@dataclass
class ScreenerFieldCatalog(APIModel):
    """Both field catalogs, returned by ``client.get_screener_fields()``.

    ``stock`` backs ``run_screen()``; ``etf`` backs ``run_etf_screen()``. The two
    universes do not share a field vocabulary, so a name from one is not valid
    in the other.
    """

    stock: List[ScreenerField] = field(default_factory=list)
    etf: List[ScreenerField] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "ScreenerFieldCatalog":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            stock=[ScreenerField.from_dict(f) for f in (data.get("stock") or []) if f is not None],
            etf=[ScreenerField.from_dict(f) for f in (data.get("etf") or []) if f is not None],
        ), data)


@dataclass
class FeaturedScreen(APIModel):
    """A curated screen, returned by ``client.list_screens()``.

    ``plan`` is left as a plain dict so it round-trips straight back into
    ``run_screen(screen.plan)`` (or ``run_etf_screen`` when
    ``plan["universe"] == "ETF"``) with nothing to rebuild.

    ``id`` is stable and safe to persist. ``name`` and ``summary`` are display
    copy and may be revised.
    """

    id: str = ""
    name: str = ""
    summary: str = ""
    plan: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ScreenerRow(APIModel):
    """One matching stock, with the full field set rather than only the fields
    you filtered on, so you can sort or post-process without a second call.

    A field with no data for that ticker is ``None``, and a row missing the
    field you filtered on never matches: ``RETURN_1Y >= 0`` and
    ``RETURN_1Y < 0`` do not partition the universe.

    ``sentiSenseScore7D`` / ``sentiSenseScore1M`` are the SentiSense Score, not
    sentiment polarity: unbounded, banded at 5 / 13 / 23 either side of zero.
    ``sentimentDirection`` is that Score's side of the neutral band (``1`` /
    ``0`` / ``-1``), and ``maCrossState`` is ordinal (``1`` golden cross, ``-1``
    death cross, ``0`` neither), so compare both with ``EQ``.
    ``analystRatingMean`` runs the vendor's 1-to-5 scale where **1.0 is strong
    buy**; prefer ``analystBuyRatioPct``, which runs the intuitive direction.
    """

    ticker: str = ""
    sentiSenseScore7D: Optional[float] = None
    sentiSenseScore1M: Optional[float] = None
    scoreChange7D: Optional[float] = None
    sentimentDirection: Optional[float] = None  # 1 / 0 / -1
    socialDominance: Optional[float] = None
    mentionShare: Optional[float] = None
    mentionVelocity: Optional[float] = None
    mentionsLast3D: Optional[int] = None
    """Mentions over the last 3 complete New York days, the newer count ``mentionVelocity``
    compares. ``None`` for a stock with no mention history, ``0`` for one with history but no
    mentions in the window, and ``None`` on rows from a server older than the field."""
    mentionsPrior3D: Optional[int] = None
    """Mentions over the 3 days before those. ``mentionVelocity`` is ``None`` when this is
    below 10. Neither count is filterable."""
    dominanceChange: Optional[float] = None
    marketCap: Optional[int] = None
    currentPrice: Optional[float] = None
    changePercent: Optional[float] = None
    change: Optional[float] = None
    volume: Optional[int] = None
    week52High: Optional[float] = None
    week52Low: Optional[float] = None
    pctOff52wHigh: Optional[float] = None
    pctOff52wLow: Optional[float] = None
    analystBuyRatioPct: Optional[float] = None
    analystTargetUpsidePct: Optional[float] = None
    analystCount: Optional[float] = None
    analystRatingMomentum30D: Optional[float] = None
    analystRatingMean: Optional[float] = None  # INVERTED: 1.0 is strong buy
    pctOff200dMa: Optional[float] = None
    pctOff50dMa: Optional[float] = None
    maCrossState: Optional[float] = None  # 1 golden, -1 death, 0 neither
    return1M: Optional[float] = None
    return3M: Optional[float] = None
    return6M: Optional[float] = None
    return1Y: Optional[float] = None
    volatility30D: Optional[float] = None
    sentisenseScoreBars7D: Optional[List[float]] = None
    sentisenseScoreBars30D: Optional[List[float]] = None
    priceSparkline30D: Optional[List[float]] = None
    lastUpdated: Optional[int] = None  # epoch seconds
    priceAsOf: Optional[int] = None
    """When the market data behind ``currentPrice``, ``change`` and ``changePercent`` is
    from, epoch **milliseconds**: the same field and unit as on :class:`StockPrice`.
    ``None`` outside regular hours, on a previous-close fallback, and when no quote was
    available, so read ``None`` as unknown rather than fresh. Judge a price's age from
    this, not from ``lastUpdated``."""
    ratingLetter: Optional[str] = None
    """SentiSense Rating letter, ``A`` to ``F``. ``None`` for an unrated stock."""
    ratingScore: Optional[float] = None
    """The graded 0-100 Rating score a Rating sort orders by. ``None`` when unrated."""
    ratingPercentile: Optional[float] = None
    """The 0-100 rank among the stocks rated that day, before risk adjustments. ``None``
    when unrated."""
    ivRank1y: Optional[float] = None
    """IV rank, 0-100: where implied volatility sits in its own trailing one-year range.
    End of day, from the nightly options board; ``optionsAsOf`` says which session."""
    pcVol: Optional[float] = None
    """Put volume divided by call volume in that session. End of day."""
    pcVolPctl1y: Optional[float] = None
    """Percentile, 0-100, of ``pcVol`` against its own trailing year. End of day."""
    skew25dPctl1y: Optional[float] = None
    """Percentile, 0-100, of the 25-delta skew against its own trailing year. End of day."""
    optionsInterestScore: Optional[float] = None
    """Composite 0-100 options interest score; ``None`` when unscored (too little options
    activity or history). End of day."""
    maxUnusualPremium: Optional[float] = None
    """Dollar premium of the session's largest unusual contract; ``None`` when there was
    none. End of day."""
    expectedMove20d: Optional[float] = None
    """Options-implied 90% expected move over 20 trading sessions as a **fraction** of price
    (``0.2`` is 20%), the same number as ``expectedMove20d`` on the options endpoints."""
    optionsAsOf: Optional[str] = None
    """ISO date (``YYYY-MM-DD``) of the session the options values above are from. Per row,
    since rows can differ. ``None`` when no valid options overview row was joined for the
    ticker; individual readings may still be ``None`` when the date is present."""


@dataclass
class EtfScreenerRow(APIModel):
    """One matching fund, with the full ETF field set.

    The two Score readings answer different questions.
    ``constituentsWeightedSentisense`` is the holdings-weighted SentiSense Score
    across what the fund actually owns, which is usually the one you want;
    ``directSentisense`` is the Score from chatter about the fund ticker itself,
    which on a broad index fund is mostly macro noise.

    ``weightCoveredPct`` is how much of the fund's weight had constituent data
    behind the weighted number, so read it before quoting that number.
    """

    ticker: str = ""
    name: str = ""
    issuer: Optional[str] = None
    assetClass: Optional[str] = None
    trackedIndex: Optional[str] = None
    marketCap: Optional[int] = None  # AUM in USD
    expenseRatio: Optional[float] = None  # percent points: 0.09 means 0.09%
    currentPrice: Optional[float] = None
    changePercent: Optional[float] = None
    priceChange: Optional[float] = None
    volume: Optional[int] = None
    week52High: Optional[float] = None
    week52Low: Optional[float] = None
    pctOff52wHigh: Optional[float] = None
    pctOff52wLow: Optional[float] = None
    weightedAnalystUpside: Optional[float] = None
    weightedConsensusLabel: Optional[str] = None
    weightedInsiderNet30d: Optional[int] = None
    weightedInsiderNet90d: Optional[int] = None
    constituentsWeightedSentisense: Optional[float] = None
    directSentisense: Optional[float] = None
    weightCoveredPct: Optional[float] = None
    holdingsCount: Optional[int] = None
    totalKnownHoldings: Optional[int] = None
    partial: Optional[bool] = None
    lastUpdated: Optional[int] = None  # epoch seconds
    ivRank1y: Optional[float] = None
    """IV rank, 0-100: where implied volatility sits in its own trailing one-year range.
    End of day, from the nightly options board; ``optionsAsOf`` says which session."""
    pcVol: Optional[float] = None
    """Put volume divided by call volume in that session. End of day."""
    pcVolPctl1y: Optional[float] = None
    """Percentile, 0-100, of ``pcVol`` against the fund's own trailing year. End of day."""
    skew25dPctl1y: Optional[float] = None
    """Percentile, 0-100, of the 25-delta skew against the fund's own trailing year. End of day."""
    optionsInterestScore: Optional[float] = None
    """Composite 0-100 options interest score; ``None`` when unscored (too little options
    activity or history). End of day."""
    maxUnusualPremium: Optional[float] = None
    """Dollar premium of the session's largest unusual contract; ``None`` when there was
    none. End of day."""
    expectedMove20d: Optional[float] = None
    """Options-implied 90% expected move over 20 trading sessions as a **fraction** of price
    (``0.2`` is 20%), the same number as ``expectedMove20d`` on the options endpoints."""
    optionsAsOf: Optional[str] = None
    """ISO date (``YYYY-MM-DD``) of the session the options values above are from. Per row,
    since rows can differ. ``None`` when no valid options overview row was joined for the
    ticker; individual readings may still be ``None`` when the date is present."""


@dataclass
class ScreenerResults(APIModel):
    """Stock screen results, returned by ``client.run_screen()``.

    ``matched`` is how many rows the plan matched *before* ``limit`` was
    applied, so truncation is visible: when ``matched`` exceeds ``limit`` you
    are looking at the top slice under the plan's sort, not the whole answer.
    """

    results: List[ScreenerRow] = field(default_factory=list)
    matched: int = 0
    limit: int = 0

    @classmethod
    def from_dict(cls, data: dict) -> "ScreenerResults":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            results=[ScreenerRow.from_dict(r) for r in (data.get("results") or []) if r is not None],
            matched=data.get("matched", 0),
            limit=data.get("limit", 0),
        ), data)


@dataclass
class EtfScreenerResults(APIModel):
    """ETF screen results, returned by ``client.run_etf_screen()``.

    Same envelope as :class:`ScreenerResults`; ``matched`` is the pre-limit
    count.
    """

    results: List[EtfScreenerRow] = field(default_factory=list)
    matched: int = 0
    limit: int = 0

    @classmethod
    def from_dict(cls, data: dict) -> "EtfScreenerResults":
        if data is None:
            return None  # type: ignore[return-value]
        return _with_extra(cls(
            results=[EtfScreenerRow.from_dict(r) for r in (data.get("results") or []) if r is not None],
            matched=data.get("matched", 0),
            limit=data.get("limit", 0),
        ), data)


# Consumer Pulse, ontology detail and SEC risk-factor changes


class UpgradeHint(TypedDict, total=False):
    """Offer supplied with a preview. Read the current terms from the response."""

    plan: str
    message: str
    price: str
    url: str
    relay: str
    sampleTickers: List[str]


def _parse_nested(cls: Type[T], data: dict, **children: Type[APIModel]) -> T:
    """Decode named objects and arrays while preserving unknown keys at every depth.

    A null value leaves the field at its default, and null rows are skipped.
    """
    if data is None:
        return None  # type: ignore[return-value]
    known = _declared_fields(cls)
    values = {k: v for k, v in data.items() if k in known and v is not None}
    for key, model in children.items():
        value = values.get(key)
        if isinstance(value, dict):
            values[key] = model.from_dict(value)
        elif isinstance(value, list):
            values[key] = [model.from_dict(item) for item in value if item is not None]
    return _with_extra(cls(**values), data)


@dataclass
class PulseMeta(APIModel):
    tier: Optional[str] = None
    omitted: Optional[int] = None
    maxIds: Optional[int] = None
    eligibleCount: Optional[int] = None
    productCount: Optional[int] = None


@dataclass
class PulseCompany(APIModel):
    slug: Optional[str] = None
    name: Optional[str] = None
    ticker: Optional[str] = None
    listingCoverage: Optional[str] = None
    listing: Optional[str] = None


@dataclass
class PulseLinks(APIModel):
    social: Optional[str] = None


@dataclass
class PulseAnomaly(APIModel):
    kind: Optional[str] = None
    since: Optional[str] = None
    zscore: Optional[float] = None
    drivers: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "PulseAnomaly":
        return _parse_nested(cls, data)


@dataclass
class PulseConfidence(APIModel):
    score: Optional[float] = None
    historyDays: Optional[int] = None
    driverCount: Optional[int] = None


@dataclass
class PulseCoverage(APIModel):
    status: Optional[str] = None
    observedThrough: Optional[str] = None


@dataclass
class PulsePerDay(APIModel):
    current: Optional[float] = None
    baseline: Optional[float] = None


@dataclass
class PulseContributor(APIModel):
    driver: Optional[str] = None
    change: Optional[float] = None  # Percent: 12.0 means 12 percent.
    perDay: Optional[PulsePerDay] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseContributor":
        return _parse_nested(cls, data, perDay=PulsePerDay)


@dataclass
class PulseAttention(APIModel):
    trend: Optional[str] = None
    change: Optional[float] = None  # Percent: 12.0 means 12 percent.
    anomaly: Optional[PulseAnomaly] = None
    confidence: Optional[PulseConfidence] = None
    drivers: List[str] = field(default_factory=list)
    driverLevels: Optional[Dict[str, int]] = None
    contributors: List[PulseContributor] = field(default_factory=list)
    coverage: Optional[PulseCoverage] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseAttention":
        return _parse_nested(
            cls, data,
            anomaly=PulseAnomaly,
            confidence=PulseConfidence,
            contributors=PulseContributor,
            coverage=PulseCoverage,
        )


@dataclass
class PulseTrendingRow(APIModel):
    slug: Optional[str] = None
    name: Optional[str] = None
    kind: Optional[str] = None
    company: Optional[PulseCompany] = None
    attention: Optional[PulseAttention] = None
    links: Optional[PulseLinks] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseTrendingRow":
        return _parse_nested(
            cls, data,
            company=PulseCompany,
            attention=PulseAttention,
            links=PulseLinks,
        )


@dataclass
class PulseTrending(APIModel):
    asOf: Optional[str] = None  # ISO calendar day, YYYY-MM-DD.
    window: Optional[str] = None
    kind: Optional[str] = None
    rows: List[PulseTrendingRow] = field(default_factory=list)
    meta: Optional[PulseMeta] = None
    isPreview: Optional[bool] = None
    previewReason: Optional[str] = None
    withheldFields: Optional[List[str]] = None
    upgrade: Optional[UpgradeHint] = None
    totalCount: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseTrending":
        return _parse_nested(cls, data, rows=PulseTrendingRow, meta=PulseMeta)


@dataclass
class PulseTopPost(APIModel):
    url: Optional[str] = None
    publishedAt: Optional[int] = None  # Unix epoch seconds.
    interactions: Optional[int] = None


@dataclass
class PulseOfficialPosts(APIModel):
    """One week of posts on an official account. Beta: the API may stop sending it without notice."""

    status: Optional[str] = None
    weekStart: Optional[int] = None  # Unix epoch seconds.
    weekEnd: Optional[int] = None  # Unix epoch seconds.
    posts: Optional[int] = None
    interactions: Optional[int] = None
    change: Optional[float] = None  # Percent: 12.0 means 12 percent.
    topPost: Optional[PulseTopPost] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseOfficialPosts":
        return _parse_nested(cls, data, topPost=PulseTopPost)


@dataclass
class PulsePlatform(APIModel):
    platform: Optional[str] = None
    metric: Optional[str] = None
    change: Optional[float] = None  # Percent: 12.0 means 12 percent.
    series: Optional[List[Tuple[str, float]]] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulsePlatform":
        values = dict(data)
        if isinstance(values.get("series"), list):
            values["series"] = [
                (point[0], point[1])
                for point in values["series"]
                if isinstance(point, (list, tuple)) and len(point) == 2
            ]
        return _parse_nested(cls, values)


@dataclass
class PulseSocialProduct(APIModel):
    slug: Optional[str] = None
    name: Optional[str] = None
    attention: Optional[PulseAttention] = None
    platforms: List[PulsePlatform] = field(default_factory=list)
    officialPosts: Optional[PulseOfficialPosts] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseSocialProduct":
        return _parse_nested(
            cls, data,
            attention=PulseAttention,
            platforms=PulsePlatform,
            officialPosts=PulseOfficialPosts,
        )


@dataclass
class PulseAccountMetric(APIModel):
    metric: Optional[str] = None
    value: Optional[float] = None
    change: Optional[float] = None  # Percent: 12.0 means 12 percent.


@dataclass
class PulseAccount(APIModel):
    platform: Optional[str] = None
    handle: Optional[str] = None
    asOf: Optional[str] = None  # ISO calendar day, YYYY-MM-DD.
    metrics: List[PulseAccountMetric] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "PulseAccount":
        return _parse_nested(cls, data, metrics=PulseAccountMetric)


@dataclass
class PulseCompanySocial(APIModel):
    company: Optional[PulseCompany] = None
    asOf: Optional[str] = None  # ISO calendar day, YYYY-MM-DD.
    window: Optional[str] = None
    attention: Optional[PulseAttention] = None
    products: List[PulseSocialProduct] = field(default_factory=list)
    accounts: List[PulseAccount] = field(default_factory=list)
    links: Optional[PulseLinks] = None
    meta: Optional[PulseMeta] = None
    officialPosts: Optional[PulseOfficialPosts] = None
    isPreview: Optional[bool] = None
    previewReason: Optional[str] = None
    withheldFields: Optional[List[str]] = None
    upgrade: Optional[UpgradeHint] = None
    sampleCompany: Optional[bool] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseCompanySocial":
        return _parse_nested(
            cls, data,
            company=PulseCompany,
            attention=PulseAttention,
            products=PulseSocialProduct,
            accounts=PulseAccount,
            links=PulseLinks,
            meta=PulseMeta,
            officialPosts=PulseOfficialPosts,
        )


@dataclass
class PulseEntityRow(APIModel):
    urlSlug: Optional[str] = None
    name: Optional[str] = None
    type: Optional[str] = None
    parentTicker: Optional[str] = None
    parentListingCoverage: Optional[str] = None
    parentListing: Optional[str] = None
    mentionsDaily: List[float] = field(default_factory=list)
    mentions7d: Optional[float] = None
    mentionsPrior7d: Optional[float] = None
    wow: Optional[float] = None  # Fraction, not a percent: 1.27 means 127 percent.
    appReviewCount7d: Optional[int] = None
    appRating: Optional[float] = None
    sentiment: Optional[float] = None
    sentimentDelta7d: Optional[float] = None
    unpricedAttention: Optional[bool] = None
    description: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseEntityRow":
        return _parse_nested(cls, data)


@dataclass
class PulseEntities(APIModel):
    asOf: Optional[str] = None  # ISO 8601 timestamp, UTC.
    windowDays: Optional[int] = None
    meta: Optional[PulseMeta] = None
    rows: List[PulseEntityRow] = field(default_factory=list)
    isPreview: Optional[bool] = None
    previewReason: Optional[str] = None
    withheldFields: Optional[List[str]] = None
    upgrade: Optional[UpgradeHint] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseEntities":
        return _parse_nested(cls, data, meta=PulseMeta, rows=PulseEntityRow)


@dataclass
class PulseUnpricedAttention(APIModel):
    urlSlug: Optional[str] = None
    name: Optional[str] = None
    flaggedOn: Optional[str] = None


@dataclass
class PulseStockProducts(APIModel):
    asOf: Optional[str] = None  # ISO 8601 timestamp, UTC.
    ticker: Optional[str] = None
    name: Optional[str] = None
    windowDays: Optional[int] = None
    priceChange7d: Optional[float] = None  # Fraction, not a percent: -0.024 means -2.4 percent.
    meta: Optional[PulseMeta] = None
    unpricedAttention: List[PulseUnpricedAttention] = field(default_factory=list)
    products: List[PulseEntityRow] = field(default_factory=list)
    isPreview: Optional[bool] = None
    previewReason: Optional[str] = None
    withheldFields: Optional[List[str]] = None
    upgrade: Optional[UpgradeHint] = None
    sampleCompany: Optional[bool] = None

    @classmethod
    def from_dict(cls, data: dict) -> "PulseStockProducts":
        return _parse_nested(
            cls, data,
            meta=PulseMeta,
            unpricedAttention=PulseUnpricedAttention,
            products=PulseEntityRow,
        )


@dataclass
class PulseDiscoveryRow(APIModel):
    name: Optional[str] = None
    relation: Optional[str] = None
    state: Optional[str] = None
    discoveredOn: Optional[str] = None
    confidence: Optional[float] = None
    mentionCount: Optional[int] = None
    distinctDocCount: Optional[int] = None
    groundingTier: Optional[str] = None
    parentName: Optional[str] = None
    parentTicker: Optional[str] = None
    parentListingCoverage: Optional[str] = None
    parentListing: Optional[str] = None
    urlSlug: Optional[str] = None


@dataclass
class PulseDiscoveries(APIModel):
    asOf: Optional[str] = None  # ISO 8601 timestamp, UTC.
    meta: Optional[PulseMeta] = None
    rows: List[PulseDiscoveryRow] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "PulseDiscoveries":
        return _parse_nested(cls, data, meta=PulseMeta, rows=PulseDiscoveryRow)


@dataclass
class EntityReference(APIModel):
    name: Optional[str] = None
    urlSlug: Optional[str] = None
    type: Optional[str] = None
    ticker: Optional[str] = None
    listingCoverage: Optional[str] = None
    listing: Optional[str] = None


@dataclass
class EntityModelLine(APIModel):
    name: Optional[str] = None
    urlSlug: Optional[str] = None
    introduced: Optional[str] = None
    retired: Optional[str] = None


@dataclass
class EntityRole(APIModel):
    role: Optional[str] = None
    since: Optional[str] = None
    until: Optional[str] = None
    company: Optional[EntityReference] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EntityRole":
        return _parse_nested(cls, data, company=EntityReference)


@dataclass
class EntityFounding(APIModel):
    year: Optional[str] = None
    company: Optional[EntityReference] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EntityFounding":
        return _parse_nested(cls, data, company=EntityReference)


@dataclass
class EntityProfile(APIModel):
    about: Optional[str] = None
    aliases: Optional[List[str]] = None
    maker: Optional[EntityReference] = None
    family: Optional[EntityReference] = None
    introduced: Optional[str] = None
    retired: Optional[str] = None
    modelLines: Optional[List[EntityModelLine]] = None
    appStoreUrl: Optional[str] = None
    xHandle: Optional[str] = None
    roles: Optional[List[EntityRole]] = None
    founderOf: Optional[List[EntityFounding]] = None
    nationality: Optional[str] = None
    founded: Optional[str] = None
    headquarters: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EntityProfile":
        return _parse_nested(
            cls, data,
            maker=EntityReference,
            family=EntityReference,
            modelLines=EntityModelLine,
            roles=EntityRole,
            founderOf=EntityFounding,
        )


@dataclass
class EntityRelationProperties(APIModel):
    role: Optional[str] = None
    since: Optional[str] = None
    until: Optional[str] = None
    year: Optional[str] = None
    introduced: Optional[str] = None
    retired: Optional[str] = None


@dataclass
class EntityRelation(APIModel):
    type: Optional[str] = None
    direction: Optional[str] = None
    properties: Optional[EntityRelationProperties] = None
    via: Optional[EntityReference] = None

    @classmethod
    def from_dict(cls, data: dict) -> "EntityRelation":
        return _parse_nested(cls, data, properties=EntityRelationProperties, via=EntityReference)


@dataclass
class EntityDetailRow(APIModel):
    """The entity you asked for.

    Address it by ``urlSlug`` and label it with ``displayName``. ``id`` is written
    ``kb-person-65``.
    """

    _REMOVED = {
        "iconUrl": "Nothing replaces it: it was always empty.",
        "relation": "It is on the rows of 'relatedEntities'.",
    }

    id: Optional[str] = None
    displayName: Optional[str] = None
    type: Optional[str] = None
    urlSlug: Optional[str] = None
    relatedStock: Optional[str] = None
    title: Optional[str] = None
    category: Optional[str] = None
    listingCoverage: Optional[str] = None
    listing: Optional[str] = None
    appId: Optional[str] = None
    cik: Optional[str] = None  # SEC company number as 10-digit text; companies only.

    def __post_init__(self) -> None:
        self.id = _public_id(self.id)


@dataclass
class RelatedEntity(APIModel):
    """An entity tied to the one you asked for, with the ``relation`` between them.

    Address it by ``urlSlug`` and label it with ``displayName``.
    """

    _REMOVED = {
        "id": "Use 'urlSlug'.",
        "iconUrl": "Nothing replaces it: it was always empty.",
    }

    displayName: Optional[str] = None
    type: Optional[str] = None
    urlSlug: Optional[str] = None
    relatedStock: Optional[str] = None
    title: Optional[str] = None
    category: Optional[str] = None
    listingCoverage: Optional[str] = None
    listing: Optional[str] = None
    appId: Optional[str] = None
    relation: Optional[EntityRelation] = None

    @classmethod
    def from_dict(cls, data: dict) -> "RelatedEntity":
        return _parse_nested(cls, data, relation=EntityRelation)


@dataclass
class EntityDetail(APIModel):
    entity: Optional[EntityDetailRow] = None
    description: Optional[str] = None
    profile: Optional[EntityProfile] = None
    latestMetrics: Optional[Dict[str, float]] = None
    relatedEntities: List[RelatedEntity] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "EntityDetail":
        return _parse_nested(
            cls, data,
            entity=EntityDetailRow,
            profile=EntityProfile,
            relatedEntities=RelatedEntity,
        )


@dataclass
class WhatChangedBlock(APIModel):
    op: Optional[str] = None
    similarity: Optional[float] = None
    oldExcerpt: Optional[str] = None
    newExcerpt: Optional[str] = None
    oldParagraphs: Optional[int] = None
    newParagraphs: Optional[int] = None


@dataclass
class WhatChangedDiff(APIModel):
    blocks: List[WhatChangedBlock] = field(default_factory=list)
    paragraphsAdded: Optional[int] = None
    paragraphsRemoved: Optional[int] = None
    paragraphsModified: Optional[int] = None
    charsAdded: Optional[int] = None
    charsRemoved: Optional[int] = None
    changedRatio: Optional[float] = None
    noveltyRatio: Optional[float] = None
    topNewTerms: List[str] = field(default_factory=list)
    identical: Optional[bool] = None

    @classmethod
    def from_dict(cls, data: dict) -> "WhatChangedDiff":
        return _parse_nested(cls, data, blocks=WhatChangedBlock)


@dataclass
class WhatChangedFiling(APIModel):
    ticker: Optional[str] = None
    formType: Optional[str] = None
    accessionNo: Optional[str] = None
    filedAt: Optional[str] = None  # ISO calendar day, YYYY-MM-DD.
    reportDate: Optional[str] = None
    section: Optional[str] = None
    materialityScore: Optional[float] = None
    materialityLabel: Optional[str] = None
    noMaterialChanges: Optional[bool] = None
    edgarUrl: Optional[str] = None
    diff: Optional[WhatChangedDiff] = None

    @classmethod
    def from_dict(cls, data: dict) -> "WhatChangedFiling":
        return _parse_nested(cls, data, diff=WhatChangedDiff)


class WhatChanged(PreviewResult[List[WhatChangedFiling]]):
    """Filing comparisons in newest-first order, with the plan's preview metadata."""

    is_preview: bool
    preview_reason: Optional[str]
    total_count: Optional[int]
    sample_company: Optional[bool]
    upgrade: Optional[UpgradeHint]


if not TYPE_CHECKING:

    def __getattr__(name: str) -> Any:
        if name == "KBEntity":
            # An ImportError, so that ``from sentisense.types import KBEntity`` shows the message.
            raise ImportError(_removed_message(name, "Use 'OntologyEntity'."))
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
