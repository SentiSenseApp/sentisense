"""SentiSense API client."""

import errno
import math
import os
import random
import re
import socket
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Literal, Mapping, Optional, Sequence, Type, TypeVar, Union
from urllib.parse import quote, urlsplit

import requests

from sentisense.__about__ import __version__
from sentisense.exceptions import (
    AuthenticationError,
    DeepHistoryUnavailable,
    NetworkError,
    SentiSenseError,
    TemporarilyUnavailable,
    _raise_for_status,
)
from sentisense.types import (
    _public_id,
    _removed_message,
    _without,
    APIModel,
    EntityDetail,
    PulseCompanySocial,
    PulseDiscoveries,
    PulseEntities,
    PulseStockProducts,
    PulseTrending,
    WhatChanged,
    WhatChangedFiling,
    CalendarListResponse,
    ClusterBuy,
    CompanyKpis,
    CongressTrade,
    Document,
    DossierAllowance,
    EarningsCalendar,
    EarningsReactions,
    EarningsStatistics,
    EarningsQuarter,
    EarningsSummariesResult,
    DocumentSearchResponse,
    EntitySearchResult,
    EventCounts,
    FundamentalsPeriod,
    EtfAnalystAggregate,
    EtfHoldings,
    EtfInfo,
    EtfInsiderAggregate,
    EtfMembership,
    EtfQuote,
    EtfSentimentAggregate,
    HeadlineScores,
    HoldersHistory,
    Insight,
    InsiderActivity,
    InsiderTrade,
    InstitutionalBondFlow,
    InstitutionalFlow,
    InstitutionalFlows,
    InstitutionalOptionFlow,
    InstitutionHistory,
    KpiCoverage,
    KpiCoverageEntry,
    KpiSeries,
    KpiTypeEntry,
    MarketStatus,
    MarketSummary,
    MetricSlice,
    OptionsHistory,
    OptionsIntradayHistory,
    OptionsOverview,
    OptionsSummary,
    EtfScreenerResults,
    FeaturedScreen,
    PoliticianDetail,
    PoliticianSummary,
    PreviewResult,
    Quarter,
    RankedEarnings,
    RecentEarningsEntry,
    ScreenerFieldCatalog,
    ScreenerResults,
    SentimentBreadth,
    SentimentSectors,
    SimilarStock,
    StockDetail,
    StockGraph,
    StockImage,
    StockPrice,
    StockQuote,
    StockHoldersResult,
    StockRating,
    Story,
    IndexHistoryResponse,
    IndexListResponse,
    IndexSnapshot,
    TrackerListResponse,
    TrackerSnapshot,
    ActivistPosition,
    AISummary,
    AnalystAction,
    AnalystCall,
    AnalystCalledIt,
    AnalystConsensus,
    AnalystConsensusHistory,
    AnalystCoverage,
    AnalystEstimates,
    AnalystProfile,
    ChartDataPoint,
    FloatInfo,
    FundamentalsHistory,
    FundamentalsPe,
    FundamentalsStatement,
    HistoricalRevenue,
    InstitutionDetail,
    InstitutionList,
    MarketMood,
    MetricBaselines,
    MetricDimension,
    MetricDistribution,
    OntologyEntity,
    PoliticianDirectory,
    ServingMetric,
    ShortInterest,
    ShortVolume,
    StockEntity,
    StockProfile,
    StockSentiment,
    StoryDetail,
    TtmFundamentals,
)

_M = TypeVar("_M", bound=APIModel)


# Deep chart ranges ("10Y", "MAX") answer 202 while a cold stock's history is assembled.
# Retries are bounded: if the upstream is throttled the series will not arrive within any
# reasonable wait, and blocking a caller indefinitely is worse than raising.
_DEEP_HISTORY_ATTEMPTS = 3
_DEEP_HISTORY_FALLBACK_WAIT = 3.0

# Upper bounds on any server-supplied Retry-After. This client is synchronous, so the wait
# blocks the calling thread for its whole duration; without a ceiling a single oversized
# header value turns into an unbounded hang that looks like the process is wedged. Rate
# limiting gets the longer ceiling because a genuine limit window is legitimately minutes.
_MAX_DEEP_HISTORY_WAIT = 30.0
_MAX_RATE_LIMIT_WAIT = 120.0
_RATE_LIMIT_FALLBACK_WAIT = 60.0

# Statuses whose Retry-After the server sets deliberately, and we honour verbatim.
_RETRY_AFTER_STATUSES = frozenset({429, 503})

# Error code of the monthly-allowance 429. Unlike the per-minute limit it carries no
# Retry-After and does not clear until the next month, so retrying it only stalls the caller.
_QUOTA_EXCEEDED_CODE = "quota_exceeded"


# Failures where no usable HTTP response arrived, including a body cut off mid-read.
_NETWORK_ERRORS = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
)

# The connection or pool urllib3 names at the start of its messages, in each spelling its
# versions use: "HTTPSConnectionPool(host='...', port=443): ", "HTTPSConnection(host='...',
# port=443): " and "<urllib3.connection.HTTPSConnection object at 0x...>: ".
_POOL_PREFIX = re.compile(
    r"^(?:<[\w.]*Connection(?:Pool)?(?: object)?(?: at 0x[0-9a-fA-F]+)?>"
    r"|[\w.]*Connection(?:Pool)?\([^)]*\))(?: at 0x[0-9a-fA-F]+>)?:?\s*"
)


def _network_code(exc: BaseException) -> str:
    """A short name for a failure that got no response; see :class:`NetworkError`.

    DNS failures share the public code ``"ENOTFOUND"``, including a temporary
    ``EAI_AGAIN`` after the client exhausts its retries.
    """
    if isinstance(exc, requests.exceptions.Timeout):
        return "timeout"
    if isinstance(exc, requests.exceptions.ProxyError):
        return "proxy_error"
    if isinstance(exc, requests.exceptions.SSLError):
        return "ssl_error"
    for cause in _exception_chain(exc):
        if isinstance(cause, ConnectionRefusedError):
            return "ECONNREFUSED"
        if isinstance(cause, socket.gaierror):
            return "ENOTFOUND"
        if isinstance(cause, OSError) and isinstance(cause.errno, int):
            name = errno.errorcode.get(cause.errno)
            if name:
                # Windows names socket errors WSAECONNREFUSED and so on.
                name = name[3:] if name.startswith("WSAE") else name
                return "timeout" if name == "ETIMEDOUT" else name
    return "network_error"


def _is_temporary_dns_failure(exc: BaseException) -> bool:
    """Check the resolver error behind ENOTFOUND to decide whether to retry."""
    for cause in _exception_chain(exc):
        if isinstance(cause, socket.gaierror):
            return cause.errno == socket.EAI_AGAIN
    return False


_PROXY_ANSWER = re.compile(r"Tunnel connection failed: (\d{3})\b")


def _is_proxy_refusal(exc: BaseException) -> bool:
    """Whether a proxy answered and said no (403, 407, ...), which the next attempt will not change.

    A proxy that could not be reached, or that answered 5xx, may recover and is retried.
    """
    for cause in _exception_chain(exc):
        answer = _PROXY_ANSWER.search(str(cause)) if isinstance(cause, OSError) else None
        if answer:
            return answer.group(1).startswith("4")
    return False


def _exception_chain(exc: BaseException) -> List[BaseException]:
    """``exc`` and the exceptions behind it, outermost first, as requests and urllib3 nest them."""
    chain: List[BaseException] = []
    pending: List[BaseException] = [exc]
    while pending and len(chain) < 12:
        current = pending.pop(0)
        if any(current is seen for seen in chain):
            continue
        chain.append(current)
        inner = [getattr(current, "reason", None), getattr(current, "original_error", None)]
        inner.extend(current.args)
        inner.extend([current.__cause__, current.__context__])
        pending.extend(e for e in inner if isinstance(e, BaseException))
    return chain


def _network_reason(exc: BaseException) -> str:
    """The underlying reason for a failed request, without urllib3's pool and retry wrapping.

    ``requests`` wraps urllib3's error in a ``MaxRetryError`` whose text repeats the host and
    URL; the useful part is the error it names as the reason ("Failed to resolve ...",
    "Connection refused", "Tunnel connection failed: 403 Forbidden").
    """
    node: BaseException = exc
    for _ in range(3):
        inner = getattr(node, "reason", None)
        if not isinstance(inner, BaseException) and node.args and isinstance(node.args[0], BaseException):
            inner = node.args[0]
        if not isinstance(inner, BaseException):
            break
        node = inner
    parts = []
    for arg in node.args:
        if isinstance(arg, (str, BaseException)):
            text = _POOL_PREFIX.sub("", str(arg)).strip()
            if text and text not in parts:
                parts.append(text)
    reason = ": ".join(part.rstrip(".") if i < len(parts) - 1 else part for i, part in enumerate(parts))
    return reason or str(exc) or type(exc).__name__


def _wrap_request_exception(exc: Exception, url: str, attempts: int) -> SentiSenseError:
    """The SentiSense error to raise for a ``requests`` exception, with the reason in its message."""
    host = urlsplit(url).netloc or url
    if isinstance(exc, _NETWORK_ERRORS):
        code = _network_code(exc)
        lead = "Timed out waiting for" if code == "timeout" else "Could not reach"
        reason = _network_reason(exc)
        if code == "ENOTFOUND" and "resolve" not in reason.lower():
            reason = f"DNS lookup failed. {reason}"
        elif code == "ECONNREFUSED" and "refused" not in reason.lower():
            reason = f"Connection refused. {reason}"
        message = f"{lead} {host}: {reason}"
        if attempts > 1:
            message += f" (gave up after {attempts} attempts)"
        error = NetworkError(message, code=code)
        # Kept for handlers written for the raw requests error, which carried it.
        error.request = getattr(exc, "request", None)
        return error
    # Not a network failure (an invalid URL or header, too many redirects). Only health()
    # wraps these, so it can report them instead of raising.
    return SentiSenseError(f"Request to {host} failed: {exc}")


def _tracker_filter_param(value: Union[str, Mapping[str, str]]) -> str:
    """Serialize a tracker filter to the wire form ``key:value,key:value``.

    A string passes through unchanged. A mapping keeps its order, so
    ``{"state": "TX", "category": "local"}`` becomes ``"state:TX,category:local"``.
    """
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return ",".join(f"{key}:{val}" for key, val in value.items())
    raise TypeError("filter must be a string like 'state:TX' or a dict like {'state': 'TX'}")


def _segment(value: Any, name: str, *, strict: bool = False) -> str:
    """Percent-encode one URL path segment, so ``?``, ``#``, ``/``, ``%`` and spaces stay inside it.

    ``.`` and ``..`` cannot be held in one segment: URL handling collapses them and the
    request reaches another route. They raise ``ValueError`` naming the argument, before
    any request is made. Any other value is sent, an empty one included, and the API
    answers it. ``strict`` also rejects an empty or whitespace-only value.
    """
    text = str(_public_id(value))
    if text in (".", "..") or (strict and not text.strip()):
        rule = "empty, '.' or '..'" if strict else "'.' or '..'"
        raise ValueError(f"{name} must not be {rule}; got {text!r}")
    return quote(text, safe="")


# Keys 1.0.0 removed from responses that stay plain dictionaries, with what to use instead.
_EMPTY = "Nothing replaces it: it was always empty."
_ENTITY_ROW = {"id": "Use 'urlSlug'.", "iconUrl": _EMPTY}
_STATEMENT = {
    "sharesOutstanding": "Use 'weightedAverageSharesDiluted' or 'weightedAverageSharesBasic'.",
    "source": "Use 'lineSources'.",
    "dataSource": "Use 'lineSources'.",
}
_BREAKDOWN_ROW = {"hierarchicalKey": "Use 'entityId'."}


def _entity_rows(rows: Any) -> List[Any]:
    """Entity rows, addressed by ``urlSlug``."""
    return [_without(row, _ENTITY_ROW) for row in rows or []]


def _breakdown(body: Any) -> Any:
    """A metrics breakdown with its entity ids in one spelling."""
    if not isinstance(body, dict):
        return body
    plain = {**body}
    if "kbEntityId" in plain:
        plain["kbEntityId"] = _public_id(plain["kbEntityId"])
    if isinstance(plain.get("entities"), list):
        plain["entities"] = [_without(row, _BREAKDOWN_ROW) for row in plain["entities"]]
        for row in plain["entities"]:
            if "entityId" in row:
                row["entityId"] = _public_id(row["entityId"])
    return plain


def _is_quota_exceeded(response: "requests.Response") -> bool:
    """Whether a 429 is the monthly allowance rather than the per-minute limit.

    A body that is not a JSON object, or has no error code, answers ``False`` and keeps
    the normal retry behaviour.
    """
    if response.status_code != 429:
        return False
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("error") == _QUOTA_EXCEEDED_CODE


def _retry_after_seconds(
    response: "requests.Response",
    default: float = _DEEP_HISTORY_FALLBACK_WAIT,
    max_wait: Optional[float] = _MAX_DEEP_HISTORY_WAIT,
) -> float:
    """Seconds to wait before retrying, from ``Retry-After`` when present.

    The result is clamped to ``[0.5, max_wait]``, or only floored when ``max_wait`` is
    ``None``, which callers use when they need the server's real figure to decide with. ``Retry-After`` may legally carry an
    HTTP-date instead of a number of seconds, and ``float()`` also accepts ``"nan"`` and
    ``"inf"``, so anything that is not a finite number falls back to ``default`` rather
    than raising or producing a nonsense sleep.
    """
    raw = response.headers.get("Retry-After")
    if not raw:
        return default
    try:
        seconds = float(raw)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(seconds):
        return default
    floored = max(0.5, seconds)
    return floored if max_wait is None else min(floored, max_wait)


@dataclass(frozen=True)
class HealthStatus:
    """What :meth:`SentiSenseClient.health` found: whether the API answered and took the key.

    Built by the client, not parsed from a response. ``ok`` is ``True`` only when the API
    answered and accepted the key.
    """

    ok: bool
    """The API answered and accepted the key."""
    reachable: bool
    """An HTTP response arrived, whatever its status. ``False`` means the request never got
    one: see ``error`` for the reason (DNS, refused connection, proxy, TLS or timeout)."""
    key_valid: Optional[bool]
    """``True`` when the API accepted the key, ``False`` when it refused it (401 or 403), and
    ``None`` when the response says nothing about the key: no response, a 429, or a server
    error."""
    status_code: Optional[int]
    """The HTTP status of the response, or ``None`` when none arrived."""
    latency_ms: int
    """Milliseconds from sending the request to the response or the failure."""
    error: Optional[SentiSenseError] = None
    """The error the same request would have raised from any other method, such as a
    :class:`~sentisense.exceptions.NetworkError` or an
    :class:`~sentisense.exceptions.AuthenticationError`; ``None`` when ``ok``."""


class SentiSenseClient:
    """Official Python client for the SentiSense market intelligence API.

    Temporary DNS failures (``EAI_AGAIN``) retry up to ``max_retries`` times, three by
    default. Unknown hosts (``EAI_NONAME``), refused connections and a proxy's refusal
    (403, 407) fail immediately.

    Usage::

        from sentisense import SentiSenseClient

        client = SentiSenseClient("your-api-key")
        price = client.get_stock_price("AAPL")
    """

    BASE_URL = "https://app.sentisense.ai"

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 3,
    ):
        # An explicit non-empty key wins; otherwise fall back to the environment.
        api_key = api_key or os.environ.get("SENTISENSE_API_KEY")
        if not api_key:
            raise AuthenticationError(
                "No API key provided. Pass api_key to SentiSenseClient or set the "
                "SENTISENSE_API_KEY environment variable. Get a free key at "
                "https://app.sentisense.ai/get-api-key"
            )
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({
            "X-SentiSense-API-Key": api_key,
            "User-Agent": f"sentisense-python/{__version__}",
        })

    if not TYPE_CHECKING:

        def __getattr__(self, name: str) -> Any:
            if name == "get_popular_kb_entities":
                raise AttributeError(_removed_message(name, "Use 'get_popular_entities()'."))
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")

    # ── Private HTTP helpers ────────────────────────────────────

    def _url(self, path: str) -> str:
        if path.startswith("http"):
            return path
        return f"{self.base_url}{path}"

    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        url = self._url(path)
        for attempt in range(self.max_retries + 1):
            try:
                resp = getattr(self.session, method)(url, **kwargs)
            except _NETWORK_ERRORS as exc:
                failure = _wrap_request_exception(exc, url, attempt + 1)
                if failure.code == "ECONNREFUSED" or attempt >= self.max_retries:
                    raise failure from exc
                if failure.code == "ENOTFOUND" and not _is_temporary_dns_failure(exc):
                    raise failure from exc
                if failure.code == "proxy_error" and _is_proxy_refusal(exc):
                    raise failure from exc
                time.sleep(min(1.0 * (2 ** attempt), 60.0) + random.random())
                continue
            if resp.ok:
                return resp
            if _is_quota_exceeded(resp):
                # The monthly allowance is spent: no wait inside this process will clear it.
                # Raise at once with the server's message, which says when it resets.
                _raise_for_status(resp)
            is_retryable = resp.status_code == 429 or resp.status_code >= 500
            if is_retryable and attempt < self.max_retries:
                if resp.status_code in _RETRY_AFTER_STATUSES:
                    # 503 carries Retry-After for the same reason 429 does: the server knows
                    # when it will have capacity and we do not. Backing off on our own guess
                    # instead would retry into a server that is still saturated.
                    raw_delay = _retry_after_seconds(
                        resp,
                        default=_RATE_LIMIT_FALLBACK_WAIT,
                        max_wait=None,
                    )
                    if raw_delay > _MAX_RATE_LIMIT_WAIT:
                        # Retrying early would just spend another request against a server
                        # that told us it is not ready. Hand the caller the delay so a batch
                        # job can keep what it already fetched and resume later.
                        raise TemporarilyUnavailable(
                            "Server asked for a "
                            f"{raw_delay:.0f}s wait, longer than this client's "
                            f"{_MAX_RATE_LIMIT_WAIT:.0f}s budget",
                            retry_after=raw_delay,
                        )
                    delay = raw_delay
                else:
                    delay = min(1.0 * (2 ** attempt), 60.0) + random.random()
                time.sleep(delay)
                continue
            _raise_for_status(resp)
        raise SentiSenseError("All retries exhausted")

    def _get(self, path: str, **kwargs: Any) -> requests.Response:
        return self._request("get", path, **kwargs)

    def _post(self, path: str, **kwargs: Any) -> requests.Response:
        return self._request("post", path, **kwargs)

    def _put(self, path: str, **kwargs: Any) -> requests.Response:
        return self._request("put", path, **kwargs)

    def _delete(self, path: str, **kwargs: Any) -> requests.Response:
        return self._request("delete", path, **kwargs)

    # ── Response parsing helpers ─────────────────────────────────

    def _parse(self, json_data: Any, cls: Type[_M]) -> _M:
        """Parse a JSON response into a typed model."""
        return cls.from_dict(json_data)

    def _parse_list(self, json_data: Any, cls: Type[_M]) -> List[_M]:
        """Parse a JSON array into a list of typed models."""
        return [cls.from_dict(item) for item in json_data]

    def _unwrap(
        self,
        json_data: dict,
        *,
        item_cls: Optional[Type[_M]] = None,
        list_cls: Optional[Type[_M]] = None,
    ) -> PreviewResult:
        """Auto-unwrap the preview envelope and parse into typed models.

        PRO-gated endpoints return ``{isPreview, previewReason, data}``, plus
        ``totalCount`` on preview responses and on paged endpoints, ``upgrade``
        on previews only, and ``dossierAllowance`` on a free key's options summary.
        This strips the envelope, parses ``data``, and returns a
        :class:`~sentisense.types.PreviewResult` with ``.is_preview``,
        ``.preview_reason``, ``.total_count``, ``.upgrade``, ``.sample_company`` and
        ``.dossier_allowance`` metadata, plus ``.withheld_fields`` on Free previews.
        """
        is_preview = json_data.get("isPreview", False)
        preview_reason = json_data.get("previewReason")
        total_count = json_data.get("totalCount")
        upgrade = json_data.get("upgrade")
        sample_company = json_data.get("sampleCompany")
        allowance = json_data.get("dossierAllowance")
        dossier_allowance = (
            DossierAllowance.from_dict(allowance) if isinstance(allowance, dict) else None
        )
        data = json_data.get("data", json_data)

        if list_cls is not None and isinstance(data, list):
            parsed = [list_cls.from_dict(item) for item in data]
        elif item_cls is not None and isinstance(data, dict):
            parsed = item_cls.from_dict(data)
        else:
            parsed = data

        return PreviewResult(
            parsed, is_preview, preview_reason, total_count, upgrade, sample_company,
            dossier_allowance, withheld_fields=json_data.get("withheldFields"),
        )

    # ── Stock endpoints ─────────────────────────────────────────

    def get_stock_price(self, ticker: str) -> StockPrice:
        """Get the latest stock price for a single ticker, delayed 15 minutes.

        ``currentPrice`` is always the regular-session price (last trade during RTH,
        most recent regular-session close otherwise). During pre-market and after-hours
        the response includes a nested ``extendedHours`` object with the live extended-hours
        price plus its change vs ``currentPrice``::

            {"session": "pre" | "post", "price": float, "change": float, "changePercent": float}

        The ``extendedHours`` field is absent (``None``) during RTH, overnight, and weekends.
        """
        return self._parse(self._get("/api/v1/stocks/price", params={"ticker": ticker}).json(), StockPrice)

    def get_stock_quote(self, ticker: str) -> StockQuote:
        """Get aggregate quote snapshot for a ticker.

        Returns the latest price, today OHLC, 52-week range, market cap, P/E,
        EPS TTM, and dividend yield in a single call. All fields except
        ``ticker`` may be ``None`` when upstream data is unavailable.

        ``currentPrice`` is always the regular-session price. During pre-market and
        after-hours, the response includes a nested ``extendedHours`` object; see
        :meth:`get_stock_price` for the shape.

        A fund ticker also gets a quote here, without AUM, NAV or expense ratio. When
        the ETF endpoints cover the fund, ``seeInstead`` lists the fund quote's path;
        use :meth:`get_etf_quote` for those.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).
        """
        return self._parse(self._get(f"/api/v1/stocks/{_segment(ticker, 'ticker')}/quote").json(), StockQuote)

    def get_stock_prices(self, tickers: List[str]) -> List[StockPrice]:
        """Get the latest stock prices for multiple tickers, delayed 15 minutes.

        See :meth:`get_stock_price` for the per-ticker payload shape including the
        nested ``extendedHours`` object during pre/post sessions.
        """
        return self._parse_list(self._get("/api/v1/stocks/prices", params={"tickers": ",".join(tickers)}).json(), StockPrice)

    def get_stock_profile(self, ticker: str) -> StockProfile:
        """Get company profile for a stock.

        A stock that has stopped trading, or is scheduled to, also carries
        ``listingStatus``, ``delistedDate`` and ``delistingReason``; see
        :class:`~sentisense.types.StockPrice` for what those values mean.

        For a tracked ETF ticker the profile may also carry ``imageUrl``, the
        same curated landscape card returned by :meth:`list_etfs`. It is
        separate from ``logoUrl`` and ``iconUrl``, which are square branding
        marks, and is absent when no curated image is assigned.

        A company with more than one separately listed share class carries
        ``shareClasses``, a list of ``{"ticker", "primary"}`` dicts, primary
        first (``BRK.B`` then ``BRK.A``); the list is the same whichever class
        you request. It is absent otherwise. :class:`~sentisense.types.ShareClass`
        types one entry.
        """
        return self._get(f"/api/v1/stocks/{_segment(ticker, 'ticker')}/profile").json()

    def get_stock_images(
        self, tickers: List[str], forced: bool = False
    ) -> Dict[str, StockImage]:
        """Get icon and logo URLs for several tickers in one call.

        Returns a dict keyed by ticker, each value a :class:`StockImage` with
        ``iconUrl`` and ``logoUrl``. ``GET`` a URL to receive the image bytes; the image
        fetch needs no API key, so a URL works directly in an ``<img src>`` tag.

        An ETF has no company branding, so its entry carries only ``iconUrl``, the image
        of its fund family. A ticker with no image at all is absent from the dict, so
        read entries with ``.get(ticker)``. Keys are spelled as you passed them, so
        ``"msft"`` comes back under ``"msft"``.

        URLs change when brand assets are refreshed. Re-read them from this method
        rather than storing them long term.

        Args:
            tickers: Ticker symbols, up to 600 per call (e.g. ``["AAPL", "NVDA"]``).
            forced: ``True`` bypasses the cache. Default ``False``.
        """
        params: Dict[str, Any] = {"tickers": ",".join(tickers)}
        if forced:
            params["forced"] = True
        data = self._get("/api/v1/stocks/images", params=params).json()
        return {ticker: StockImage.from_dict(urls) for ticker, urls in (data or {}).items()}

    def get_stock_descriptions(
        self, tickers: List[str], forced: bool = False
    ) -> Dict[str, StockProfile]:
        """Get company profiles for several tickers in one call.

        Returns a dict keyed by ticker. Each value is a company profile with branding,
        market cap and sector, as a plain dict like :meth:`get_stock_profile` returns.
        A ticker with no profile is absent from the dict, so read entries with
        ``.get(ticker)``. Keys are spelled as you passed them.

        Args:
            tickers: Ticker symbols (e.g. ``["AAPL", "MSFT"]``).
            forced: ``True`` bypasses the cache. Default ``False``.
        """
        params: Dict[str, Any] = {"tickers": ",".join(tickers)}
        if forced:
            params["forced"] = True
        return self._get("/api/v1/stocks/descriptions", params=params).json()

    def get_stock_sentiment(self, ticker: str) -> PreviewResult[StockSentiment]:
        """Get the headline sentiment picture for a stock in one call.

        Returns the SentiSense Score with its 30-day regime (``sentisenseScore``,
        ``sentisenseScoreAvg30d``, ``sentisenseScoreDelta30d``, ``scoreLabel``,
        ``direction``, ``latestDirection``, ``trend``, ``scoreSparkline``), mention
        volume (``mentions``, ``mentionsAvg30d``, and ``socialDominance`` as a
        fraction where ``0.021`` means 2.1%), per-source tone in ``bySource``
        (``source``, ``direction``, ``mentionShare``, and ``value`` for the exact
        polarity in ``[-1, 1]``), plus ``relatedTickers``, ``drivers``, ``narrative``
        and ``faq``.

        ``mentionShare`` is a whole-number percent of the ticker's mentions, rounded
        per source. Each source's share is rounded independently, so the list sums to
        about 100 rather than exactly 100: 101 is common and is not a data error. Do
        not use the shares to reconstruct per-source counts.

        Note that ``mentionShare`` and ``socialDominance`` are in different units: the
        first is a percent, the second a fraction.

        ``sentisenseScore`` and ``latestDirection`` are today's reading, and both are
        ``None`` until the day's first reading lands, mid-morning US Eastern (later at
        weekends). ``None`` there means no reading yet, never a Score of zero, so do not
        coerce it to 0. Meanwhile read ``sentisenseScoreAvg30d``, ``scoreLabel`` and
        ``direction``, which come from the 30-day average and are always present.

        Auto-unwrapped. Available in full on every API-key tier.

        Use :meth:`get_metrics` with ``metric_type="sentiment"`` instead when you
        need a time series over a specific window rather than the headline read.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).

        Raises:
            NotFoundError: The ticker has no sentiment coverage.
        """
        return self._unwrap(
            self._get(f"/api/v1/stocks/{_segment(ticker, 'ticker')}/sentiment").json(),
        )

    def get_stock_entities(self, ticker: str) -> List[StockEntity]:
        """Get the tracked entities related to a stock (executives, products, organizations).

        Each entry carries ``urlSlug`` (the entity's public handle, e.g.
        ``"Tim-Cook"``), ``displayName``, ``type`` ("PERSON", "PRODUCT", ...),
        ``relatedStock``, and the nullable ``title`` and ``category``.
        A product with a tracked companion app also carries ``appId``.
        Pass ``urlSlug`` to :meth:`get_metrics` to pull an entity's time series.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).
        """
        rows = self._get(f"/api/v1/stocks/{_segment(ticker, 'ticker')}/entities").json()
        return _entity_rows(rows)

    def get_what_changed(
        self, ticker: str, *, form: Optional[Literal["10-K", "10-Q"]] = None,
        limit: Optional[int] = None,
    ) -> WhatChanged:
        """Compare the Risk Factors text of a company's SEC filings, each with the one before it.

        Every row sets one 10-K or 10-Q against the previous filing of the same form,
        newest first: how much the section changed, and excerpts of the passages added,
        removed or rewritten. Pass ``form`` to keep one form and ``limit`` for 1 to 12
        filings (default 4).

        ``diff`` is ``None`` on a free preview and on the earliest filing held for a form.
        A ticker outside coverage returns an empty list, not an error.
        """
        params: Dict[str, Any] = {}
        if form is not None:
            params["form"] = form
        if limit is not None:
            params["limit"] = limit
        body = self._get(
            f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker', strict=True)}/what-changed",
            params=params,
        ).json()
        result = self._unwrap(body, list_cls=WhatChangedFiling)
        return WhatChanged(
            result.data, result.is_preview, result.preview_reason, result.total_count,
            result.upgrade, result.sample_company, withheld_fields=result.withheld_fields,
        )

    def get_stock_graph(self, ticker: str, depth: int = 1, cap: int = 75) -> StockGraph:
        """Get the ontology graph around a stock: its people, products and peers.

        Returns a :class:`~sentisense.types.StockGraph` with typed ``nodes``
        (``slug``, ``displayName``, ``type``), typed ``edges`` (``source``, ``target``,
        ``type``, ``direction``, ``properties``), ``groups`` that bucket node slugs by
        role (``people``, ``products``, ``productFamilies``, ``peers``,
        ``organizations``, ``publishers``, ``topics``) and ``counts``.

        Every identifier is a slug, the same ``urlSlug`` handle :meth:`get_metrics`
        accepts, so any node can be passed straight to the metrics endpoints.

        Edge ``properties`` are string-valued and depend on the edge type: a ``LEADS``
        edge can carry ``role`` and ``since``, a ``FOUNDED`` edge ``year``. Most edges
        carry none, so read keys with ``.get()``.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``). Upper-cased for you.
            depth: Traversal depth, 1 or 2. Depth 2 also follows the neighbours' own
                links. Other values are rejected by the API.
            cap: Maximum number of non-root nodes to return, 1 to 200. The root is
                always included in addition. ``truncated`` is true on the response
                when the cap cut the traversal short.

        Raises:
            NotFoundError: The ticker has no curated graph.
        """
        return StockGraph.from_dict(
            self._get(
                f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/graph",
                params={"depth": depth, "cap": cap},
            ).json()
        )

    def get_stock_ai_summary(self, ticker: str, depth: str = "basic") -> AISummary:
        """Get the curated AI research report for a stock.

        Returns a flat object, not a preview envelope: ``ticker``, ``companyName``,
        ``status`` ("READY", "NOT_AVAILABLE" or "ERROR"), ``statusReason`` (set on the
        latter two only), ``reportType``, ``version`` (the report date encoded as a
        ``yymmdd`` integer, e.g. ``260520``), ``lastUpdated`` (epoch **milliseconds**,
        not seconds like the timestamps elsewhere in this SDK), ``sections`` (a map of
        section name to ``{"content": ..., "directives": [...]}``) and ``sectionOrder``.

        Both depths return ``sections`` and ``sectionOrder``, so their presence does not
        tell you which report you got. Read ``reportType`` instead: ``"SUMMARY"`` for
        ``depth="basic"``, ``"FULL"`` for ``depth="deep"``.

        ``depth="deep"`` additionally carries ``moatRating`` (0 to 10, ``None`` if the
        ticker has not been assessed) and ``aiDisruptionRisk`` ("Low", "Medium", "High"
        or "Critical", likewise nullable). It consumes one report view per call on
        metered tiers; ``depth="basic"`` does not.

        A ticker with no published report answers ``200`` with ``status`` of
        ``"NOT_AVAILABLE"`` rather than raising, so branch on ``status`` before reading
        ``sections``.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).
            depth: ``"basic"`` for the one-paragraph summary (default), or ``"deep"``
                for the full report.

        Raises:
            RateLimitError: The account's monthly report views are exhausted
                (``code == "quota_exceeded"``). It is raised on the first response,
                without retrying, and its message says when the allowance resets.
                Per-minute rate limiting shares the ``429`` status
                (``code == "rate_limit_exceeded"``) and is retried first.
        """
        return self._get(
            f"/api/v1/stocks/{_segment(ticker, 'ticker')}/ai-summary",
            params={"depth": depth},
        ).json()

    def get_stock_metrics_breakdown(
        self, ticker: str, metric_type: str, start_time: int, end_time: int
    ) -> Dict[str, Any]:
        """Get a stock's sentiment or mention metrics broken down by entity over a window.

        Returns the response as a plain dict. Its entity ids are written ``kb-person-65``.

        Args:
            ticker: Stock ticker symbol (e.g. ``"AAPL"``).
            metric_type: Metric to break down, e.g. ``"sentiment"`` or ``"mentions"``.
            start_time: Start of the window as epoch milliseconds. Required by the API.
            end_time: End of the window as epoch milliseconds. Required by the API.

        Raises:
            NotFoundError: SentiSense does not track the ticker.
        """
        body = self._get(
            f"/api/v1/stocks/{_segment(ticker, 'ticker')}/metrics/{_segment(metric_type, 'metric_type')}/breakdown",
            params={"startTime": start_time, "endTime": end_time},
        ).json()
        return _breakdown(body)

    def get_similar_stocks(self, ticker: str, limit: int = 5) -> List[SimilarStock]:
        """Get peer/similar stocks with current prices.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).
            limit: Maximum number of results (default 5).
        """
        return self._parse_list(self._get(f"/api/v1/stocks/{_segment(ticker, 'ticker')}/similar", params={"limit": limit}).json(), SimilarStock)

    def get_stock_etfs(self, ticker: str, limit: Optional[int] = None) -> List[EtfMembership]:
        """List the ETFs that hold a stock, heaviest weight first.

        Returns a bare list of :class:`EtfMembership` rows, not a preview envelope, on
        every tier. Each row carries ``etfTicker``, ``etfName``, ``weightPct`` (the
        stock's weight in that fund as a percentage, 0 to 100, so ``7.1`` means 7.1%)
        and ``asOfDate`` (the ISO date of that fund's holdings file, ``None`` when
        unknown). The date is per fund, so rows in one response can carry different
        dates. For a company with several listed share classes (GOOGL and GOOG, BRK.B
        and BRK.A) ``weightPct`` is the combined weight of all the classes in that fund,
        and every class returns the same rows.

        Rows are sorted by ``weightPct`` descending, then ``etfTicker`` ascending. A
        ticker no tracked fund holds, or an unknown ticker, returns ``[]`` rather than
        raising. Only funds SentiSense tracks with a holdings file are searched, and
        some funds' holdings are partial, so the list is not every fund in the market.

        Counts against the monthly quota like other data endpoints.

        Args:
            ticker: Stock ticker symbol (e.g., ``"NVDA"``). Case-insensitive.
            limit: Return at most this many rows. Omit it, or pass ``0`` or a negative
                number, to get every row.
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        return self._parse_list(
            self._get(f"/api/v1/stocks/{_segment(ticker, 'ticker')}/etfs", params=params).json(), EtfMembership
        )

    def get_stock_chart(self, ticker: str, timeframe: str = "1M") -> List[ChartDataPoint]:
        """Get OHLCV chart data for a stock.

        Returns a bare list of bars, oldest first. There is no wrapper object, so
        index it (``bars[-1]["close"]``) or iterate it; do not subscript it by
        field name.

        Args:
            ticker: Stock ticker symbol.
            timeframe: Chart timeframe. One of "1D", "5D", "1W", "1M", "3M", "6M",
                "1Y", "5Y", "10Y", "MAX". "MAX" returns the full available history
                (up to ~26 years). "10Y" and "MAX" are split- and dividend-adjusted;
                every shorter range, "5Y" included, is split-adjusted only, so the
                same historical day can carry a different close depending on which
                timeframe you asked for. "ALL" is a legacy alias of "5Y" and still
                accepted.

        Each bar carries: ``timestamp`` (Unix ms), ``date`` (display string), ``open``,
        ``high``, ``low``, ``close``, ``volume``, ``session`` ("pre" / "regular" /
        "post" for intraday timeframes; ``None`` for daily and weekly bars), and
        ``adjusted``.

        ``adjusted`` is always ``True``: every bar is restated to the stock's current
        share count rather than served as it printed at the time. It matters most for
        ``volume``. On a stock that has split several times, older bars can report share
        counts many times the raw prints of the day, because each share of the day has
        since become several, and that restatement is why an old bar can dwarf a recent
        one with no bug involved.

        The deep ranges ("10Y", "MAX") answer ``202`` while a rarely-requested stock's
        history is still being assembled. This method retries that automatically,
        honouring ``Retry-After``, and raises :class:`DeepHistoryUnavailable` if the
        series is still not ready. It never returns a shorter range in place of the one
        you asked for, so a successful call always carries the requested timeframe.
        """
        for attempt in range(_DEEP_HISTORY_ATTEMPTS):
            response = self._get(
                "/api/v1/stocks/chart",
                params={"ticker": ticker, "timeframe": timeframe},
            )
            if response.status_code != 202:
                return response.json()
            if attempt == _DEEP_HISTORY_ATTEMPTS - 1:
                break
            time.sleep(_retry_after_seconds(response))
        raise DeepHistoryUnavailable(
            f"Deep history for {ticker} ({timeframe}) is still being assembled. "
            "Retry in a few seconds."
        )

    def get_all_stocks(self) -> List[str]:
        """Get all available stock tickers."""
        return self._get("/api/v1/stocks").json()

    def get_all_stocks_detailed(self) -> List[StockDetail]:
        """Get all stocks with company names and entity IDs.

        The primary class's row of a multi-class company carries
        ``shareClasses``; see :class:`~sentisense.types.StockDetail`.
        """
        return self._parse_list(self._get("/api/v1/stocks/detailed").json(), StockDetail)

    def get_popular_stocks(self) -> List[str]:
        """Get the tickers of popular stocks."""
        return self._get("/api/v1/stocks/popular").json()

    def get_popular_stocks_detailed(self) -> List[StockDetail]:
        """Get popular stocks with company names and entity IDs.

        Rows have the same shape as :meth:`get_all_stocks_detailed`.
        """
        return self._parse_list(self._get("/api/v1/stocks/popular/detailed").json(), StockDetail)

    def get_market_status(self) -> MarketStatus:
        """Get current market status (open/closed)."""
        return self._parse(self._get("/api/v1/stocks/market-status").json(), MarketStatus)

    def health(self) -> HealthStatus:
        """Check that the API answers and accepts this client's key, without raising.

        Sends one request, with no retries, to ``GET /api/v1``, the API's key check, using
        this client's key, base URL, proxy settings and timeout, and reports what happened
        instead of raising::

            status = client.health()
            if not status.ok:
                print(status.error)

        ``reachable`` says whether any HTTP response arrived, ``key_valid`` whether the key
        was accepted (``None`` when the response says nothing about it), and ``error`` holds
        the exception any other method would have raised, such as a :class:`NetworkError`
        carrying the DNS, connection, proxy or TLS reason. The call does not count toward the
        monthly allowance; the per-minute limit still applies.
        """
        url = self._url("/api/v1")
        started = time.monotonic()

        def elapsed_ms() -> int:
            return int(round((time.monotonic() - started) * 1000))

        try:
            resp = self.session.get(url, timeout=self.timeout)
        except Exception as exc:  # noqa: BLE001 - health() reports every failure, never raises
            if isinstance(exc, requests.exceptions.RequestException):
                error = _wrap_request_exception(exc, url, attempts=1)
            else:
                # Raised before any request was sent, such as a CA bundle path that does
                # not exist (REQUESTS_CA_BUNDLE).
                error = SentiSenseError(f"Request to {urlsplit(url).netloc} failed: {exc}")
            error.__cause__ = exc
            # A redirect loop is the one request failure that did get responses.
            last = getattr(exc, "response", None)
            return HealthStatus(
                ok=False, reachable=last is not None, key_valid=None,
                status_code=getattr(last, "status_code", None),
                latency_ms=elapsed_ms(), error=error,
            )
        latency_ms = elapsed_ms()
        if resp.ok:
            try:
                resp.json()
            except ValueError as exc:
                # A 2xx that is not the API's JSON: a captive portal, a proxy page, or a
                # base_url that points at some other site.
                bad_body = SentiSenseError(
                    f"{urlsplit(url).netloc} answered {resp.status_code} with a body that is "
                    "not the API's JSON; check base_url and any proxy",
                    status_code=resp.status_code,
                    response=resp,
                )
                bad_body.__cause__ = exc
                return HealthStatus(
                    ok=False, reachable=True, key_valid=None, status_code=resp.status_code,
                    latency_ms=latency_ms, error=bad_body,
                )
            return HealthStatus(
                ok=True, reachable=True, key_valid=True, status_code=resp.status_code,
                latency_ms=latency_ms,
            )
        try:
            _raise_for_status(resp)
        except SentiSenseError as exc:
            failure: Optional[SentiSenseError] = exc
        else:  # pragma: no cover - a non-2xx response always raises
            failure = None
        return HealthStatus(
            ok=False,
            reachable=True,
            key_valid=False if isinstance(failure, AuthenticationError) else None,
            status_code=resp.status_code,
            latency_ms=latency_ms,
            error=failure,
        )

    def get_fundamentals(
        self,
        ticker: str,
        timeframe: str = "quarterly",
        fiscal_period: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> FundamentalsStatement:
        """Get fundamental financial data for a stock.

        Returns one reporting period: income statement, balance sheet, and cash
        flow line items, keyed camelCase as on the wire.

        Currency: figures are **as reported in the filer's own currency**, never
        converted to US dollars. Foreign companies listed as ADRs file in their
        home currency (KRW, JPY, EUR, ...) while their listed share price is in
        USD. The optional ``reportedCurrency`` key ("USD", "KRW", ...) names the
        currency; when absent it is unknown, not implicitly USD. For non-USD
        filers the API serves ``peRatio`` / ``psRatio`` / ``pbRatio`` as ``None``
        on purpose (a USD price over a home-currency per-share figure is a unit
        mismatch); do not recompute them client-side.

        Cash-flow keys worth knowing, since their signs and relationships are
        easy to get wrong:

        - ``operatingCashFlow`` / ``investingCashFlow`` / ``financingCashFlow``:
          net cash from each activity, in the reporting currency.
        - ``capitalExpenditure``: in the reporting currency, signed **as filed**, so normally
          NEGATIVE because it is an outflow. Take ``abs()`` before using it as a
          magnitude.
        - ``freeCashFlow``: ``operatingCashFlow - abs(capitalExpenditure)``. It is
          ``None`` rather than a guess when the period's capital expenditure is
          unavailable, so a screen for positive free cash flow can never match on
          a fabricated number. Do not substitute
          ``operatingCashFlow + investingCashFlow``: investing cash flow also
          carries marketable-securities and acquisition activity, which for a
          company holding a large securities portfolio is wrong by billions and
          can flip the sign.

        Args:
            ticker: Stock ticker symbol.
            timeframe: "quarterly" or "annual".
            fiscal_period: Filter by fiscal period (e.g. "Q1", "Q2").
            fiscal_year: Filter by fiscal year (e.g. 2025).

        Earnings and share-count fields are reported independently by the data provider and are
        NOT expected to reconcile arithmetically. ``netIncome / weightedAverageSharesDiluted``
        will not generally reproduce any EPS field, because the provider computes EPS from its
        own numerator on its own share basis. ``epsBasic`` and ``epsDiluted`` name their basis
        explicitly; ``eps`` does not. ``bottomLineNetIncome`` is a different line from
        ``netIncome`` and can differ from it in sign.

        Both share-count fields are averages ACROSS the period, not counts at period end, so
        neither is a correct input to a market capitalisation or a book value per share.

        Per-period EPS is served as the data provider reports it, and is restated for a small
        list of named issuers and nowhere else. Where a provider restated a company's share
        counts for a split but left some older rows' EPS on the pre-split basis, and that has
        been checked against the company's own filing, the EPS on the affected rows is divided
        by the split ratio so it agrees with the share count beside it, and each carries an
        ``epsBasisRepair`` object naming the fields changed, the ``multiplier`` applied and the
        ``splitExecutionDates`` involved. Divide by ``multiplier`` to recover the provider's
        original figure. Share counts and net income are never changed.

        ``epsBasisRepair`` is ``None`` on almost every row, and ``None`` means no EPS repair was
        applied to that row. It does NOT mean the row's EPS and share count are known to be on
        the same basis: an issuer that is not on the list, a row whose figures did not qualify,
        and a row whose split history could not be read all carry ``None`` and have their EPS
        served exactly as the provider reports it.

        The marker describes per-period EPS only. This repair never changes ``epsTTM`` or the
        other trailing-twelve-month figures, and the marker never describes a trailing
        adjustment: those are assembled separately, and whether they carry a split adjustment of
        their own depends on which source served them.

        Share counts are ``weightedAverageSharesDiluted`` and ``weightedAverageSharesBasic``,
        each ``None`` when the provider did not report it.

        Example:
            >>> q = client.get_fundamentals("AAPL")
            >>> abs(q["capitalExpenditure"]), q["freeCashFlow"]
            >>> q.get("weightedAverageSharesDiluted")
        """
        params: Dict[str, Any] = {"ticker": ticker, "timeframe": timeframe}
        if fiscal_period:
            params["fiscalPeriod"] = fiscal_period
        if fiscal_year:
            params["fiscalYear"] = fiscal_year
        return _without(self._get("/api/v1/stocks/fundamentals", params=params).json(), _STATEMENT)

    def get_current_fundamentals(self, ticker: str) -> TtmFundamentals:
        """Get the most recent fundamentals snapshot for a ticker.

        Args:
            ticker: Stock ticker symbol.
        """
        return self._get(
            "/api/v1/stocks/fundamentals/current", params={"ticker": ticker}
        ).json()

    def get_fundamentals_history(
        self,
        ticker: str,
        timeframe: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> FundamentalsHistory:
        """Get several periods of full financial statements for a stock, newest first.

        Returns ``{ticker, timeframe, count, reason, periods}``. Each
        entry of ``periods`` is the same period object :meth:`get_fundamentals`
        returns for one period (income statement, balance sheet, cash flow and
        derived ratios, keyed camelCase as on the wire), with the trailing-twelve-
        month, price-ratio and market fields left ``None``. The dictionary is typed
        as :class:`~sentisense.types.FundamentalsHistory`.

        Figures are as reported in the filer's own currency (``reportedCurrency``,
        absent when unknown), and ``None`` means unavailable, never zero. A ticker
        with no statements (an ETF or fund, a very recent listing, an unknown
        symbol) returns ``count`` 0, an empty ``periods`` and a ``reason``, not an
        error.

        Provenance: a period with lines from the company's own SEC filing carries
        ``lineSources`` (those lines only, keyed by field name, each
        ``{"source", "accession", "filed"}``), and ``sourceRef`` and ``secFiled``
        naming the newest filing behind them. The three keys are absent, not
        ``None``, on every other period, so read them with ``.get()``.

        Args:
            ticker: Stock ticker symbol.
            timeframe: ``"quarterly"`` (the server default) or ``"annual"``.
            limit: Periods to return. The server defaults to 12 quarters or 10
                years and clamps anything above 40 quarters or 20 years.

        Example:
            >>> hist = client.get_fundamentals_history("AAPL", timeframe="annual", limit=5)
            >>> [(p["fiscalYear"], p["revenue"]) for p in hist["periods"]]
            >>> sec_lines = hist["periods"][0].get("lineSources", {})
        """
        params: Dict[str, Any] = {"ticker": ticker}
        if timeframe:
            params["timeframe"] = timeframe
        if limit is not None:
            params["limit"] = limit
        body = self._get("/api/v1/stocks/fundamentals/history", params=params).json()
        history = _without(body, {"dataSource": _STATEMENT["dataSource"]})
        if isinstance(history.get("periods"), list):
            history["periods"] = [_without(period, _STATEMENT) for period in history["periods"]]
        return history

    def get_fundamentals_pe(
        self,
        ticker: str,
        interval: Optional[Literal["daily", "weekly", "quarterly", "annual"]] = None,
        range: Optional[Literal["1Y", "3Y", "5Y", "10Y", "MAX"]] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
    ) -> FundamentalsPe:
        """Get a stock's trailing and forward P/E now, and its trailing P/E over time.

        Returns ``{ticker, reportedCurrency, trailing, forward, history}``, typed as
        :class:`~sentisense.types.FundamentalsPe`. Trailing P/E is the price over diluted
        GAAP EPS for the last twelve months, from the company's filings; forward P/E is the
        price over the analysts' mean EPS estimate for the next twelve months (adjusted
        consensus, a different basis). Each history point uses only the filings that were
        public before that session. The response carries no prices.

        ``peRatio`` is ``None`` with ``notMeaningful`` ``True`` when EPS is at or below zero
        or the ratio would be above 1,000, and ``None`` with an ``unavailableReason`` when
        there is no figure (an ETF answers ``NO_STATEMENTS``, not an error).
        ``forward["fy1"]`` and ``forward["fy2"]`` are PRO: a free key gets them for the
        sample companies and no such keys for any other ticker, so read them with
        ``.get()``.

        Args:
            ticker: Stock ticker symbol.
            interval: Spacing of the history points: ``"daily"``, ``"weekly"``,
                ``"quarterly"`` (the server default: one point per reported period, on the
                first session after its filing) or ``"annual"``.
            range: ``"1Y"``, ``"3Y"``, ``"5Y"`` (the server default), ``"10Y"`` or ``"MAX"``,
                counted back from the newest session. Not combined with ``from_date`` or
                ``to_date``.
            from_date: First history date, inclusive, ``"YYYY-MM-DD"``.
            to_date: Last history date, inclusive, ``"YYYY-MM-DD"``.

        Raises:
            APIError: HTTP 400 ``invalid_range`` when ``range`` is sent with ``from_date``
                or ``to_date``, or ``from_date`` is after ``to_date``; ``invalid_interval``,
                ``invalid_from`` or ``invalid_to`` for a value the API does not take.

        Example:
            >>> pe = client.get_fundamentals_pe("AAPL", interval="annual", range="10Y")
            >>> pe["trailing"]["peRatio"], pe["forward"]["peRatio"]
            >>> [(p["fiscalYear"], p["peRatio"]) for p in pe["history"]["points"]]
        """
        params: Dict[str, Any] = {"ticker": ticker}
        if interval:
            params["interval"] = interval
        if range:
            params["range"] = range
        if from_date is not None:
            params["from"] = from_date
        if to_date is not None:
            params["to"] = to_date
        return self._get("/api/v1/stocks/fundamentals/pe", params=params).json()

    def get_historical_revenue(self, ticker: str) -> HistoricalRevenue:
        """Get historical revenue data for a ticker.

        Args:
            ticker: Stock ticker symbol.
        """
        return self._get(
            "/api/v1/stocks/fundamentals/historical/revenue", params={"ticker": ticker}
        ).json()

    def get_short_interest(self, ticker: str, limit: Optional[int] = None) -> ShortInterest:
        """Get short interest metrics (FINRA bi-monthly settlement data).

        Returns ``{"ticker", "count", "dataPoints"}``. ``dataPoints`` is newest first
        (24 settlement dates by default), each with:

        - ``shortInterest``: shares sold short and not yet covered, in shares.
        - ``daysToCover``: ``shortInterest`` divided by ``avgDailyVolume``, in days.
        - ``avgDailyVolume``: average daily trading volume, in shares.
        - ``settlementDate``: ISO date (``YYYY-MM-DD``).

        A ticker with no short interest data, including an unknown one, returns an
        empty ``dataPoints`` list and ``count`` 0 rather than raising.

        Args:
            ticker: Stock ticker symbol (e.g. ``"GME"``).
            limit: Maximum number of settlement dates.
        """
        params: Dict[str, Any] = {"ticker": ticker}
        if limit is not None:
            params["limit"] = limit
        return self._get("/api/v1/stocks/short-interest", params=params).json()

    def get_float(self, ticker: str) -> FloatInfo:
        """Get float information (shares available for public trading).

        Returns a dict with:

        - ``ticker``.
        - ``freeFloat``: shares available for public trading, in shares. ``0`` means
          the symbol has no free float, which is what funds such as SPY and QQQ
          return.
        - ``freeFloatPercent``: free float as a share of shares outstanding, in
          percentage points (``92.1`` means 92.1%).
        - ``effectiveDate``: when the figure took effect, a string: ``YYYY-MM-DD`` or
          ``YYYY-MM-DD HH:mm:ss`` depending on the data source, so do not assume one
          format.

        Shares outstanding is not on this endpoint. For a share count, read
        ``weightedAverageSharesDiluted`` or ``weightedAverageSharesBasic`` from
        :meth:`get_fundamentals`.

        A ticker with no float data, including an unknown one, returns the ``ticker``
        with every other field ``None`` rather than raising.

        Args:
            ticker: Stock ticker symbol.
        """
        return self._get("/api/v1/stocks/float", params={"ticker": ticker}).json()

    def get_short_volume(self, ticker: str, limit: Optional[int] = None) -> ShortVolume:
        """Get daily short-sale volume (FINRA), distinct from short interest.

        Returns ``{"ticker", "count", "dataPoints"}``. ``dataPoints`` is newest first
        (90 trading days by default), each with:

        - ``shortVolume``: shares sold short that day on the reporting venues.
        - ``totalVolume``: total shares traded that day on the same reporting venues.
          This is not consolidated market volume, so it reads lower than the day's
          volume on a quote.
        - ``shortVolumeRatio``: ``shortVolume`` over ``totalVolume``, in percentage
          points (``41.04`` means 41.04%).
        - ``date``: ISO date (``YYYY-MM-DD``).

        A ticker with no short volume data, including an unknown one, returns an empty
        ``dataPoints`` list and ``count`` 0 rather than raising.

        Args:
            ticker: Stock ticker symbol.
            limit: Maximum number of trading days.
        """
        params: Dict[str, Any] = {"ticker": ticker}
        if limit is not None:
            params["limit"] = limit
        return self._get("/api/v1/stocks/short-volume", params=params).json()

    # ── Institutional flow endpoints ────────────────────────────

    def get_institutional_quarters(self) -> List[Quarter]:
        """Get available 13F reporting quarters, newest first.

        The first entry is usually the quarter that is still filing. Each
        ``Quarter`` carries ``pending``, ``ownershipEligible`` and
        ``ownershipEligibleAt``, so select on the flag rather than by position::

            filed = [q for q in client.get_institutional_quarters() if not q.get("pending")]
            latest_date = filed[0]["reportDate"]
        """
        return self._parse_list(self._get("/api/v1/institutional/quarters").json(), Quarter)

    def get_institutional_flows(self, report_date: Optional[str] = None, limit: int = 50) -> PreviewResult[InstitutionalFlows]:
        """Get institutional fund flows for a reporting quarter.

        Auto-unwrapped. Access flows via ``result.inflows`` and ``result.outflows``.
        Check ``result.is_preview`` for tier status.

        Args:
            report_date: Quarter date string (e.g. "2025-12-31"). Optional: omit it to
                get the latest available quarter, which may be a still-open one holding
                only early filers. The response then carries ``reportDate`` plus
                ``isPending`` and filer coverage counts so a partial quarter is labeled.
            limit: Maximum number of results per direction.
        """
        params: Dict[str, Any] = {"limit": limit}
        if report_date is not None:
            params["reportDate"] = report_date
        return self._unwrap(
            self._get("/api/v1/institutional/flows", params=params).json(),
            item_cls=InstitutionalFlows,
        )

    def get_stock_holders(
        self,
        ticker: str,
        report_date: Optional[str] = None,
        *,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        sort_by: Optional[Literal["shares", "valueUsd", "sharesChange", "sharesChangePct"]] = None,
        sort_dir: Optional[Literal["asc", "desc"]] = None,
    ) -> StockHoldersResult:
        """Get institutional holders for a specific stock.

        Auto-unwrapped into a :class:`~sentisense.types.StockHoldersResult`. Check
        ``result.is_preview`` for tier status. The result also says how the ticker you
        passed was answered: ``result.requested_ticker`` (as you passed it, trimmed and
        upper-cased), ``result.resolution`` (``"exact"``, ``"spelling"``, ``"share_class"`` or
        ``"rename"``) and ``result.stored_ticker`` (the raw 13F key, not for display or
        joins). Each is ``None`` when the response does not carry it.

        A widely held ticker returns thousands of rows: a megacap quarter is about
        6,000 holders and 1.5 MB. Pass ``limit`` unless you really want all of them.
        Omitting every paging argument sends the original unbounded request.

        Paged responses also carry ``returnedCount`` and ``offset`` alongside the
        holder rows, so you can walk the list without re-counting it yourself.

        The returned dict also carries:

        - ``ticker``: the security the roster is for, in SentiSense's spelling. Holders
          are per share class, because 13F filings report each class under its own
          CUSIP: ``GOOG`` returns Alphabet's Class C roster and ``GOOGL`` its Class A. It
          can differ from the ticker you passed (``BRKB`` gives ``BRK.B``, a recognized
          former ticker gives the current one), and it is not the raw 13F key the filings
          are recorded under (that is ``result.stored_ticker``). The rosters of two classes are separate; do not add them together as the
          issuer's holders.
        - ``selection``: how the quarter was chosen, with ``mode`` (``EXPLICIT`` when
          you pass ``report_date``, ``DEFAULT`` when you omit it), ``status`` (``settled`` or ``filing``),
          ``policyVersion``, ``marketDefaultReportDate`` (the newest eligible quarter)
          and ``isStaleForMarket`` (``True`` when this response is for an older quarter
          than that).
        - ``earlyFilersStatus`` (``AVAILABLE``, ``NONE`` or ``UNAVAILABLE``) and, when
          ``AVAILABLE``, ``earlyFilers``: a newer quarter that is still filing for this
          ticker, with ``reportDate``, ``status``, ``holderCount``,
          ``distinctFilerCount``, ``baselineFilerCount`` and optional ``coveragePct``.
          Those holders are reported separately and never mixed into ``holders``.
        - ``notableHolders`` and ``notableHoldersScope``: well-known institutions
          matched against the quarter's full roster (names and identifiers on a free
          key; position and change fields on PRO). They do not expand the ``holders``
          preview.
        - ``comparisonReportDate`` and ``comparisonStatus``: the prior quarter used for
          share changes and a conservative summary of whether the comparison is
          complete. Each holder row has its own ``comparisonStatus``, and only
          ``AVAILABLE`` on that row supports its change figures, even when the summary
          reads incomplete.

        Args:
            ticker: Stock ticker symbol.
            report_date: Quarter date string (e.g. "2025-12-31"). Optional: omit it
                and the server serves this ticker's latest settled quarter, echoed in
                ``reportDate``, with any newer still-filing quarter reported separately
                in ``earlyFilers``. To pass one, take it from
                ``get_institutional_quarters()``, skipping entries with ``pending`` set.
            limit: Maximum holder rows to return. Must be >= 1; values above 1000
                are capped server-side. Omit for the full list.
            offset: Row offset to start from, for paging with ``limit``. Server
                default is 0.
            sort_by: With limit, sort by "shares" (default), "valueUsd",
                "sharesChange" (change in share count) or "sharesChangePct".
            sort_dir: Sort direction, "desc" (server default) or "asc".
        """
        params: Dict[str, Any] = {}
        if report_date is not None:
            params["reportDate"] = report_date
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        if sort_by is not None:
            params["sortBy"] = sort_by
        if sort_dir is not None:
            params["sortDir"] = sort_dir
        json_data = self._get(
            f"/api/v1/institutional/holders/{_segment(ticker, 'ticker')}", params=params
        ).json()
        result = self._unwrap(json_data)
        return StockHoldersResult(
            result.data,
            result.is_preview,
            result.preview_reason,
            result.total_count,
            result.upgrade,
            result.sample_company,
            result.dossier_allowance,
            withheld_fields=result.withheld_fields,
            requested_ticker=json_data.get("requestedTicker"),
            resolution=json_data.get("resolution"),
            stored_ticker=json_data.get("storedTicker"),
        )

    def get_stock_holders_history(
        self,
        ticker: str,
        quarters: Optional[int] = None,
    ) -> PreviewResult[HoldersHistory]:
        """Get a stock's institutional ownership quarter by quarter, newest first.

        Auto-unwrapped into :class:`~sentisense.types.HoldersHistory`. Read the rows as
        ``result.quarters``; each is a
        :class:`~sentisense.types.HoldersHistoryQuarter` with the holder count, the
        share of the class institutions held (``institutionalOwnershipPct``), and the
        quarter's net shares bought or sold, dollar flow and position counts.

        The newest quarter can still be filing (``status`` ``"filing"``), in which case
        its figures cover only the institutions that have filed so far. Quarters in
        which the security had no holdings are omitted.

        Free keys receive the newest four quarters with ``result.is_preview`` set and
        ``result.total_count`` holding the number of quarters in the full window. PRO
        receives the whole window and ``total_count`` is ``None``.

        Example::

            history = client.get_stock_holders_history("AAPL", quarters=8)
            for q in history.quarters:
                print(q.label, q.status, q.holderCount, q.institutionalOwnershipPct)

        Args:
            ticker: Stock ticker symbol. Share classes are answered separately
                (``GOOG`` and ``GOOGL``, ``BRK.A`` and ``BRK.B``).
            quarters: How many of the newest quarters to cover. Server default is
                12; values above 20 are capped server-side, and values below 1 are
                rejected with a 400.
        """
        params: Dict[str, Any] = {}
        if quarters is not None:
            params["quarters"] = quarters
        return self._unwrap(
            self._get(f"/api/v1/institutional/holders/{_segment(ticker, 'ticker')}/history", params=params).json(),
            item_cls=HoldersHistory,
        )

    def get_activist_positions(self, report_date: str) -> PreviewResult[List[ActivistPosition]]:
        """Get activist investor positions for a reporting quarter.

        Auto-unwrapped. Check ``result.is_preview`` for tier status.

        Args:
            report_date: Quarter date string (e.g. "2025-12-31").
        """
        return self._unwrap(
            self._get("/api/v1/institutional/activist", params={"reportDate": report_date}).json(),
        )

    def get_institutional_bond_flows(
        self, report_date: str
    ) -> PreviewResult[List[InstitutionalBondFlow]]:
        """Get the convertible bonds institutions reported for a 13F quarter, by company.

        Auto-unwrapped: iterate ``result`` or read ``result.data``, a list of
        :class:`~sentisense.types.InstitutionalBondFlow` rows grouped by the equity ticker
        the bonds belong to, largest total value first. Each row's ``bondTickers`` is one
        comma-joined string, not a list.

        The list stops at the 50 largest companies by total value, and there is no paging
        past them. A PRO key receives up to 50 rows. A free key receives the top 3 with
        ``result.is_preview`` set, and ``result.total_count`` counts that capped list, so it
        is never more than 50. A quarter we hold no bond positions for returns an empty list.

        Example::

            for flow in client.get_institutional_bond_flows("2025-12-31"):
                notations = [t.strip() for t in (flow.bondTickers or "").split(",") if t.strip()]
                print(flow.baseTicker, flow.totalValue, notations)

        Args:
            report_date: Quarter end date, ISO ``YYYY-MM-DD`` (e.g. ``"2025-12-31"``).
                Required by the API. Take one from :meth:`get_institutional_quarters`.
        """
        return self._unwrap(
            self._get("/api/v1/institutional/bonds", params={"reportDate": report_date}).json(),
            list_cls=InstitutionalBondFlow,
        )

    def get_institutional_option_flows(
        self, report_date: str
    ) -> PreviewResult[List[InstitutionalOptionFlow]]:
        """Get the call and put positions institutions reported for a 13F quarter, by ticker.

        These are the option positions institutions disclose on their quarterly 13F
        filings, not the market's options activity, which :meth:`get_options_overview`
        and :meth:`get_stock_options_summary` cover.

        Auto-unwrapped: iterate ``result`` or read ``result.data``, a list of
        :class:`~sentisense.types.InstitutionalOptionFlow` rows, largest total option
        value first. The list stops at the 50 largest tickers by total option value, and
        there is no paging past them. A PRO key receives up to 50 rows. A free key
        receives the top 3 with ``result.is_preview`` set, and ``result.total_count``
        counts that capped list, so it is never more than 50. A quarter we hold no option
        positions for returns an empty list.

        Example::

            for flow in client.get_institutional_option_flows("2025-12-31"):
                print(flow.ticker, flow.callValue, flow.putValue, flow.hedgeFundCount)

        Args:
            report_date: Quarter end date, ISO ``YYYY-MM-DD`` (e.g. ``"2025-12-31"``).
                Required by the API. Take one from :meth:`get_institutional_quarters`.
        """
        return self._unwrap(
            self._get("/api/v1/institutional/options", params={"reportDate": report_date}).json(),
            list_cls=InstitutionalOptionFlow,
        )

    def get_institution_detail(
        self,
        slug_or_cik: str,
        *,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        sort_by: Optional[
            Literal[
                "valueUsd",
                "shares",
                "portfolioWeight",
                "sharesChangePct",
                "valueChangeUsd",
                "sharesChange",
                "estimatedFlowUsd",
                "priorValueUsd",
            ]
        ] = None,
        sort_dir: Optional[Literal["asc", "desc"]] = None,
        change_type: Optional[Union[str, Sequence[str]]] = None,
        q: Optional[str] = None,
        min_weight: Optional[float] = None,
    ) -> PreviewResult[InstitutionDetail]:
        """Get full profile, summary stats, and current-quarter holdings for an institutional filer.

        Auto-unwrapped. Check ``result.is_preview`` for tier status. PRO users
        receive the full holdings array; free users receive the top 10 holdings.
        Omitting every optional argument sends the original request and returns the
        whole holdings list.

        ``data["positionsHeld"]``, when present, counts the full portfolio's
        held positions: ``max(0, holdingsCount - soldOutPositions)``.
        ``result.data`` is a plain dictionary typed as :class:`InstitutionDetail`.

        When the filing compares with the preceding quarter (``comparisonStatus`` is
        ``"AVAILABLE"``), the payload also carries ``priorTotalValueUsd`` and
        ``priorPositionsHeld``, and each holding carries ``priorValueUsd``,
        ``priorPortfolioWeight`` and ``estimatedFlowUsd``. The flow is an estimate
        from two quarter-end snapshots, not a reported trade. Every one of these is
        absent when it does not apply.

        Paging and filtering (PRO; a free response ignores them). ``limit`` turns
        ``holdings`` into a sorted page and adds ``returnedCount`` and ``offset`` to ``data`` and
        the matching count to ``result.total_count``. ``sort_by``, ``sort_dir``, ``change_type``, ``q``
        and ``min_weight`` only take effect together with ``limit``. When any of
        ``change_type``, ``q`` or ``min_weight`` is given, the filters apply before
        sorting and paging, and ``data["matchTotals"]`` sums every matching holding, not
        just the page. A bad value raises ``APIError`` with status 400.

        Args:
            slug_or_cik: URL slug (e.g. ``"Berkshire-Hathaway"``) or SEC CIK of 1 to
                10 digits, with or without leading zeros.
            limit: Page size, 1 to 1000. Omit for the full list.
            offset: Start position within the sorted holdings. Server default is 0.
            sort_by: ``"valueUsd"`` (server default), ``"shares"``, ``"portfolioWeight"``,
                ``"sharesChangePct"``, ``"valueChangeUsd"`` (``valueUsd - priorValueUsd``),
                ``"sharesChange"``, ``"estimatedFlowUsd"`` or ``"priorValueUsd"``. The last
                four place holdings without the field last in either direction.
            sort_dir: ``"desc"`` (server default) or ``"asc"``.
            change_type: Keep only holdings with these change types: one of ``NEW``,
                ``INCREASED``, ``DECREASED``, ``SOLD_OUT``, ``UNCHANGED`` or ``HELD``
                (every position still held, whatever its change, including holdings
                without a ``changeType``), or a list of them (sent comma-joined).
                Values combine as a union. A holding's own ``changeType`` never
                carries ``HELD``.
            q: Case-insensitive match on ticker or company name, up to 100 characters.
            min_weight: Keep holdings whose ``portfolioWeight`` or
                ``priorPortfolioWeight`` is at least this percent.
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        if sort_by is not None:
            params["sortBy"] = sort_by
        if sort_dir is not None:
            params["sortDir"] = sort_dir
        if change_type is not None:
            joined = change_type if isinstance(change_type, str) else ",".join(change_type)
            if joined:
                params["changeType"] = joined
        if q is not None:
            params["q"] = q
        if min_weight is not None:
            params["minWeight"] = min_weight
        kwargs: Dict[str, Any] = {"params": params} if params else {}
        return self._unwrap(
            self._get(f"/api/v1/institutional/institution/{_segment(slug_or_cik, 'slug_or_cik')}", **kwargs).json(),
        )

    def get_institution_history(
        self,
        slug_or_cik: str,
        quarters: Optional[int] = None,
        tickers: Optional[Union[str, Sequence[str]]] = None,
    ) -> PreviewResult[InstitutionHistory]:
        """Get an institution's 13F book filing by filing, newest first.

        Auto-unwrapped into :class:`~sentisense.types.InstitutionHistory`. Read the
        rows as ``result.quarters``; each is an
        :class:`~sentisense.types.InstitutionHistoryQuarter` with the filing's
        reported value, positions held and top-10 concentration, and, when the filing
        compares with the quarter before (``comparisonStatus == "AVAILABLE"``), the
        position counts and the estimated dollars bought, trimmed and exited. Those
        comparison fields are ``None`` otherwise, never zero. The flows are estimates
        from two quarter-end snapshots, not reported cash flow. A 13F covers long
        US-listed equity only.

        Pass ``tickers`` to also get ``result.positions``: each ticker maps to its
        shares and value per filing, newest first. A filing in which the institution
        did not hold the ticker is absent from its list. Free keys receive positions
        only for the institution's ten largest holdings; other tickers are left out.

        Free keys receive the newest four filings with ``result.is_preview`` set and
        ``result.total_count`` holding the number of filings in the requested window.
        The first request for a large multi-filer institution can take up to about a
        minute (later requests are fast), so pass a client ``timeout`` of 60 seconds or
        more for cold calls; when too many such computations run at once the API answers
        503 with a ``Retry-After`` header.

        Example::

            history = client.get_institution_history("Renaissance-Technologies", quarters=8, tickers=["NVDA", "META"])
            for q in history.quarters:
                print(q.label, q.totalValueUsd, q.netFlowUsd)
            for point in history.positions["NVDA"]:
                print(point.reportDate, point.shares, point.valueUsd)

        Args:
            slug_or_cik: URL slug or SEC CIK, resolved as in :meth:`get_institution_detail`.
            quarters: How many of the newest filings to return. Server default is 12;
                values above 40 are capped server-side, and values below 1 are
                rejected with a 400.
            tickers: Up to 100 tickers, as a list (sent comma-joined) or an already
                comma-joined string. A bad symbol or more than 100 is rejected with a 400.
                Free keys receive positions only for the institution's ten largest
                holdings; other tickers are left out.
        """
        params: Dict[str, Any] = {}
        if quarters is not None:
            params["quarters"] = quarters
        if tickers is not None:
            joined = tickers if isinstance(tickers, str) else ",".join(tickers)
            if joined:
                params["tickers"] = joined
        return self._unwrap(
            self._get(f"/api/v1/institutional/institution/{_segment(slug_or_cik, 'slug_or_cik')}/history", params=params).json(),
            item_cls=InstitutionHistory,
        )

    def list_institutions(
        self,
        *,
        category: Optional[str] = None,
        min_aum_usd: Optional[int] = None,
        limit: int = 50,
        offset: int = 0,
        sort: Literal["aumDesc", "aumAsc", "nameAsc"] = "aumDesc",
        quarter: Optional[str] = None,
        q: Optional[str] = None,
    ) -> InstitutionList:
        """Discover institutions: a paginated, AUM-ranked list of filers.

        Lets you find what to query without knowing slugs upfront. Each institution
        is rolled up by parent filer, so a multi-filer manager (e.g. Vanguard) appears
        once with combined AUM. Summary only; use :meth:`get_institution_detail` for
        a filer's full holdings.

        Returns the ``data`` object::

            {"quarter", "totalCount", "offset", "limit", "institutions": [
                {"cik", "urlSlug", "displayName", "filerCategory", "totalValueUsd",
                 "holdingsCount", "multiCikRollup", "childCikCount"}, ...]}

        Args:
            category: Filer category to filter by (e.g. ``"HEDGE_FUND"``). One of
                ``INDEX_FUND, HEDGE_FUND, ACTIVIST, PENSION, BANK, INSURANCE,
                MUTUAL_FUND, SOVEREIGN_WEALTH, ENDOWMENT, OTHER``.
            min_aum_usd: Minimum total AUM in USD (e.g. ``10_000_000_000``).
            limit: Page size (default 50, max 200).
            offset: Pagination offset.
            sort: ``"aumDesc"`` (default), ``"aumAsc"``, or ``"nameAsc"``.
            quarter: AUM snapshot quarter as ``YYYYQN`` (e.g. ``"2026Q1"``);
                defaults to the latest available quarter.
            q: Case-insensitive match on the display name or URL slug (up to 100 characters).
        """
        params: Dict[str, Any] = {"limit": limit, "offset": offset, "sort": sort}
        if category is not None:
            params["category"] = category
        if min_aum_usd is not None:
            params["minAumUsd"] = min_aum_usd
        if quarter is not None:
            params["quarter"] = quarter
        if q is not None:
            params["q"] = q
        resp = self._get("/api/v1/institutional/institutions", params=params).json()
        return resp.get("data", resp)

    # ── Calendar endpoints ──────────────────────────────────────

    def list_calendars(self) -> CalendarListResponse:
        """List the calendars the API serves.

        Returns a discovery envelope with one :class:`~sentisense.types.CalendarListing`
        per calendar in ``calendars``: its ``type``, the ``path`` that serves it and a
        one-line ``description``. Today it lists ``earnings``, which
        :meth:`get_earnings_calendar` reads. Every API key receives the same list, and
        the call does not count against the monthly quota; the per-minute rate limit
        still applies.
        """
        return CalendarListResponse.from_dict(self._get("/api/v1/calendar").json())

    def get_earnings_calendar(
        self,
        ticker: Optional[str] = None,
        week: Optional[Literal["this", "next", "last"]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        confirmed: Optional[bool] = None,
        time: Optional[Literal["before_open", "after_close", "during_market", "unknown"]] = None,
    ) -> PreviewResult[EarningsCalendar]:
        """Get the upcoming earnings calendar.

        Auto-unwrapped. Access via ``result.earnings`` (list of events) and
        ``result.metadata``. Check ``result.is_preview``: a FREE key sees the
        current week, a PRO key sees the full forward window (about 60 days).
        Field richness is identical across tiers; the gate is the window.

        Args:
            ticker: Filter to a single ticker (e.g. ``"AAPL"``).
            week: Shorthand window: ``"this"`` (the Monday-to-Sunday week holding today's
                US Eastern date), ``"next"`` (the seven days after it) or ``"last"`` (the
                seven days before it). Used only when neither ``date_from`` nor
                ``date_to`` is given.
            date_from: Inclusive lower bound, ISO ``YYYY-MM-DD`` (overrides ``week``).
            date_to: Inclusive upper bound, ISO ``YYYY-MM-DD``.
            confirmed: Two-sided. ``True`` returns only company-confirmed dates,
                ``False`` returns only the still-estimated ones. Leave it unset
                to get both.
            time: Session filter: ``before_open``, ``after_close``,
                ``during_market``, or ``unknown``.
        """
        params: Dict[str, Any] = {}
        if ticker:
            params["ticker"] = ticker.upper()
        if week:
            params["week"] = week
        if date_from:
            params["from"] = date_from
        if date_to:
            params["to"] = date_to
        if confirmed is not None:
            params["confirmed"] = confirmed
        if time:
            params["time"] = time
        return self._unwrap(
            self._get("/api/v1/calendar/earnings", params=params).json(),
            item_cls=EarningsCalendar,
        )

    # ── Earnings analysis report endpoints ──────────────────────

    def get_earnings_summaries(
        self, ticker: str, limit: Optional[int] = None
    ) -> EarningsSummariesResult:
        """Get the per-quarter earnings analysis report for a ticker, newest first.

        One :class:`EarningsQuarter` per fiscal quarter, carrying the editorial
        headline, the KPI cards that matter for that company with year-over-year
        deltas, the guidance language as management phrased it, and a summary of
        the earnings call.

        Auto-unwrapped: iterate ``result`` or read ``result.data``. Check
        ``result.is_preview``. A PRO key receives every hydrated quarter in
        full; a FREE key receives the latest quarter shaped rather than
        truncated. ``result.total_count`` counts indexed quarters on both tiers;
        returned rows can be fewer when a body is unavailable or the request
        is limited. Older responses may omit it, yielding ``None``.
        See :class:`EarningsQuarter` for which fields each tier carries.

        ``result.ticker`` names the listing the per-share figures are quoted
        for: ``"BRK.B"`` for ``BRK-A``, ``"GOOGL"`` for ``GOOG``. It is
        ``None`` when the response does not carry it.

        A quarter typically appears within 48 hours of the company reporting,
        and the call summary can arrive after the press-release content for the
        same quarter, so read ``generatedAt`` and ``transcriptGeneratedAt``
        rather than assuming a fixed lag. A ticker with no stored quarter
        answers with an empty list, not a 404.

        Args:
            ticker: Stock ticker symbol, canonical form (``"GOOGL"``, not
                ``"GOOG"``; ``"BRK.B"``, not ``"BRK-B"``).
            limit: Max quarters returned, 1 to 40. Omitted, the API applies
                its own default of 12. FREE keys receive one quarter whatever
                you pass.
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        json_data = self._get(
            f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/earnings-summaries", params=params
        ).json()
        result = self._unwrap(json_data, list_cls=EarningsQuarter)
        return EarningsSummariesResult(
            result.data,
            result.is_preview,
            result.preview_reason,
            result.total_count,
            result.upgrade,
            ticker=json_data.get("ticker"),
            sample_company=result.sample_company,
            withheld_fields=result.withheld_fields,
        )

    def get_recent_earnings(
        self, days: Optional[int] = None, limit: Optional[int] = None
    ) -> PreviewResult[List[RecentEarningsEntry]]:
        """Get the companies that reported in a recent window, newest first.

        The cross-ticker view: use it to drive a post-earnings sweep ("who
        reported this week"), then follow up per ticker with
        :meth:`get_earnings_summaries`.

        Auto-unwrapped: iterate ``result`` or read ``result.data``. Every API
        key receives the full window it asks for, so ``result.is_preview`` is
        always ``False`` here.

        The window is bounded by ``reportDate``, so a quarter reported inside
        it appears even when its call summary lands later. An empty list means
        nobody in the covered set reported in that window, not an error. This
        is the backward-looking feed; :meth:`get_earnings_calendar` is the
        forward-looking one.

        Args:
            days: Look-back window in days, 1 to 31. Omitted, the API applies
                its own default of 7.
            limit: Max rows returned, 1 to 100. Omitted, the API applies its
                own default of 50.
        """
        params: Dict[str, Any] = {}
        if days is not None:
            params["days"] = days
        if limit is not None:
            params["limit"] = limit
        return self._unwrap(
            self._get("/api/v1/earnings/recent", params=params).json(),
            list_cls=RecentEarningsEntry,
        )

    def get_earnings_reactions(self, ticker: str) -> EarningsReactions:
        """Get the measured price reactions to a ticker's last earnings reports.

        Use this after :meth:`get_recent_earnings` when you need one company's
        realized post-report history. :meth:`get_earnings_calendar` is the
        forward-looking schedule instead. This endpoint returns its payload
        directly, without a preview envelope, and every API key receives the
        full series.

        ``timing`` is always present on each row and can be ``None`` when the
        reacting session was inferred rather than observed.

        Args:
            ticker: Stock ticker symbol.
        """
        return self._parse(
            self._get(
                f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/earnings/reactions", params={}
            ).json(),
            EarningsReactions,
        )

    def get_earnings_statistics(
        self,
        window: Optional[
            Literal["last_completed_week", "week_to_date", "trailing_52w", "all_time"]
        ] = None,
    ) -> PreviewResult[EarningsStatistics]:
        """Get market-wide earnings outcomes and realized reaction statistics.

        Use this for aggregate beat, miss, inline, and post-report move rates.
        :meth:`get_recent_earnings` returns the individual recent reports, while
        :meth:`get_earnings_calendar` covers upcoming dates. The response uses
        the preview envelope, but every API key receives the full body and
        ``result.is_preview`` is always ``False``.

        ``baseline`` and ``deviation`` are omitted for long-span windows, and
        rates can be ``None`` when their denominator is zero.

        Args:
            window: ``"last_completed_week"``, ``"week_to_date"``,
                ``"trailing_52w"``, or ``"all_time"``. Omitted, the API uses
                ``"last_completed_week"``.
        """
        params: Dict[str, Any] = {}
        if window is not None:
            params["window"] = window
        return self._unwrap(
            self._get("/api/v1/earnings/statistics", params=params).json(),
            item_cls=EarningsStatistics,
        )

    def get_ranked_earnings(
        self,
        reported_days: Optional[int] = None,
        reported_limit: Optional[int] = None,
        upcoming_days: Optional[int] = None,
        upcoming_limit: Optional[int] = None,
    ) -> PreviewResult[RankedEarnings]:
        """Get important recently reported and upcoming earnings in one ranking.

        Use this to prioritize a cross-ticker earnings sweep. Follow reported
        rows with :meth:`get_earnings_reactions` for realized history; use
        :meth:`get_recent_earnings` for an unranked recent feed or
        :meth:`get_earnings_calendar` for the broader forward schedule.

        A PRO key receives the full ranking. A FREE key receives the first
        three rows in each section with ``totalInWindow`` left intact. Optional
        row fields are omitted when null and parse as ``None``.

        Args:
            reported_days: Reported look-back window, 1 to 31. API default: 14.
            reported_limit: Maximum reported rows, 1 to 50. API default: 12.
            upcoming_days: Upcoming window, 1 to 31. API default: 7.
            upcoming_limit: Maximum upcoming rows, 1 to 50. API default: 12.
        """
        params: Dict[str, Any] = {}
        if reported_days is not None:
            params["reportedDays"] = reported_days
        if reported_limit is not None:
            params["reportedLimit"] = reported_limit
        if upcoming_days is not None:
            params["upcomingDays"] = upcoming_days
        if upcoming_limit is not None:
            params["upcomingLimit"] = upcoming_limit
        return self._unwrap(
            self._get("/api/v1/earnings/ranked", params=params).json(),
            item_cls=RankedEarnings,
        )

    # ── Options endpoints ───────────────────────────────────────

    def get_options_overview(self) -> PreviewResult[OptionsOverview]:
        """Get the market-wide options radar: where implied volatility, put/call flow
        and skew are unusual today, ranked.

        End of day, not live. ``asOf`` is the latest completed session and the build
        refreshes the following morning, so this is positioning, not a quote feed. The
        exception is ``intradayActiveCount``, ``intradayRanking`` and ``capabilities``,
        which summarize today's intraday board during the session; ``intradayAsOf``
        (epoch seconds) and ``intradayAsOfEt`` date that board.

        The response carries **two separately-ranked boards**: ``result.rows`` for the
        covered stock universe and ``result.etfRows`` for the covered ETFs. Do not merge
        them. Every reading behind a row's ``interestScore`` is a percentile of that
        ticker's own trailing history, so a ranking built across both boards compares
        numbers measured against different baselines. The aggregates split the same way,
        with the ``etf``-prefixed fields describing the ETF board alone.

        Auto-unwrapped. Access via ``result.rows``, ``result.etfRows`` and the aggregate
        fields; check ``result.is_preview`` for tier status. ``result.data`` is ``None``
        before the first nightly build populates it, which is a cold start rather than an
        error.

        A free key receives the top 25 ranked rows and the top 3 session highlights of
        each board, plus every aggregate for both boards, with ``result.total_count``
        reporting the full stock board and ``result.etfTotalCount`` the full ETF board. A
        PRO key receives every row and every highlight.
        """
        return self._unwrap(
            self._get("/api/v1/options/overview").json(),
            item_cls=OptionsOverview,
        )

    def get_stock_options_summary(self, ticker: str) -> PreviewResult[OptionsSummary]:
        """Get the end-of-day options dossier for one stock or ETF: the session's
        aggregate, its percentile context, the open-interest walls with max pain, and the
        contracts whose volume ran far ahead of their open interest.

        ``result.data`` is ``None`` for a ticker outside the covered universe, which is
        the most actively optioned US names plus the tracked ETFs, and for a covered
        ticker with no snapshot yet. An unknown symbol behaves the same way rather than
        raising, so read a ``None`` as "no coverage", never as an error. A covered ticker
        still building its baseline returns its readings with the percentiles omitted.

        Percentiles compare a ticker to its own past, never to another ticker.

        During the session ``result.intradayFlow``, ``result.largePrintCount``,
        ``result.largestPrintPctl`` and ``result.capabilities`` add the ticker's intraday
        read, the same on every tier; each is ``None`` when the server omits it.

        Auto-unwrapped. Access via ``result.latest``, ``result.context``,
        ``result.oiWalls`` and ``result.unusual``; check ``result.is_preview`` for tier
        status. A free key receives the full dossier for the first ten calls each calendar
        month and a headline-only preview after that; calls that return no dossier do not
        spend that allowance, and neither does a sample company's full dossier. The
        headline preview has no nested objects: its readings arrive flat as
        ``result.ivRank1y``, ``result.atmIv``, ``result.expectedMove1d``, ``result.pcVol``,
        ``result.pcVolPctl1y`` and ``result.maxPain``.

        On a free key, ``result.dossier_allowance``, when available, reports how many full
        dossiers the account has left this calendar month and when the count resets: a
        :class:`~sentisense.types.DossierAllowance` with ``limit``, ``remaining`` and
        ``resetsAt`` (Unix epoch seconds). It is ``None`` when the response does not carry
        it, as on a PRO key, a delisted ticker and a summary with no snapshot.

        Args:
            ticker: Stock or ETF ticker symbol (e.g., ``"NVDA"``, ``"SPY"``).
        """
        return self._unwrap(
            self._get(f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/options/summary").json(),
            item_cls=OptionsSummary,
        )

    def get_stock_options_history(
        self, ticker: str, window: str = "1y"
    ) -> PreviewResult[OptionsHistory]:
        """Get the daily options aggregates for one stock or ETF as a time series,
        oldest first. Use it to chart how a reading has trended: implied volatility,
        put/call flow, skew.

        Each element of ``result.series`` has the same shape as the dossier's ``latest``
        aggregate, so a chart built off :meth:`get_stock_options_summary` reads this
        series without a second mapping.

        **No coverage is an empty series here, not a null payload.** Unlike
        :meth:`get_stock_options_summary`, an uncovered ticker, an unknown symbol and a
        covered ticker with nothing stored yet all answer with a populated object whose
        ``series`` is empty, so check the list's length rather than the payload.

        The window served is not always the window requested: an unrecognised value
        clamps to ``"1y"`` rather than raising, and a free key receives ``"1y"`` except on
        a sample company. Read ``result.window`` for what you actually got.

        Args:
            ticker: Stock or ETF ticker symbol (e.g., ``"NVDA"``, ``"SPY"``).
            window: Trailing window, one of ``"1y"``, ``"2y"`` or ``"5y"``. Default
                ``"1y"``. ``"5y"`` means all stored history, currently a little over two
                years, so it can answer with nearly the same series as ``"2y"``.
        """
        return self._unwrap(
            self._get(
                f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/options/history",
                params={"window": window},
            ).json(),
            item_cls=OptionsHistory,
        )

    def get_stock_options_intraday_history(
        self, ticker: str, session: Optional[str] = None
    ) -> PreviewResult[Optional[OptionsIntradayHistory]]:
        """Get one stock's or ETF's intraday options series for one session: its numbers
        at every 15-minute cycle of the intraday board, oldest cycle first.

        Use it to test an intraday signal against what the board actually showed at each
        point in the day, then compare it with the end-of-day row for the same session from
        :meth:`get_stock_options_history`. Each point carries call and put volume so far,
        the put/call ratio, the count of contracts passing the unusual rule, the percentile
        of the largest qualifying contract against the ticker's own year, and the ATM
        implied volatility. It never carries a contract symbol, strike, price, premium,
        open interest or print size.

        PRO only, except for the sample companies. A free key receives the standard
        preview: ``result.is_preview`` is ``True``, ``result.preview_reason`` is
        ``"PRO_REQUIRED"``, ``result.upgrade`` says how to lift the gate, and
        ``result.data`` is ``None``.

        **No data is an empty series, not a null payload.** A weekend, a holiday, a session
        from before the history was kept, a ticker outside the board and an unknown symbol
        all answer with ``result.series`` empty, so check the list's length.
        ``result.cycles`` counts the session's stored cycles, and a ticker that was on the
        board for only part of the day has fewer points than that.
        ``result.missingCycles`` lists the cycles with no stored history (a cycle that
        published no board, or one whose history was lost), where this ticker's numbers
        are unknown rather than zero. A malformed or future ``session`` raises
        :class:`~sentisense.exceptions.APIError` (HTTP 400, ``code`` ``"invalid_session"``).
        A 503 means the stored series could not be read; it is retried like any other 503
        and never answered with a partial series.

        Args:
            ticker: Stock or ETF ticker symbol (e.g., ``"NVDA"``, ``"SPY"``).
            session: Trading session date, ``"YYYY-MM-DD"`` (Eastern). Omitted, the server
                serves the session the intraday board ran most recently: today's once the
                first cycle lands at 09:45 ET, the previous session before that. Read
                ``result.session`` for the date actually served.
        """
        params: Dict[str, Any] = {}
        if session is not None:
            params["session"] = session
        return self._unwrap(
            self._get(
                f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/options/intraday-history",
                params=params,
            ).json(),
            item_cls=OptionsIntradayHistory,
        )

    # ── SentiSense Rating endpoint ──────────────────────────────

    def get_rating(self, ticker: str) -> StockRating:
        """Get the SentiSense Rating for one stock: where it ranks against the other
        stocks rated that day, and the six dimensions the rank is blended from.

        The Rating is a *relative*, automatically generated research signal, for
        informational and educational purposes only. It ranks a stock against its
        cross-section; it is not financial, investment or trading advice and it is not a
        recommendation about any security. ``result.disclaimer`` carries the wording to
        display alongside a grade. Methodology:
        https://sentisense.ai/methodology/#sentisense-rating

        **Two shapes, one model, and ``result.rated`` is the field to branch on.** A
        rated stock carries ``score``, ``letter``, ``percentile``, ``composite``,
        ``ratedCount`` and ``methodologyVersion``. An unrated one leaves them ``None``
        and carries ``reason``, ``dimensionsPresent`` and ``presentDimensions`` instead.
        Not being rated is a normal answer, not an error: ETFs and tickers outside the
        swept universe answer ``200`` with ``rated`` false.

        ``result.dimensions`` always holds all six rows in a fixed order, including the
        ones with no data, which arrive with ``present`` false and ``percentile``
        ``None``. Read ``present`` first, and never read a missing percentile as zero.

        **``score`` and ``percentile`` are different numbers.** ``percentile`` is the
        rank of the blended signals against the day's rated set, and
        ``score = percentile - sum(a.points for a in riskAdjustments)``, floored at 10
        when fewer than five dimensions are available and at 0 otherwise. ``letter`` is
        the band ``score`` falls in, at edges 90, 70, 30 and 10, while ``bucketLetter``
        is the band the percentile alone would fall in, so a difference between the two
        letters is exactly what the conditions cost. ``riskConditions`` names the active
        ones, ``riskAdjustments`` gives the points each cost (graded, up to 12 apiece),
        and ``penaltyPoints`` is their sum. ``letter`` is served as stored, so read it
        instead of computing your own bucket edges. The five fields are ``None`` or
        empty on a response served before they shipped, so treat them as optional.

        For the daily history of ``score``, ask :meth:`get_metrics` for the
        ``"sentisense_rating"`` metric.

        Raises:
            NotFoundError: the ticker does not resolve to a stock or ETF we track.
            AuthenticationError: no API key, or one the API rejected.

        Args:
            ticker: Stock ticker symbol (e.g. ``"AAPL"``).
        """
        return self._parse(self._get(f"/api/v1/rating/{_segment(ticker.upper(), 'ticker')}").json(), StockRating)

    # ── Insider trading endpoints ───────────────────────────────

    def get_insider_activity(self, lookback_days: int = 90) -> PreviewResult[InsiderActivity]:
        """Get market-wide insider activity: top buys and sells aggregated by ticker.

        Auto-unwrapped. Access via ``result.buys`` and ``result.sells``.
        Check ``result.is_preview`` for tier status.

        Args:
            lookback_days: Number of days to look back (1-365). Default 90.
        """
        return self._unwrap(
            self._get("/api/v1/insider/activity", params={"lookbackDays": lookback_days}).json(),
            item_cls=InsiderActivity,
        )

    def get_insider_trades(
        self,
        ticker: str,
        lookback_days: int = 90,
        *,
        limit: Optional[int] = None,
    ) -> PreviewResult[List[InsiderTrade]]:
        """Get individual insider transactions for a specific stock.

        Auto-unwrapped. Iterate directly: ``for t in result: ...``.
        Check ``result.is_preview`` for tier status.

        Rows come newest first. Omitting ``limit`` returns every row in the window,
        exactly as before. With ``limit``, the result holds the newest ``limit`` rows of
        that same window and ``result.total_count`` is the number of rows in the whole
        window, on every tier, so you can tell how much was left out. A free preview
        still shows at most 5 rows.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).
            lookback_days: Number of days to look back (1-365). Default 90.
            limit: Maximum rows to return, newest first. Values above 1000 are capped
                at 1000 by the server; a value below 1 is rejected with a 400. Omit
                for every row in the window. Needs a server release from the week of
                2026-11-23; an older server ignores it and returns every row.

        Example::

            latest = client.get_insider_trades("NVDA", limit=10)
            print(len(latest), "of", latest.total_count)
        """
        params: Dict[str, Any] = {"lookbackDays": lookback_days}
        if limit is not None:
            params["limit"] = limit
        return self._unwrap(
            self._get(f"/api/v1/insider/trades/{_segment(ticker.upper(), 'ticker')}", params=params).json(),
            list_cls=InsiderTrade,
        )

    def get_insider_cluster_buys(self, lookback_days: int = 90) -> PreviewResult[List[ClusterBuy]]:
        """Get cluster buy signals: stocks where 3+ distinct insiders bought recently.

        Auto-unwrapped. Iterate directly: ``for c in result: ...``.
        Check ``result.is_preview`` for tier status.

        Args:
            lookback_days: Number of days to look back (1-365). Default 90.
        """
        return self._unwrap(
            self._get("/api/v1/insider/cluster-buys", params={"lookbackDays": lookback_days}).json(),
            list_cls=ClusterBuy,
        )

    # ── Politicians trading endpoints ──────────────────────────

    def get_politician_activity(
        self,
        lookback_days: int = 90,
        *,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> PreviewResult[List[CongressTrade]]:
        """Get recent congressional STOCK Act trading activity across all politicians.

        Auto-unwrapped. Iterate directly: ``for trade in result: ...``.
        Check ``result.is_preview`` for tier status.

        The window holds far more rows than one response returns. A 365-day lookback
        covers thousands of trades but answers with the first page only, so read
        ``result.total_count`` to size the window and page through it with ``limit``
        and ``offset``. Omitting both sends the original unpaged request.

        Args:
            lookback_days: Number of days to look back (1-365). Default 90.
            limit: Maximum rows to return. Values above the server cap are clamped
                server-side. Omit for the server's own default page size.
            offset: Row offset to start from, for paging with ``limit``. Server
                default is 0.

        Example::

            first = client.get_politician_activity(lookback_days=365, limit=500)
            print(first.total_count)
            more = client.get_politician_activity(
                lookback_days=365, limit=500, offset=500
            )
        """
        params: Dict[str, Any] = {"lookbackDays": lookback_days}
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        return self._unwrap(
            self._get("/api/v1/politicians/activity", params=params).json(),
            list_cls=CongressTrade,
        )

    def get_politician_filings(self, ticker: str, lookback_days: int = 90) -> PreviewResult[List[CongressTrade]]:
        """Get congressional trades for a specific stock.

        Auto-unwrapped. Iterate directly: ``for trade in result: ...``.
        Check ``result.is_preview`` for tier status.

        Args:
            ticker: Stock ticker symbol (e.g., ``"NVDA"``).
            lookback_days: Number of days to look back (1-365). Default 90.
        """
        return self._unwrap(
            self._get(f"/api/v1/politicians/filings/{_segment(ticker.upper(), 'ticker')}", params={"lookbackDays": lookback_days}).json(),
            list_cls=CongressTrade,
        )

    def get_politician_directory(
        self,
        *,
        q: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PoliticianDirectory:
        """Discover tracked members of Congress and the page slug identifying each.

        Lets you find who to query without knowing slugs upfront. Summary only, no
        trade data; use :meth:`get_politician_member` for a member's filings.

        Unlike :meth:`get_politician_members`, this includes members who have **left
        Congress**. That roster lists who currently holds office; this lists everyone
        tracked. Former members carry ``former=True`` plus the year they left, and are
        otherwise reachable only if you already know their slug.

        Not tier-gated: free and PRO callers receive the same full response.

        Returns the ``data`` object::

            {"totalCount", "members": [
                {"urlSlug", "displayName", "chamber", "party", "state", "bioguideId",
                 "imageUrl", "former", "servedUntil"}, ...]}

        Args:
            q: Case-insensitive filter across display name, state and slug.
            limit: Page size (default 50, max 200).
            offset: Pagination offset.
        """
        params: Dict[str, Any] = {"limit": limit, "offset": offset}
        if q is not None:
            params["q"] = q
        resp = self._get("/api/v1/politicians/directory", params=params).json()
        return resp.get("data", resp)

    def get_politician_members(self) -> PreviewResult[List[PoliticianSummary]]:
        """Get all tracked politicians with trading summary statistics.

        Auto-unwrapped. Iterate directly: ``for member in result: ...``.
        Check ``result.is_preview`` for tier status.
        """
        return self._unwrap(
            self._get("/api/v1/politicians/members").json(),
            list_cls=PoliticianSummary,
        )

    def get_politician_member(
        self,
        slug: str,
        *,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> PreviewResult[PoliticianDetail]:
        """Get detailed profile for a single politician.

        Auto-unwrapped. Access via ``result.profile``, ``result.recentTrades``,
        ``result.topTickers``. Check ``result.is_preview`` for tier status.

        ``recentTrades`` is one page of the member's history, not all of it. Most
        members have a few dozen disclosures and arrive complete in one call, but a
        handful have thousands, so read ``result.total_count`` for the size of the
        whole history and page with ``limit`` and ``offset``.

        ``result.profile`` and ``result.topTickers`` always describe the whole
        history regardless of the page requested, so ``profile.totalTrades`` does
        not shrink when you ask for a small ``limit``.

        Args:
            slug: Politician URL slug (e.g., ``"Nancy-Pelosi"``). Get slugs from
                ``get_politician_directory()`` or ``get_politician_members()``.
            limit: Maximum trades to return. Values above the server cap are
                clamped server-side. Omit for the server's own default page size.
            offset: Trade offset to start from, for paging with ``limit``. Server
                default is 0.

        Example::

            first = client.get_politician_member("Ro-Khanna", limit=500)
            print(first.total_count)
            more = client.get_politician_member("Ro-Khanna", limit=500, offset=500)
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        return self._unwrap(
            self._get(f"/api/v1/politicians/member/{_segment(slug, 'slug')}", params=params).json(),
            item_cls=PoliticianDetail,
        )

    # ── Insights endpoints ──────────────────────────────────────

    def get_stock_insights(
        self,
        ticker: str,
        urgency: Optional[str] = None,
        insight_type: Optional[str] = None,
    ) -> PreviewResult[List[Insight]]:
        """Get AI-generated insights for a specific stock.

        Auto-unwrapped. Iterate directly: ``for i in result: ...``.
        Check ``result.is_preview`` for tier status.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).
            urgency: Filter by urgency level: ``"low"``, ``"medium"``, or ``"high"``.
            insight_type: Filter by insight type (e.g., ``"insider_buy_signal"``).
        """
        params: Dict[str, Any] = {}
        if urgency:
            params["urgency"] = urgency
        if insight_type:
            params["insightType"] = insight_type
        return self._unwrap(
            self._get(f"/api/v1/insights/stock/{_segment(ticker.upper(), 'ticker')}", params=params).json(),
            list_cls=Insight,
        )

    def get_market_insights(self) -> PreviewResult[List[Insight]]:
        """Get AI-generated market-level insights.

        Auto-unwrapped. Iterate directly: ``for i in result: ...``.
        Check ``result.is_preview`` for tier status.
        """
        return self._unwrap(
            self._get("/api/v1/insights/market").json(),
            list_cls=Insight,
        )

    def get_insight_types(self, ticker: str) -> List[str]:
        """Get available insight types for a specific stock.

        API key required. Returns a list of insight type strings
        such as ``"insider_buy_signal"``, ``"institutional_position_change"``, or ``"volume_anomaly_high"``.

        Args:
            ticker: Stock ticker symbol (e.g., ``"AAPL"``).
        """
        return self._get(f"/api/v1/insights/stock/{_segment(ticker.upper(), 'ticker')}/types").json()

    def get_stock_insights_range(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        urgency: Optional[str] = None,
        insight_type: Optional[str] = None,
    ) -> PreviewResult[List[Insight]]:
        """Get AI insights for a stock within a date range.

        Auto-unwrapped. Check ``result.is_preview`` for tier status.

        Args:
            ticker: Stock ticker symbol.
            start_date: ISO date string ``"YYYY-MM-DD"`` (inclusive).
            end_date: ISO date string ``"YYYY-MM-DD"`` (inclusive, on or after ``start_date``).
            urgency: Optional urgency filter (``"low"``, ``"medium"``, ``"high"``).
            insight_type: Optional insight type filter.
        """
        params: Dict[str, Any] = {"startDate": start_date, "endDate": end_date}
        if urgency:
            params["urgency"] = urgency
        if insight_type:
            params["insightType"] = insight_type
        return self._unwrap(
            self._get(f"/api/v1/insights/stock/{_segment(ticker.upper(), 'ticker')}/range", params=params).json(),
            list_cls=Insight,
        )

    def get_latest_insights(
        self,
        limit: int = 50,
        urgency: Optional[str] = None,
    ) -> PreviewResult[List[Insight]]:
        """Get the latest AI insights across all tracked stocks, newest first.

        Auto-unwrapped. Free users receive the top 5; PRO users receive up to ``limit``.

        Args:
            limit: Max insights to return. Server clamps to the range 1-200.
            urgency: Optional urgency filter.
        """
        params: Dict[str, Any] = {"limit": limit}
        if urgency:
            params["urgency"] = urgency
        return self._unwrap(
            self._get("/api/v1/insights/latest", params=params).json(),
            list_cls=Insight,
        )

    def get_user_insights(
        self,
        limit: int = 20,
        category: Optional[str] = None,
    ) -> PreviewResult[List[Insight]]:
        """Get personalized insights for the authenticated user.

        Biased toward the user's watchlist and portfolio when available; falls
        back to market-level insights otherwise. API key authentication required.

        Args:
            limit: Max insights to return. Server clamps to the range 1-100.
            category: Optional category filter (``"SENTIMENT"``, ``"INSIDER"``, ``"INSTITUTIONAL"``, etc.).
        """
        params: Dict[str, Any] = {"limit": limit}
        if category:
            params["category"] = category
        return self._unwrap(
            self._get("/api/v1/insights/user", params=params).json(),
            list_cls=Insight,
        )

    # ── Analyst Ratings endpoints ───────────────────────────────

    def get_analyst_consensus(self, ticker: str) -> PreviewResult[AnalystConsensus]:
        """Get the aggregate Wall Street consensus for a ticker.

        PRO users receive the full buy/hold/sell distribution; free users receive
        the price target band (``targetLow``, ``targetMean``, ``targetHigh``,
        ``numberOfAnalysts``, ``consensusLabel``) but the distribution counts
        are zeroed out.

        Args:
            ticker: Stock ticker symbol (e.g. ``"AAPL"``).
        """
        return self._unwrap(
            self._get(f"/api/v1/analyst/{_segment(ticker.upper(), 'ticker')}/consensus").json(),
        )

    def get_analyst_consensus_history(
        self,
        ticker: str,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> PreviewResult[AnalystConsensusHistory]:
        """Get daily analyst consensus observations for a ticker.

        Rows are ordered by ``snapshotDate`` and describe the consensus as observed
        on that date. When ``countsObserved`` is ``False``, the vendor panel did not
        come back that day and its distribution counts are carried forward.

        A PRO key receives the requested window. A FREE key receives the last 30 days
        ending at ``to_date``; ``targetMedian``, ``recommendationMean``, and the five
        distribution count fields are ``None`` in that preview. The remaining row
        fields stay populated, and ``result.total_count`` still sizes the full window.

        Args:
            ticker: Stock ticker symbol (e.g. ``"AAPL"``).
            from_date: First snapshot date, inclusive, as ``"YYYY-MM-DD"``. Omitted,
                the API uses 90 days before the end date.
            to_date: Last snapshot date, inclusive, as ``"YYYY-MM-DD"``. Omitted,
                the API uses the current date in the market calendar.
            limit: Maximum rows to return, 1 to 366. Omitted, the API uses 90;
                values above 366 are clamped.
        """
        params: Dict[str, Any] = {}
        if from_date is not None:
            params["from"] = from_date
        if to_date is not None:
            params["to"] = to_date
        if limit is not None:
            params["limit"] = limit
        result = self._unwrap(
            self._get(
                f"/api/v1/analyst/{_segment(ticker.upper(), 'ticker')}/consensus/history",
                params=params,
            ).json(),
        )
        if isinstance(result.data, dict) and isinstance(result.data.get("history"), list):
            result.data["history"] = [_without(day, {"source": _EMPTY}) for day in result.data["history"]]
        return result

    def get_analyst_called_it(
        self,
        ticker: str,
        limit: Optional[int] = None,
    ) -> PreviewResult[AnalystCalledIt]:
        """Get factual call history as recorded when a stock moved 20% or more
        over five sessions, newest move first by ``moveEndDate``.

        Auto-unwrapped. The payload contains ``ticker``, ``count``, and ``moves``.
        PRO receives full moves and calls; FREE receives the newest move with up to
        five calls, keeping ``coveringFirms``, ``revisedWithMove``,
        ``revisedAgainstMove``, and ``leftUnchanged`` intact. ``result.total_count``
        counts all available moves before the limit.

        Each call includes ``analystName``: it is null (``None``), never absent,
        when the publisher named nobody. ``generatedAt`` is in epoch seconds;
        ``moveStartDate``, ``moveEndDate``, and ``publishedOn`` are ``YYYY-MM-DD``.
        A known stock with no qualifying move returns an empty ``moves`` list.

        Args:
            ticker: Stock ticker symbol (e.g. ``"AAPL"``).
            limit: Maximum moves to return, 1 to 50. Omitted, the API uses 10.
                Values below 1 are rejected; values above 50 are clamped.
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        return self._unwrap(
            self._get(
                f"/api/v1/analyst/{_segment(ticker.upper(), 'ticker')}/called-it", params=params
            ).json(),
        )

    def get_analyst_actions(
        self,
        ticker: str,
        lookback_days: int = 90,
    ) -> PreviewResult[List[AnalystAction]]:
        """Get recent analyst upgrade/downgrade actions for a ticker, newest first.

        Free users receive the 3 most recent actions; PRO users receive the full list.

        Each row is a dictionary with ``ticker``, ``actionDate`` (ISO date), ``firm``,
        ``actionType``, ``fromGrade``, ``toGrade``, ``priceTarget`` and
        ``priorPriceTarget``. ``priceTarget`` is the target the firm stated with the
        action and ``priorPriceTarget`` the target it moved from; each is ``None`` when
        the firm stated none or we do not hold it, and ``priorPriceTarget`` is ``None``
        when the target was kept unchanged. Both are PRO: free preview rows carry
        ``None`` for both. Rows dated before a split of the ticker carry ``None`` for
        both, because firms do not restate old targets. The exported
        :class:`AnalystAction` annotates these keys.

        Args:
            ticker: Stock ticker symbol.
            lookback_days: Days of history to return (default 90).
        """
        return self._unwrap(
            self._get(
                f"/api/v1/analyst/{_segment(ticker.upper(), 'ticker')}/actions",
                params={"lookbackDays": lookback_days},
            ).json(),
        )

    def get_analyst_estimates(self, ticker: str) -> PreviewResult[AnalystEstimates]:
        """Get forward EPS and revenue estimates and earnings surprise history for a ticker.

        Free users receive 1 estimate (current quarter) plus the 2 most recent
        surprises; PRO users receive the full history.

        Auto-unwrapped. ``data["ticker"]`` names the listing the per-share figures
        are quoted for: ``"BRK.B"`` for ``BRK-A``, ``"GOOGL"`` for ``GOOG``. It is
        absent on older responses, so read it with ``result.data.get("ticker")``.
        :class:`AnalystEstimates` annotates these optional dictionary keys.

        ``data["estimates"]`` is a list of forward EPS and revenue estimates, each
        with:

        - ``periodLabel``: the period as sent by the API. Its format varies by period:
          the current quarter usually carries a date (e.g. ``"2026-10-29"``; a code such
          as ``"0q"`` when no date is known yet), the others a relative code (e.g. ``"+1q"``, ``"0y"``, ``"+1y"``). Display it; do not parse it.
        - ``periodType``: ``"CURRENT_QUARTER"``, ``"NEXT_QUARTER"``, ``"CURRENT_YEAR"``
          or ``"NEXT_YEAR"``. Key on this rather than on ``periodLabel``.
        - ``estimateLow``, ``estimateMean``, ``estimateHigh``: EPS per share.
        - ``numberOfAnalysts``: analysts contributing to the estimate.
        - ``revenueLow``, ``revenueMean``, ``revenueHigh``: revenue in US dollars
          (absolute, not millions), and ``numberOfAnalystsRevenue``: analysts
          contributing to it. ``None`` when the row carries no revenue estimate.
        - ``fiscalPeriodEnd``: last day of the fiscal period the row estimates
          (``YYYY-MM-DD``), or ``None`` when not known.
        - ``fiscalQuarter``: the fiscal quarter the row estimates, such as
          ``"Q3 2026"``, labelled as on the earnings calendar. Quarter rows only:
          ``None`` on year rows; absent on older responses.
        - ``calendarPeriod``: the month and year in which that quarter ends, such as
          ``"Jan 2027"``. Quarter rows only: ``None`` on year rows; absent on older
          responses. The exported :class:`AnalystEstimate` annotates these optional
          dictionary keys.

        ``data["surprises"]`` lists reported quarters, newest first, each with:

        - ``periodLabel`` and ``reportDate``: ISO dates (``YYYY-MM-DD``).
        - ``estimateEps`` and ``actualEps``: EPS per share.
        - ``surprisePercent``: as sent by the API, a fraction rounded to 2 decimals
          (``0.07`` = 7%), despite the name. Its value is unchanged.
        - ``surprisePct``: signed true percent, rounded half-up to 2 decimals,
          computed as ``(actualEps - estimateEps) * 100 / abs(estimateEps)``.
          Null when either EPS is missing or the estimate is zero; absent on
          older responses. Prefer this field for display. The exported
          :class:`AnalystEarningsSurprise` annotates these optional dictionary keys.

        Args:
            ticker: Stock ticker symbol.
        """
        return self._unwrap(
            self._get(f"/api/v1/analyst/{_segment(ticker.upper(), 'ticker')}/estimates").json(),
        )

    def get_analyst_market_activity(
        self,
        lookback_days: int = 30,
        *,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        action_types: Optional[Sequence[str]] = None,
    ) -> PreviewResult[List[AnalystAction]]:
        """Get market-wide recent analyst actions across all covered tickers.

        Free keys can read the first 50 matching actions. ``total_count`` counts all matching
        actions before paging.

        Rows have the same keys as :meth:`get_analyst_actions`, including
        ``priceTarget`` and ``priorPriceTarget`` (PRO; ``None`` on free preview rows).
        This feed does not check for stock splits, so for a stock that split inside
        the window, read its targets from :meth:`get_analyst_actions`. The exported
        :class:`AnalystAction` annotates these keys.

        Args:
            lookback_days: Days of history to return (default 30).
            limit: Page size (default 50, maximum 500).
            offset: Matching rows to skip (default 0).
            action_types: Any combination of UPGRADE, DOWNGRADE, INITIATE,
                REITERATE and OTHER.
        """
        params: Dict[str, Any] = {"lookbackDays": lookback_days}
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        if action_types:
            params["actionTypes"] = (
                action_types if isinstance(action_types, str) else ",".join(action_types)
            )
        return self._unwrap(self._get("/api/v1/analyst/activity", params=params).json())

    def get_analyst_coverage(
        self,
        ticker: str,
        lookback_days: Optional[int] = None,
    ) -> PreviewResult[AnalystCoverage]:
        """Get who covers a ticker and what they most recently said, grouped by firm.

        The one-call answer to "who covers AMD and what do they say". Each row in
        ``data["coverage"]`` is a firm, the individual analysts we can name on that
        firm's desk, that firm's most recent price target note, and that firm's most
        recent rating action. Rows are ordered by whichever came later, the firm's
        last note or its last rating action.

        Auto-unwrapped. A PRO key receives every firm; a FREE key receives the 5 most
        recently active firms with every response-level count intact, so the counts
        describe the full window even when the rows do not.

        Two shapes to read rather than assume. **A firm can cover a stock without
        publishing a price target**: the row then carries ``noteCount`` 0, a ``None``
        ``latestNote`` and a populated ``firmRating``, so read ``noteCount`` on the row
        instead of expecting a note. And **not every note names its analyst**: a large
        and publisher-dependent share name nobody, so a firm can appear with an empty
        ``analysts`` list and a non-zero ``noteCount``, and ``latestNote["analyst"]``
        can be ``None``. Read ``attributedNoteCount`` and ``unattributedNoteCount`` on
        the response you received rather than hardcoding a rate.

        When a note does name its analyst, ``latestNote["analyst"]`` is an object, not
        a string: ``{"slug": ..., "name": ...}``. ``name`` is always set. ``slug``
        addresses :meth:`get_analyst_profile` and is ``None`` when the analyst cannot be
        linked to a profile, so read the name for display and the slug for navigation.

        ``firmRating`` belongs to the firm, not to a person: rating actions are
        published at firm level with no individual attached.

        ``data["ratingBuckets"]`` sizes the book by rating tier: ``buy``, ``hold``,
        ``sell``, ``unrated`` and ``total``, counted over every covering firm before the
        free truncation, so ``buy + hold + sell + unrated == total`` on any key and a FREE
        key reads the same numbers as a PRO one. ``unrated`` counts desks carrying no
        current rating, such as price-target-only firms, plus any grade string we do not
        recognise. These are a different population from the consensus endpoint's
        ``strongBuy`` through ``strongSell``, which report the provider's analyst survey
        rather than the firms in this coverage book, so do not mix or reconcile the two.

        Each named analyst carries the ``slug`` that addresses
        :meth:`get_analyst_profile`, so a coverage response is the natural entry point
        into a profile.

        Args:
            ticker: Stock ticker symbol (e.g. ``"AMD"``).
            lookback_days: Coverage window in days, 1 to 1825. Omitted, the API applies
                its own default of 365. Values above the cap are clamped rather than
                rejected; ``data["windowDays"]`` reports the window actually applied.
        """
        params: Dict[str, Any] = {}
        if lookback_days is not None:
            params["lookbackDays"] = lookback_days
        return self._unwrap(
            self._get(
                f"/api/v1/analyst/{_segment(ticker.upper(), 'ticker')}/coverage", params=params
            ).json(),
        )

    def get_analyst_profile(self, slug: str) -> PreviewResult[AnalystProfile]:
        """Get one analyst: the firms they have published under, and their coverage book.

        Auto-unwrapped. A PRO key receives the full book; a FREE key receives the
        profile with ``data["coverage"]`` truncated to the 5 most recently covered
        tickers, and ``result.total_count`` reporting how many there are in full.

        ``firstSeen`` and ``lastSeen`` are observation windows, not employment dates:
        they bound the notes we hold from that analyst at that firm. ``mostRecentFirm``
        says where they last published, not where they work today. Do not render
        either as a hire or departure date.

        This is call history, not a scorecard. There is no accuracy score, hit rate or
        ranking here, and nothing in the response should be read as a rating of the
        person.

        Args:
            slug: Analyst slug, lowercased and hyphenated (e.g. ``"dan-ives"``). You do
                not have to guess one: every named analyst in a
                :meth:`get_analyst_coverage` response carries the slug that addresses
                their profile.

        Raises:
            NotFoundError: The slug matches no analyst.
        """
        return self._unwrap(
            self._get(f"/api/v1/analyst/people/{_segment(slug, 'slug')}").json(),
        )

    def get_analyst_calls(
        self,
        slug: str,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> PreviewResult[List[AnalystCall]]:
        """Get one analyst's price target notes, newest first, paged.

        Auto-unwrapped: iterate ``result`` or read ``result.data``. Ordered by
        published date descending with the row id as the final tie-break, a total
        order, so walking the history with ``offset`` never drops or repeats a row.
        That matters more than it looks: a single roundup article carries several of
        one analyst's notes at an identical timestamp.

        A FREE key receives the first 25 rows as a complete response
        (``is_preview`` False); asking for a larger ``limit`` or an ``offset`` past row
        25 returns the free in-allowance slice with ``preview_reason``
        ``"PRO_REQUIRED"``. A PRO key pages the whole history.
        ``result.total_count`` is the analyst's whole attributed history rather than
        the page size, so ``offset + len(result.data) < result.total_count`` tells you
        another page is available.

        Dates are day granularity on purpose. Publisher timestamps are not comparable
        across sources, so a time of day would advertise precision the data does not
        have.

        Args:
            slug: Analyst slug (e.g. ``"dan-ives"``).
            limit: Page size, 1 to 200. Omitted, the API applies its own default of 25.
            offset: Rows to skip. Omitted, the API starts at 0.

        Raises:
            NotFoundError: The slug matches no analyst. An analyst we hold but who has
                published nothing answers with an empty page instead, so the two cases
                stay distinguishable.
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        return self._unwrap(
            self._get(f"/api/v1/analyst/people/{_segment(slug, 'slug')}/calls", params=params).json(),
        )

    # Consumer Pulse

    def get_pulse_trending(
        self, *, window: Optional[Literal["7d", "30d"]] = None,
        kind: Optional[Literal["product", "company"]] = None,
        limit: Optional[int] = None,
    ) -> PulseTrending:
        """Consumer Pulse: trending products or companies by changes in attention.

        Both surges and declines qualify. Choose a 7d or 30d window and 1 to 60 rows.
        For mention volume and weekly growth use get_tracker("trending-products").
        Pulse measures attention to products as a signal for public companies,
        not a list of things to buy.
        """
        params = {"window": window, "kind": kind, "limit": limit}
        return PulseTrending.from_dict(self._get(
            "/api/v1/pulse/trending", params={k: v for k, v in params.items() if v is not None}
        ).json())

    def get_pulse_stock_products(
        self, ticker: str, *, days: Optional[int] = None
    ) -> PulseStockProducts:
        """Consumer Pulse: product attention for a ticker over the requested days.

        Read windowDays for the history served. Pulse measures attention to
        products as a signal for public companies, not a list of things to buy.
        """
        return PulseStockProducts.from_dict(self._get(
            f"/api/v1/pulse/stocks/{_segment(ticker.upper(), 'ticker', strict=True)}",
            params={"days": days} if days is not None else {},
        ).json())

    def get_pulse_company_social(
        self, handle: str, *, window: Optional[Literal["7d", "30d"]] = None,
        series: Optional[bool] = None,
    ) -> PulseCompanySocial:
        """Consumer Pulse: brand mentions and product attention by ticker or company slug.

        Choose 7d or 30d. Request series for daily platform readings when available.
        Pulse measures attention to products as a signal for public companies,
        not a list of things to buy.
        """
        params: Dict[str, str] = {}
        if window is not None:
            params["window"] = window
        if series is not None:
            params["series"] = str(series).lower()
        return PulseCompanySocial.from_dict(self._get(
            f"/api/v1/pulse/companies/{_segment(handle, 'handle', strict=True)}/social",
            params=params,
        ).json())

    def get_pulse_entities(
        self, ids: List[str], *, days: Optional[int] = None
    ) -> PulseEntities:
        """Consumer Pulse: product attention rows, not entity records, for slugs or tickers.

        Sends one request for all ids. The API accepts 10 distinct entities on
        FREE and 60 on PRO. Pulse measures attention to products as a signal for
        public companies, not a list of things to buy.
        """
        if not isinstance(ids, list):
            raise TypeError("ids must be a list of slugs or tickers")
        params: Dict[str, Any] = {"ids": ",".join(ids)}
        if days is not None:
            params["days"] = days
        return PulseEntities.from_dict(self._get("/api/v1/pulse/entities", params=params).json())

    def get_pulse_discoveries(self, *, limit: Optional[int] = None) -> PulseDiscoveries:
        """Consumer Pulse: new discoveries from product attention and brand mentions.

        Returns up to 20 discoveries, newest first. Pulse measures attention to
        products as a signal for public companies, not a list of things to buy.
        """
        return PulseDiscoveries.from_dict(self._get(
            "/api/v1/pulse/discoveries", params={"limit": limit} if limit is not None else {}
        ).json())

    # ── Ontology endpoints ──────────────────────────────────────

    def get_entity(self, entity_id: str) -> EntityDetail:
        """Get one ontology entity by its ``urlSlug`` or ticker.

        Returns who or what it is, its curated profile, 7-day average metrics and up to
        eight related entities, each with the relationship that ties it to this one. Find
        a ``urlSlug`` with :meth:`search_entities`.
        """
        return EntityDetail.from_dict(self._get(
            f"/api/v1/ontology/entities/{_segment(entity_id, 'entity_id', strict=True)}"
        ).json())

    def get_popular_entities(self) -> List[OntologyEntity]:
        """Get popular ontology entities (useful for search suggestions).

        Each entry carries ``urlSlug`` (the entity's public handle; pass it to
        :meth:`get_metrics`), ``displayName``, ``type`` and the nullable
        ``relatedStock``, in the same row shape as :meth:`get_stock_entities`.
        """
        return _entity_rows(self._get("/api/v1/ontology/entities/popular").json())

    def search_entities(
        self, q: str, type: Optional[str] = None, limit: Optional[int] = None
    ) -> List[EntitySearchResult]:
        """Find the people, companies, products and other entities matching a name.

        Matches are scored across names, aliases, tickers and slugs, best match first.
        Each :class:`EntitySearchResult` carries ``name``, ``urlSlug``, ``type`` and
        ``ticker``; a company match also carries ``listingCoverage``, plus ``listing``
        for a company listed on a market SentiSense does not price. Pass ``urlSlug``
        to :meth:`get_metrics` to read the entity's time series.

        This resolves names you already know rather than listing the catalog: the
        query needs at least 2 characters and results are capped. A query that
        matches nothing returns ``[]``.

        Args:
            q: Case-insensitive name, alias, ticker or slug fragment, at least 2
                characters (e.g. ``"pelosi"``).
            type: Narrow to one entity type: ``"company"``, ``"country"``, ``"etf"``,
                ``"organization"``, ``"person"``, ``"product"`` or ``"topic"``.
                Omitted, every type is searched.
            limit: Maximum matches, capped at 25. Omitted, the API returns up to 10.

        Raises:
            APIError: ``q`` is under 2 characters or ``type`` is not a listed value
                (status 400, ``code == "invalid_parameter"``).
        """
        params: Dict[str, Any] = {"q": q}
        if type is not None:
            params["type"] = type
        if limit is not None:
            params["limit"] = limit
        return self._parse_list(
            self._get("/api/v1/ontology/entities/search", params=params).json(), EntitySearchResult
        )

    # ── ETF endpoints ───────────────────────────────────────────

    def list_etfs(self) -> List[EtfInfo]:
        """List every ETF tracked by SentiSense.

        Sorted by ticker. Each entry includes ticker, fund name, ontology entity id,
        URL slug, issuer, tracked index, and asset class.

        Auth: API key required (no quota cost).
        """
        return self._parse_list(self._get("/api/v1/etfs").json(), EtfInfo)

    def get_etf_holdings(self, ticker: str) -> EtfHoldings:
        """Return the full holdings composition for an ETF.

        Includes per-holding weights and freshness metadata (``asOfDate``,
        ``fetchedAt``, ``nextRefreshDue``). When the composition is a
        top-N view (e.g. via a third-party aggregator), ``partial`` is true
        and ``totalKnownHoldings`` reflects the issuer's true count.

        Args:
            ticker: ETF ticker (e.g. ``"QQQ"``).
        """
        return EtfHoldings.from_dict(
            self._get(f"/api/v1/etfs/{_segment(ticker.upper(), 'ticker')}/holdings").json()
        )

    def get_etf_quote(self, ticker: str) -> EtfQuote:
        """Get the aggregate quote snapshot for an ETF.

        The ETF counterpart of :meth:`get_stock_quote`: the same price fields (day OHLC,
        52-week range, volume, trailing dividend yield) plus fund fundamentals ``aum``
        (USD), ``expenseRatio`` (a fraction, ``0.0009`` means 0.09%), ``nav`` (USD) and
        ``inceptionDate`` (ISO date). ``changePercent`` is in percentage points.

        Fields the API cannot fill are omitted from the response and read as ``None``.
        ``timestamp`` and ``priceAsOf`` are epoch milliseconds; see
        :class:`~sentisense.types.EtfQuote`. During pre-market and after-hours a typed
        ``extendedHours`` object is attached.

        :meth:`get_stock_quote` also answers a fund ticker, with a plain quote that
        leaves out AUM, NAV and the expense ratio. When this endpoint covers the fund,
        that quote's ``seeInstead`` lists this endpoint's path (for example
        ``["/api/v1/etfs/SPY/quote"]``), so check it and call this method instead.

        Args:
            ticker: ETF ticker (e.g. ``"SPY"``). Upper-cased for you.

        Raises:
            APIError: HTTP 400 when the ticker is not a tracked ETF (body error
                ``ticker_is_not_etf``).
            NotFoundError: No quote data is available for the ticker.
        """
        return EtfQuote.from_dict(
            self._get(f"/api/v1/etfs/{_segment(ticker.upper(), 'ticker')}/quote").json()
        )

    def get_etf_analyst_aggregate(self, ticker: str) -> PreviewResult[EtfAnalystAggregate]:
        """Get the holdings-weighted analyst consensus for an ETF.

        Synthesized from each constituent's per-stock analyst coverage,
        weighted by allocation and renormalized to the covered subset.
        Free users receive the headline and coverage block; PRO unlocks
        the per-holding ``topContributors`` array.

        Args:
            ticker: ETF ticker.
        """
        return self._unwrap(
            self._get(f"/api/v1/etfs/{_segment(ticker.upper(), 'ticker')}/aggregates/analyst").json(),
            item_cls=EtfAnalystAggregate,
        )

    def get_etf_insider_aggregate(
        self,
        ticker: str,
        lookback_days: int = 30,
    ) -> PreviewResult[EtfInsiderAggregate]:
        """Get the holdings-weighted SEC Form 4 insider aggregate for an ETF.

        Returns net dollar flow, gross buy/sell amounts, and trade counts
        across the fund's constituents over the trailing window. Free users
        receive the headline + buy/sell split; PRO unlocks per-holding
        ``topContributors`` with signed contribution.

        Args:
            ticker: ETF ticker.
            lookback_days: Trailing window for the trade aggregation (default 30,
                upper-bound clamp at 90).
        """
        return self._unwrap(
            self._get(
                f"/api/v1/etfs/{_segment(ticker.upper(), 'ticker')}/aggregates/insider",
                params={"lookbackDays": lookback_days},
            ).json(),
            item_cls=EtfInsiderAggregate,
        )

    def get_etf_sentiment_aggregate(self, ticker: str) -> PreviewResult[EtfSentimentAggregate]:
        """Get two SentiSense Score readings for an ETF side-by-side.

        **Beta** as of 2026-05-15: the constituent-weighted score is being
        produced for a limited starter set of funds. Expect 404 for funds
        outside the current coverage window; re-check daily.

        Returns ``constituentsWeighted`` (precomputed weighted score across
        the fund's holdings) and ``direct`` (score from mentions of the
        fund's own ticker). These can diverge meaningfully and the gap is
        itself information. ``direct`` may be ``None`` for low-mention funds.

        Args:
            ticker: ETF ticker.
        """
        return self._unwrap(
            self._get(f"/api/v1/etfs/{_segment(ticker.upper(), 'ticker')}/aggregates/sentiment").json(),
            item_cls=EtfSentimentAggregate,
        )

    # ── Company KPIs endpoint ───────────────────────────────────

    def get_company_kpis(self, ticker: str) -> PreviewResult[CompanyKpis]:
        """Get company-specific KPI time-series for a ticker.

        Curated GAAP and non-GAAP metrics from earnings filings (e.g. iPhone unit
        sales, Tesla deliveries, AWS revenue). Free users receive metadata only
        with an empty ``kpis`` list; PRO users receive the full series. Returns
        404 for tickers that do not yet have curated coverage.

        Coverage today: near-complete for the S&P 500 plus extended universe
        (900+ tickers). Use :meth:`list_kpi_coverage` to enumerate.

        Args:
            ticker: Stock ticker symbol.
        """
        return self._unwrap(
            self._get(f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/kpis").json(),
            item_cls=CompanyKpis,
        )

    def list_kpi_coverage(self) -> KpiCoverage:
        """List every ticker with curated KPI coverage.

        Returns a typed :class:`KpiCoverage` envelope: ``count`` plus the list
        of :class:`KpiCoverageEntry` (ticker, companyName, lastUpdated, kpiCount).
        Sorted alphabetically by ticker. Use this to discover what's available
        before calling :meth:`get_company_kpis` per ticker.

        Auth: API key required, but the call does NOT consume your monthly
        quota (rate-limit-per-minute still applies).
        """
        data = self._get("/api/v1/stocks/with-kpis").json()
        return KpiCoverage.from_dict(data)

    def get_kpi_types(self, ticker: str) -> List[KpiTypeEntry]:
        """List the KPI metadata tuples available for a ticker.

        Returns a list of :class:`KpiTypeEntry` (id, name, category, chartType)
        without paying the cost of the full series payload. Mirrors the
        ``/api/v1/insights/stock/{ticker}/types`` precedent. Useful for letting
        an agent or UI decide which KPIs to render before fetching the data.

        Auth: API key required, no quota cost. 404 if the ticker has no
        curated KPIs.

        Args:
            ticker: Stock ticker symbol.
        """
        data = self._get(f"/api/v1/stocks/{_segment(ticker.upper(), 'ticker')}/kpis/types").json()
        return [KpiTypeEntry.from_dict(t) for t in (data or [])]

    # ── Fundamentals endpoint ───────────────────────────────────

    def get_fundamentals_periods(
        self, ticker: str, timeframe: Optional[str] = None
    ) -> List[FundamentalsPeriod]:
        """List available SEC reporting periods for a ticker, with fiscal labels.

        Returns the catalog of recent reporting periods, each carrying the
        authoritative ``fiscalPeriod`` (Q1..Q4 / FY), ``fiscalYear``, and
        ``periodEndDate`` as filed with the SEC. Useful for driving a period
        picker, or for mapping a period-end date to its fiscal quarter/year.

        By default returns every period (quarterly and annual), matching the Node
        SDK's ``getFundamentalsPeriods``. Pass ``timeframe="quarterly"`` or
        ``"annual"`` to filter client-side. Returns an empty list for tickers with
        no SEC filings (recent listings, ETFs/funds).

        Args:
            ticker: Stock ticker symbol.
            timeframe: ``None`` (default, all periods), ``"quarterly"``, or ``"annual"``.
        """
        data = self._get(
            "/api/v1/stocks/fundamentals/periods", params={"ticker": ticker.upper()}
        ).json()
        periods = [FundamentalsPeriod.from_dict(p) for p in (data.get("periods") or [])]
        if timeframe:
            periods = [
                p for p in periods if (p.timeframe or "").lower() == timeframe.lower()
            ]
        return periods

    # ── Market Mood and sentiment rollup endpoints ──────────────

    def get_market_mood(self, days: int = 180) -> MarketMood:
        """Get the SentiSense Market Mood composite (fear/greed index).

        Returns the latest score, daily history, per-signal breakdown, and
        per-sector summaries. Available on every tier; send your API key on
        every call. Requests count against your monthly quota.

        Note: lives at ``/api/v2/market-mood`` (v2 path, not v1).

        Args:
            days: Days of history to return (default 180).
        """
        return self._get("/api/v2/market-mood", params={"days": days}).json()

    def get_sentiment_sectors(self) -> SentimentSectors:
        """Get each GICS sector's news-and-social tone, measured against the market's own.

        Returns :class:`~sentisense.types.SentimentSectors`: the snapshot's
        ``marketConsensusRatio`` and one :class:`~sentisense.types.SentimentSector` row per
        sector in ``sectors``. Compare sectors on ``consensusVsMarket``, the gap between a
        sector's bullish-versus-bearish mention balance and the market's; a negative value
        means the sector runs cooler than the market, not that it is bearish.

        A daily snapshot: ``generatedAt`` (Unix epoch seconds) says when it was computed,
        and ``sectors`` is empty before the first pipeline run of a new snapshot. Every
        tier receives the same body; the call counts against your monthly quota.

        Example::

            snap = client.get_sentiment_sectors()
            for row in sorted(snap.sectors, key=lambda s: s.consensusVsMarket or 0, reverse=True):
                print(row.sector, row.consensusLabel, row.topStock.ticker if row.topStock else None)
        """
        return SentimentSectors.from_dict(self._get("/api/v1/sentiment/sectors").json())

    def get_sentiment_breadth(self) -> SentimentBreadth:
        """Get market-wide sentiment breadth: the daily bullish, neutral and bearish split.

        Returns :class:`~sentisense.types.SentimentBreadth`. Each covered US stock casts
        one vote by its mean sentiment, so a day's bucket reads like an advance/decline
        line for tone. ``latest`` is the newest entry of ``series``, and ``series`` runs
        oldest to newest for charting. Each bucket carries the split weighted by stock
        (``bullishPct`` and its siblings) and by mention volume (``bullishMentionPct`` and
        its siblings).

        A daily snapshot: ``generatedAt`` (Unix epoch seconds) says when it was computed.
        Before the first pipeline run of a new snapshot ``latest`` is ``None`` and
        ``series`` is empty. Every tier receives the same body; the call counts against
        your monthly quota.

        Example::

            breadth = client.get_sentiment_breadth()
            if breadth.latest:
                print(breadth.asOf, breadth.latest.netBreadth, breadth.latest.sentimentDispersion)
        """
        return SentimentBreadth.from_dict(self._get("/api/v1/sentiment/breadth").json())

    # ── Document & news endpoints ───────────────────────────────

    def get_documents_by_ticker(
        self,
        ticker: str,
        source: Optional[str] = None,
        days: Optional[int] = None,
        hours: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> DocumentSearchResponse:
        """Get document metrics for a stock ticker.

        Args:
            ticker: Stock ticker symbol.
            source: Filter by source: "news", "reddit", "x", "substack", or "youtube".
            days: Look back N days.
            hours: Look back N hours.
            limit: Maximum number of results.
        """
        params: Dict[str, Any] = {}
        if source:
            params["source"] = source
        if days is not None:
            params["days"] = days
        if hours is not None:
            params["hours"] = hours
        if limit is not None:
            params["limit"] = limit
        return self._parse(self._get(f"/api/v1/documents/ticker/{_segment(ticker, 'ticker')}", params=params).json(), DocumentSearchResponse)

    def get_documents_by_ticker_range(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        source: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> DocumentSearchResponse:
        """Get news articles for a stock within a date range.

        Args:
            ticker: Stock ticker symbol.
            start_date: Start date (e.g. "2025-01-01").
            end_date: End date (e.g. "2025-01-31").
            source: Filter by source: "news", "reddit", "x", "substack", or "youtube".
            limit: Maximum number of results.
        """
        params: Dict[str, Any] = {"startDate": start_date, "endDate": end_date}
        if source:
            params["source"] = source
        if limit is not None:
            params["limit"] = limit
        return self._parse(self._get(f"/api/v1/documents/ticker/{_segment(ticker, 'ticker')}/range", params=params).json(), DocumentSearchResponse)

    def get_documents_by_entity(
        self,
        entity_id: str,
        source: Optional[str] = None,
        days: Optional[int] = None,
        hours: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> DocumentSearchResponse:
        """Get documents for an ontology entity.

        Args:
            entity_id: Ontology entity id.
            source: Filter by source: "news", "reddit", "x", "substack", or "youtube".
            days: Look back N days.
            hours: Look back N hours.
            limit: Maximum number of results.
        """
        params: Dict[str, Any] = {}
        if source:
            params["source"] = source
        if days is not None:
            params["days"] = days
        if hours is not None:
            params["hours"] = hours
        if limit is not None:
            params["limit"] = limit
        return self._parse(self._get(f"/api/v1/documents/entity/{_segment(entity_id, 'entity_id')}", params=params).json(), DocumentSearchResponse)

    def search_documents(
        self,
        query: str,
        source: Optional[str] = None,
        days: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> DocumentSearchResponse:
        """Search news and social posts with a natural language query.

        Args:
            query: Search query string.
            source: Filter by source: "news", "reddit", "x", "substack", or "youtube".
            days: Look back N days.
            limit: Maximum number of results.
        """
        params: Dict[str, Any] = {"query": query}
        if source:
            params["source"] = source
        if days is not None:
            params["days"] = days
        if limit is not None:
            params["limit"] = limit
        return self._parse(self._get("/api/v1/documents/search", params=params).json(), DocumentSearchResponse)

    def get_documents_by_source(
        self,
        source: str,
        days: Optional[int] = None,
        hours: Optional[int] = None,
        limit: Optional[int] = None,
        sort: Optional[Literal["latest", "top"]] = None,
    ) -> DocumentSearchResponse:
        """Get latest documents from a specific source.

        Args:
            source: Source type: "news", "reddit", "x", "substack", or "youtube".
            days: Look back N days.
            hours: Look back N hours.
            limit: Maximum number of results.
            sort: Result ordering. "latest" (default) returns newest first.
                "top" returns a reliability-first ranking that surfaces recent
                content from high-authority publishers ahead of low-authority
                floods.
        """
        params: Dict[str, Any] = {}
        if days is not None:
            params["days"] = days
        if hours is not None:
            params["hours"] = hours
        if limit is not None:
            params["limit"] = limit
        if sort is not None:
            params["sort"] = sort
        return self._parse(self._get(f"/api/v1/documents/source/{_segment(source, 'source')}", params=params).json(), DocumentSearchResponse)

    def get_stories(
        self,
        limit: Optional[int] = None,
        days: Optional[int] = None,
        offset: Optional[int] = None,
        filter_hours: Optional[int] = None,
        ticker: Optional[str] = None,
    ) -> List[Story]:
        """Get AI-curated news story clusters.

        Returns story objects with title, sentiment, impact score, and tickers.
        Each story includes a ``brokeAt`` field (epoch seconds, nullable when
        no representative document timestamp is available).

        ``story.cluster.storySource`` says how the story was authored
        (``"ORIGINAL"`` or ``"AI"``) and ``story.cluster.isLive`` is true while
        it is still being revised. Both read ``None`` against an API build that
        predates them.

        Args:
            limit: Maximum number of stories.
            days: Look back N days.
            offset: Pagination offset.
            filter_hours: Filter stories from last N hours.
            ticker: Filter by stock symbol. With a ticker, the page size is capped at 20.
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        if days is not None:
            params["days"] = days
        if offset is not None:
            params["offset"] = offset
        if filter_hours is not None:
            params["filterHours"] = filter_hours
        if ticker is not None:
            params["ticker"] = ticker
        return self._parse_list(self._get("/api/v1/documents/stories", params=params).json(), Story)

    def search_stories(
        self,
        query: str,
        days: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> List[Story]:
        """Search AI-curated news stories with a free-text query.

        The query is parsed the same way as :meth:`search_documents`: explicit
        entity ids (``kb/company/1``) first, then entities recognised in the
        text (tickers, company names, people, organizations, products, topics),
        then the remaining words as keywords that must all appear in the
        story's own title or summary. Results are newest first, and the Story
        objects are the same shape :meth:`get_stories` returns.

        Args:
            query: Free text, e.g. "fed decision" or "kb/company/1 guidance".
                A blank query is rejected with a 400.
            days: Look back N days, 1 to 30 (default 7). Stories older than 30 days are
                archived and are not searchable.
            limit: Maximum number of stories (default 20, capped at 50).
        """
        params: Dict[str, Any] = {"query": query}
        if days is not None:
            params["days"] = days
        if limit is not None:
            params["limit"] = limit
        return self._parse_list(self._get("/api/v1/documents/stories/search", params=params).json(), Story)

    def get_story_detail(self, story_id: str) -> StoryDetail:
        """Get the full detail of one AI-curated story.

        Args:
            story_id: The story's id, as returned on :attr:`Story.id` (the same
                value as ``story.cluster.id``) by
                :meth:`get_stories`, :meth:`search_stories` and
                :meth:`get_stories_by_ticker`.

        Returns:
            The story's full record, including its title, summary, narrative body
            and the bullish and bearish views, as a plain dictionary typed as
            :class:`~sentisense.types.StoryDetail`.
        """
        story = self._get(f"/api/v1/documents/stories/{_segment(story_id, 'story_id')}").json()
        for row in (story.get("relatedEntities") or []) if isinstance(story, dict) else []:
            if "entityId" in row:
                row["entityId"] = _public_id(row["entityId"])
        return story

    def get_stories_by_ticker(self, ticker: str, limit: Optional[int] = None) -> List[Story]:
        """Get news stories for a specific stock.

        Args:
            ticker: Stock ticker symbol.
            limit: Maximum number of stories.
        """
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        return self._parse_list(self._get(f"/api/v1/documents/stories/ticker/{_segment(ticker, 'ticker')}", params=params).json(), Story)

    # ── Market summary endpoint ────────────────────────────────

    def get_market_summary(self) -> MarketSummary:
        """Get the AI-generated market summary."""
        return self._parse(self._get("/api/v1/market-summary").json(), MarketSummary)

    # ── Metrics endpoints (v2) ──────────────────────────────────

    def get_metrics(
        self,
        symbol: str,
        metric_type: str = "sentiment",
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
        max_data_points: Optional[int] = None,
    ) -> List[ServingMetric]:
        """Get time series metrics for a stock or entity (mentions, sentiment, etc.).

        Args:
            symbol: Stock ticker symbol (e.g. "AAPL") or entity urlSlug
                (e.g. "Nancy-Pelosi"). Case-insensitive. Discover slugs with
                :meth:`search_entities` or :meth:`get_stock_entities`.
            metric_type: Metric to retrieve: "mentions", "sentiment",
                "sentisense_score" (the SentiSense Score),
                "sentisense_rating" (the SentiSense Rating score, 0-100), or
                "social_dominance". Product entities that have an app (pass an
                entity slug such as "Instagram", not a ticker) also serve four
                daily App Store series: "app_review_count" (new written reviews)
                and "app_rating" (their average stars, 1-5), and
                "app_all_ratings_count" (all new ratings, star-only and written
                together) and "app_all_ratings_avg" (their average stars, 1-5).
                Written reviews are a small share of all ratings and skew lower.
                The two all-ratings series have no point on a day with no net new
                ratings or when the store's totals fell; over a range, weight each
                day's "app_all_ratings_avg" by "app_all_ratings_count".
            start_time: Start of window as epoch milliseconds. Omitted, it is 7 days
                ago, so a call that passes neither bound covers the last 7 days.
            end_time: End of window as epoch milliseconds. Omitted, it is now.
            max_data_points: Maximum number of data points to return.

        Returns:
            A list of points, time-ordered ascending by ``timestamp``. Each point
            carries a flat ``value`` scalar (the polarity for sentiment, the count for
            mentions); read that instead of walking the nested ``metricValue.value``
            (count metrics) or ``metricValue.value.value`` (value metrics). A point
            with no reading omits ``value``. For the current reading and its change,
            take the last point's ``value`` and subtract the prior point's; a window
            with 0 or 1 point has no derivable trend, so widen ``start_time``.
        """
        params: Dict[str, Any] = {}
        if start_time is not None:
            params["startTime"] = start_time
        if end_time is not None:
            params["endTime"] = end_time
        if max_data_points is not None:
            params["maxDataPoints"] = max_data_points
        return self._get(
            f"/api/v2/metrics/entity/{_segment(symbol, 'symbol')}/metric/{_segment(metric_type, 'metric_type')}",
            params=params,
        ).json()

    def get_metrics_distribution(
        self,
        symbol: str,
        metric_type: str = "mentions",
        dimension: str = "source",
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
    ) -> MetricDistribution:
        """Get a metric broken down by dimension (e.g., mentions or sentiment by source).

        ``distribution`` maps each dimension value to a number, and ``valueType``
        says what the number is. For a count metric such as "mentions" or
        "creators" it is ``"SHARE_PERCENT"``: each value is that source's
        percentage share of the total, summing to about 100. For "sentiment" it
        is ``"MEAN"``: each value is that source's mean polarity over the window,
        in [-1, 1], the same numbers as the API's
        ``/api/v2/metrics/entity/{symbol}/metric/sentiment/mean-by/source``.

        Args:
            symbol: Stock ticker symbol (e.g. "AAPL").
            metric_type: Metric to break down, e.g. "mentions" (default),
                "creators" or "sentiment". "sentisense_score" has no per-source
                split, and "sentisense_rating" has no source breakdown; both
                answer with an empty distribution.
            dimension: Dimension to break down by (e.g. "source").
            start_time: Start of window as epoch milliseconds. Omitted, it is 7 days
                ago, so a call that passes neither bound covers the last 7 days.
            end_time: End of window as epoch milliseconds. Omitted, it is now.
        """
        params: Dict[str, Any] = {"dimension": dimension}
        if start_time is not None:
            params["startTime"] = start_time
        if end_time is not None:
            params["endTime"] = end_time
        return self._get(
            f"/api/v2/metrics/entity/{_segment(symbol, 'symbol')}/distribution/{_segment(metric_type, 'metric_type')}",
            params=params,
        ).json()

    def get_metrics_slices(self, symbol: str, metric_type: str) -> List[MetricSlice]:
        """List the slice dimensions the API reports for one stock or entity's metric.

        Returns a list of :class:`~sentisense.types.MetricSlice`, one per dimension, each
        with the values seen. Today it returns the same single row for every stock, entity
        and metric: the entity's own type marker, ``dimension`` ``"type"`` with ``values``
        ``["root"]``. It does not list ``"source"`` or ``"publisher"``, so do not use it to
        find what :meth:`get_metrics_distribution` accepts: pass ``dimension="source"`` (or
        ``"publisher"``) to that method directly. A metric with no slices returns ``[]``.
        Every API key receives the same response; the call counts against your monthly
        quota.

        Example::

            for s in client.get_metrics_slices("AAPL", "mentions"):
                print(s.dimension, s.displayName, sorted(s.values))

        Args:
            symbol: Stock ticker symbol (e.g. "AAPL") or entity urlSlug, as
                :meth:`get_metrics` takes.
            metric_type: Metric type key, e.g. "mentions" or "sentiment".

        Raises:
            ValueError: ``symbol`` or ``metric_type`` is empty, whitespace only, ``.``
                or ``..``. No request is sent.
        """
        path = (
            f"/api/v2/metrics/entity/{_segment(symbol, 'symbol', strict=True)}"
            f"/metric/{_segment(metric_type, 'metric_type', strict=True)}/slices"
        )
        return self._parse_list(self._get(path).json(), MetricSlice)

    def get_metrics_mean_by(
        self,
        symbol: str,
        metric_type: str = "sentiment",
        dimension: MetricDimension = "source",
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
        weighting: Optional[Literal["mentions"]] = None,
    ) -> Dict[str, float]:
        """Get the mean of a metric per source, publisher or type over a window.

        Returns a flat dict of dimension value to mean, e.g. ``{"News": 0.42, "Reddit":
        -0.05}``. For "sentiment" by "source" each value is that source's average polarity in
        [-1, 1], the mean of its daily readings with each day counting once: the same numbers
        :meth:`get_metrics_distribution` returns for "sentiment". Pass
        ``weighting="mentions"`` to weight each day by its mentions instead, so each mention
        counts once; values with fewer than 10 mentions in the window are then left out. A
        window with no data returns ``{}``. Every API key can call it; each call counts
        against your monthly quota.

        Example::

            by_source = client.get_metrics_mean_by("AAPL", "sentiment", "source", weighting="mentions")
            print(max(by_source, key=by_source.get))

        Args:
            symbol: Stock ticker symbol (e.g. "AAPL") or entity urlSlug (e.g. "Nancy-Pelosi").
            metric_type: Metric to average, e.g. "sentiment" (default) or "mentions".
            dimension: What to group by: "source" (default), "publisher" or "type".
            start_time: Start of window as epoch milliseconds. Omitted, it is 7 days ago.
            end_time: End of window as epoch milliseconds. Omitted, it is now.
            weighting: "mentions" (sentiment only) to count each mention once instead of
                each day.

        Raises:
            ValueError: ``symbol``, ``metric_type`` or ``dimension`` is empty, whitespace
                only, ``.`` or ``..``. No request is sent.
        """
        path = (
            f"/api/v2/metrics/entity/{_segment(symbol, 'symbol', strict=True)}"
            f"/metric/{_segment(metric_type, 'metric_type', strict=True)}"
            f"/mean-by/{_segment(dimension, 'dimension', strict=True)}"
        )
        params: Dict[str, Any] = {}
        if start_time is not None:
            params["startTime"] = start_time
        if end_time is not None:
            params["endTime"] = end_time
        if weighting is not None:
            params["weighting"] = weighting
        return self._get(path, params=params).json()

    def get_metrics_baselines(self, symbol: str, metric_type: str) -> MetricBaselines:
        """Get the weekly baselines for one stock or entity's metric.

        Returns a :class:`~sentisense.types.MetricBaselines`: a historical baseline (the
        entity against its own past) and a peer baseline (against comparable entities),
        keyed ``"HISTORICAL_WEEKLY"`` and ``"PEER_WEEKLY"`` under ``baselines``. A type is
        absent when no baseline has been computed for it yet, and ``availableBaselines``
        lists the keys present. Read the units note on
        :class:`~sentisense.types.MetricBaselineWeek` before comparing a baseline with a
        daily reading: baseline values are means over stored rows, not the daily series'
        unit. Every API key can call it; each call counts against your monthly quota.

        Example::

            b = client.get_metrics_baselines("AAPL", "sentiment")
            for week in b["baselines"].get("HISTORICAL_WEEKLY", {}).get("weeklyData", []):
                print(week["weekOf"], week["averageValue"])

        Args:
            symbol: Stock ticker symbol (e.g. "AAPL") or entity urlSlug (e.g. "Tim-Cook").
            metric_type: Metric type key, e.g. "sentiment" or "mentions".

        Raises:
            ValueError: ``symbol`` or ``metric_type`` is empty, whitespace only, ``.`` or
                ``..``. No request is sent.
        """
        path = (
            f"/api/v2/metrics/entity/{_segment(symbol, 'symbol', strict=True)}"
            f"/baselines/{_segment(metric_type, 'metric_type', strict=True)}"
        )
        return self._get(path).json()

    # ── News event counts and headline scores (v2 metrics) ────────

    @staticmethod
    def _news_window(
        days: Optional[int], from_date: Optional[str], to_date: Optional[str]
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {}
        if days is not None:
            params["days"] = days
        if from_date is not None:
            params["from"] = from_date
        if to_date is not None:
            params["to"] = to_date
        return params

    def get_event_counts(
        self,
        symbol: str,
        days: Optional[int] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
    ) -> PreviewResult[EventCounts]:
        """Get daily news event counts for a stock or entity.

        Per closed US Eastern day: the news headlines tagged to the entity, how many our
        events model classified, how many report no event, and how many fall in each
        category (results, product news, analyst actions, deals, legal, people, macro).
        ``data["categories"]`` lists each category with the story event types it groups.
        These are daily counts: no single headline's event type is returned.

        ``data`` is a dictionary typed by :data:`~sentisense.types.EventCounts`; read the
        window with ``data["from"]`` and ``data["to"]``. Today is never served, a day not
        counted yet is absent (``data["asOf"]`` is the newest day served), and
        ``data["coverageStart"]`` names the first day served when the window reaches back
        before the entity's coverage began.

        A PRO key receives the window asked for. A free key receives the last 7 closed days
        whatever it asks for, with ``result.is_preview`` set.

        Example::

            result = client.get_event_counts("AAPL", days=7)
            for day in result.data["days"]:
                print(day["date"], day["withEvent"], day["categories"]["PRODUCT"])

        Args:
            symbol: Stock ticker (e.g. ``"AAPL"``) or entity urlSlug, as :meth:`get_metrics`
                takes.
            days: Closed days ending with yesterday (New York), 1 to 90. Omitted, the API
                uses 30. Not combined with ``from_date`` and ``to_date``.
            from_date: First day, ``"YYYY-MM-DD"`` (US Eastern), 2026-10-07 or later. Give it
                with ``to_date``.
            to_date: Last day, ``"YYYY-MM-DD"``, on or after ``from_date``; a later day than
                yesterday is served as yesterday. The window holds at most 366 days.

        Raises:
            ValueError: ``symbol`` is empty, whitespace only, ``.`` or ``..``. No request is
                sent.
            NotFoundError: ``symbol`` matches no known entity.
            APIError: HTTP 400 ``invalid_parameter`` for a window the API cannot serve.
        """
        return self._unwrap(
            self._get(
                f"/api/v2/metrics/entity/{_segment(symbol, 'symbol', strict=True)}/event-counts",
                params=self._news_window(days, from_date, to_date),
            ).json(),
        )

    def get_market_event_counts(
        self,
        days: Optional[int] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
    ) -> PreviewResult[EventCounts]:
        """Get daily news event counts for the whole market.

        The market-wide form of :meth:`get_event_counts`: every news headline of the day,
        each counted once, with ``data["entity"]`` set to ``"market"``. Same window
        arguments, same response, same free preview of the last 7 closed days.
        """
        return self._unwrap(
            self._get(
                "/api/v2/metrics/market/event-counts",
                params=self._news_window(days, from_date, to_date),
            ).json(),
        )

    def get_headline_scores(
        self,
        symbol: str,
        days: Optional[int] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
    ) -> PreviewResult[HeadlineScores]:
        """Get daily headline score counts for a stock or entity.

        Per closed US Eastern day: how many of the entity's news headlines our decision
        models scored, how many scored strongly on each score (``UNCERTAINTY``,
        ``PROMOTION``, ``RESOLUTION``), and the count at each level. ``data["scores"]``
        defines each score: ``strongFrom`` on the 0 to 100 scale and its levels. These are
        daily counts, not the SentiSense Score, and no single headline's score is returned.

        ``data`` is a dictionary typed by :data:`~sentisense.types.HeadlineScores`, with the
        same window keys, preview and absence rules as :meth:`get_event_counts`.
        ``strongHeadlines`` counts a headline once however many scores were strong on it.

        Example::

            result = client.get_headline_scores("AAPL", days=7)
            for day in result.data["days"]:
                print(day["date"], day["strongHeadlines"], day["scores"]["UNCERTAINTY"]["strong"])

        Args:
            symbol: Stock ticker (e.g. ``"AAPL"``) or entity urlSlug.
            days: Closed days ending with yesterday (New York), 1 to 90. Omitted, the API
                uses 30. Not combined with ``from_date`` and ``to_date``.
            from_date: First day, ``"YYYY-MM-DD"`` (US Eastern), 2026-10-07 or later. Give it
                with ``to_date``.
            to_date: Last day, ``"YYYY-MM-DD"``, on or after ``from_date``; a later day than
                yesterday is served as yesterday. The window holds at most 366 days.

        Raises:
            ValueError: ``symbol`` is empty, whitespace only, ``.`` or ``..``. No request is
                sent.
            NotFoundError: ``symbol`` matches no known entity.
            APIError: HTTP 400 ``invalid_parameter`` for a window the API cannot serve.
        """
        return self._unwrap(
            self._get(
                f"/api/v2/metrics/entity/{_segment(symbol, 'symbol', strict=True)}/headline-scores",
                params=self._news_window(days, from_date, to_date),
            ).json(),
        )

    def get_market_headline_scores(
        self,
        days: Optional[int] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
    ) -> PreviewResult[HeadlineScores]:
        """Get daily headline score counts for the whole market.

        The market-wide form of :meth:`get_headline_scores`: every news headline of the day,
        each counted once, with ``data["entity"]`` set to ``"market"``. Same window
        arguments, same response, same free preview of the last 7 closed days.
        """
        return self._unwrap(
            self._get(
                "/api/v2/metrics/market/headline-scores",
                params=self._news_window(days, from_date, to_date),
            ).json(),
        )

    # ── Entity metrics endpoints (DEPRECATED: use get_metrics / get_metrics_distribution) ──

    # ── Indexes ──────────────────────────────────────────────────

    def list_indexes(self) -> IndexListResponse:
        """List every index the platform publishes.

        Returns a discovery envelope with one :class:`IndexListing` per index:
        id, display name, one-line description, the scale it lives on, its
        access tier, and where its richest view lives.

        Iterate this rather than hardcoding ids. Every ``indexId`` it advertises
        resolves on :meth:`get_index` and :meth:`get_index_history`.
        """
        return IndexListResponse.from_dict(self._get("/api/v1/indexes").json())

    def get_index(self, index_id: str) -> IndexSnapshot:
        """Return the latest reading for one index.

        Two archetypes share one envelope. A basket index (``fed-sentiment``,
        ``ai-sentiment``) populates ``constituents``, ``basketSize``,
        ``coverage`` and ``totalMentions``; a composite index (``market-mood``)
        returns ``None`` for all four *by construction*, because it is built
        from signals rather than entities. Check for ``None`` before iterating
        ``constituents``.

        For Market Mood specifically, this is the narrowed view. The phase band,
        weekly change, per-signal breakdown and per-sector map live on
        :meth:`get_market_mood`, and both report the same headline number.

        Args:
            index_id: Slug from :meth:`list_indexes`, e.g. ``"fed-sentiment"``.
        """
        return IndexSnapshot.from_dict(self._get(f"/api/v1/indexes/{_segment(index_id, 'index_id')}").json())

    def get_index_history(self, index_id: str, days: int = 180) -> IndexHistoryResponse:
        """Return an index's historical scalar series, for charting.

        Point spacing follows the index rather than the calendar, and thin or
        low-coverage buckets are withheld, so the series can be shorter than
        ``days`` and can contain gaps. Plot against each point's ``date``.

        Args:
            index_id: Slug from :meth:`list_indexes`.
            days: Days of history to return. Defaults to the API's own 180.
        """
        return IndexHistoryResponse.from_dict(
            self._get(f"/api/v1/indexes/{_segment(index_id, 'index_id')}/history", params={"days": days}).json()
        )

    # ── Trackers ─────────────────────────────────────────────────

    def list_trackers(self) -> TrackerListResponse:
        """List every publicly-visible tracker.

        Returns a discovery envelope with one ``TrackerListing`` per tracker:
        id, display name, category, one-line description, viewType (the
        renderer hint), and the methodology anchor to link out to.
        """
        return TrackerListResponse.from_dict(self._get("/api/v1/trackers").json())

    def get_tracker(
        self,
        tracker_id: str,
        *,
        filter: Optional[Union[str, Mapping[str, str]]] = None,
        **params: Any,
    ) -> PreviewResult[TrackerSnapshot]:
        """Return the standardized snapshot envelope for one tracker.

        The wire response is the unified preview envelope
        ``{isPreview, previewReason, totalCount?, data: TrackerSnapshot}``;
        the SDK wraps it as a :class:`PreviewResult` so you can:
        ``snapshot = client.get_tracker("institution-concentration")``,
        then read ``snapshot.is_preview``, ``snapshot.total_count``, and
        ``snapshot.data`` (a :class:`TrackerSnapshot`).

        Dispatch on ``snapshot.data.viewType`` to pick a renderer.
        ``"table"`` rows live at ``snapshot.data.rows``; ``"choropleth"``
        regions live at ``snapshot.data.geo``; etc.

        The ``trending-products`` tracker ranks products by mention volume and weekly
        growth. For changes in attention across sources, declines included, use
        :meth:`get_pulse_trending`.

        Args:
            tracker_id: Slug from :meth:`list_trackers`, e.g.
                ``"institution-concentration"``.
            filter: Narrows a tracker that declares filters (see
                ``TrackerListing.filters``). A dict such as
                ``{"state": "TX", "category": "local"}`` or the wire string
                ``"state:TX,category:local"``. An unknown key or value, or a
                filter on a tracker with none, raises :class:`APIError` with
                ``code == "invalid_filter"`` and ``status_code == 400``.
            **params: Provider-specific query parameters, e.g.
                ``scope="nasdaq100"`` for ``market-heatmap`` or ``category=""``
                for the institution rankings. A ``scope`` the tracker does not
                serve raises :class:`APIError` with ``code == "invalid_scope"``.
        """
        if filter is not None:
            params["filter"] = _tracker_filter_param(filter)
        body = self._get(f"/api/v1/trackers/{_segment(tracker_id, 'tracker_id')}", params=params).json()
        return self._unwrap(body, item_cls=TrackerSnapshot)

    # ── Screener ─────────────────────────────────────────────────

    def get_screener_fields(self) -> ScreenerFieldCatalog:
        """Every filterable field, with its unit, operators and description.

        Build a filter UI from this rather than hardcoding the list, and you
        inherit new fields as they ship. Returns a
        :class:`~sentisense.types.ScreenerFieldCatalog` with a ``stock`` list
        and an ``etf`` list; the two universes do not share a field vocabulary.

        The ETF ``STRING`` fields (``ISSUER``, ``ASSET_CLASS``,
        ``TRACKED_INDEX``) come back with their ``values`` populated from the
        live universe, so pickers stay current without a client release.
        """
        return ScreenerFieldCatalog.from_dict(self._get("/api/v1/screener/fields").json())

    def list_screens(self) -> List[FeaturedScreen]:
        """The curated screens shipped in the product, each with a runnable plan.

        Each screen's ``plan`` round-trips straight into :meth:`run_screen`
        (or :meth:`run_etf_screen` when ``plan["universe"] == "ETF"``), so a
        curated screen is both a ready-made query and a worked example of the
        plan shape.

        Two conventions in the names are load-bearing: ``+`` means both
        conditions hold, ``vs`` means the two sides disagree.

        Note the filters inside these plans identify their field with ``field``
        rather than ``fieldName``. Both keys are accepted on the way in, so
        read either when inspecting a plan you did not build yourself.
        """
        return [
            FeaturedScreen.from_dict(s)
            for s in (self._get("/api/v1/screener/screens").json().get("screens") or [])
            if s is not None
        ]

    def run_screen(
        self,
        plan: Dict[str, Any],
        *,
        tickers: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> ScreenerResults:
        """Run a screen against the stock universe.

        A plan is ``{"filters": [...], "sort": {...}}``. Every filter is
        ``{"fieldName": "<FIELD>", "op": "<OP>", "value": <number>}``, ANDed
        together; there is no OR, so run two screens and merge. Operators are
        ``GTE``, ``LTE``, ``GT``, ``LT``, ``EQ``, ``NEQ``, ``IN``, ``NOT_IN``,
        and ``sort`` is ``{"fieldName": "...", "dir": "ASC" | "DESC"}``.

        Three field semantics are worth stating outright, because guessing them
        wrong produces a screen that looks fine and means nothing:

        * ``ANALYST_RATING_MEAN`` is **inverted**: it is the vendor's 1-to-5
          scale where ``1.0`` is strong buy. Bullish is ``LTE 2.5``, not
          ``GTE``. Prefer ``ANALYST_BUY_RATIO_PCT``, which runs the intuitive
          direction.
        * ``MA_CROSS_STATE`` is **ordinal**, not a percentage: ``1`` golden
          cross (50-day above 200-day), ``-1`` death cross, ``0`` neither. Use
          ``EQ``.
        * ``SENTIMENT_DIRECTION`` is the sign of the 7-day SentiSense Score
          (``1`` / ``0`` / ``-1``) with a neutral band of plus-or-minus 5.
          Despite the name it is not sentiment polarity, and ``0`` matches only
          an exact zero, so it returns almost nothing.

        Filter the Score fields (``SENTI_SCORE_7D``, ``SENTI_SCORE_1M``,
        ``SCORE_CHANGE_7D``) on the band edges 5 / 13 / 23, not on
        polarity-scale values like ``0.5``, which behave as "any positive
        score". Nulls never match in either direction, so a screen returning
        fewer rows than expected is usually a coverage question rather than a
        threshold one.

        Args:
            plan: The filter and sort plan. Take one from :meth:`list_screens`
                or build your own.
            tickers: Optional ticker subset, for screening a watchlist.
                Omitted means the whole tracked universe.
            limit: Rows to return. Defaults to 100 server-side, caps at 500.
                It sits next to the plan on the request rather than inside it,
                because a plan is a stored object and paging is a transport
                concern.

        Returns:
            A :class:`~sentisense.types.ScreenerResults` whose ``matched``
            counts the rows the plan matched before ``limit`` was applied.
        """
        body: Dict[str, Any] = {"plan": plan}
        if tickers is not None:
            body["tickers"] = tickers
        if limit is not None:
            body["limit"] = limit
        return ScreenerResults.from_dict(
            self._post("/api/v1/screener/execute", json=body).json()
        )

    def run_etf_screen(
        self,
        plan: Dict[str, Any],
        *,
        tickers: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> EtfScreenerResults:
        """Run a screen against the ETF universe.

        Same request shape as :meth:`run_screen`, against a different field
        vocabulary: take the ETF names from
        ``get_screener_fields().etf``. ``IN`` / ``NOT_IN`` take a ``values``
        list instead of ``value`` and are the operators for the string fields
        (``ISSUER``, ``ASSET_CLASS``, ``TRACKED_INDEX``).

        ``CONSTITUENTS_WEIGHTED_SENTISENSE`` is the holdings-weighted
        SentiSense Score across what the fund owns, and is usually the one you
        want; ``DIRECT_SENTISENSE`` is the Score from chatter about the fund
        ticker itself, which on a broad index fund is mostly macro noise.
        ``WEIGHT_COVERED_PCT`` tells you how much of the fund's weight had
        constituent data behind the weighted number.

        Args:
            plan: The filter and sort plan.
            tickers: Optional ETF ticker subset. Omitted means every tracked fund.
            limit: Rows to return. Defaults to 100 server-side, caps at 500.
        """
        body: Dict[str, Any] = {"plan": plan}
        if tickers is not None:
            body["tickers"] = tickers
        if limit is not None:
            body["limit"] = limit
        return EtfScreenerResults.from_dict(
            self._post("/api/v1/screener/etfs/execute", json=body).json()
        )
