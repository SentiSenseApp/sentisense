# Changelog

## 1.0.0

From this release on, a name or a shape is removed only in a new major version. The README ends with
what to use for each name that is gone.

### Changed

- A price can be missing. Price fields are typed `Optional` on `ExtendedHoursInfo`,
  `EarningsReaction`, `EarningsOutcomeStatistics`, `EarningsStatisticsDeviation` and
  `RankedReportedEarnings`, because an account without market prices gets `None` there. Check for
  `None` before you compute with one.
- Entity ids read `kb-person-65` everywhere (`kbEntityId`, `entityId` and an entity's own `id`),
  whichever spelling the API sent. Methods that take an id accept both spellings.
  Ids you stored as `kb/person/65`, and code that compares with that spelling, stop matching:
  replace the two slashes with dashes.
- `EntityDetail.relatedEntities` holds the new `RelatedEntity`. It has no `id`, and `relation`
  is there and no longer on `EntityDetailRow`.
- `get_stock_options_intraday_history` is typed as it answers: `data` is `None` on a free preview.
- The five rating counts on `AnalystConsensus` can be `None`. On a free preview they are hidden:
  `withheld_fields` names them.

- `yaml.safe_dump` no longer accepts entity rows, fundamentals and breakdown rows as they come. They
  are still dictionaries, of a type that names the replacement of a removed key: pass `dict(row)`, or
  `json.loads(json.dumps(answer))` for a whole answer. What `to_dict()` returns dumps as it is.

### Removed

Asking for one of these raises an error that names what to use instead, `.get()` included.

- `get_popular_kb_entities()` and the `KBEntity` type: use `get_popular_entities()` and
  `OntologyEntity`.
- `Story.clusterId`: use `Story.id`.
- `StockDetail.name`: use `simpleName` or `companyName`.
- `id` and `iconUrl` on the rows of `get_stock_entities`, `get_popular_entities` and
  `relatedEntities`: use `urlSlug`.
- `DocumentSearchResponse.searchTicker`: use `matchedEntities`.
- `sharesOutstanding`, `source` and `dataSource` on fundamentals: use
  `weightedAverageSharesDiluted` or `weightedAverageSharesBasic`, and `lineSources`.
- `source` on analyst consensus history points, `SimilarStock.kbEntityId`,
  `RankedEarnings.rankingVersion` and `StockRating.betaNotice`: nothing replaces them.
- `hierarchicalKey` on `get_stock_metrics_breakdown` rows: use `entityId`.

## 0.90.0

### Added

- Filter `get_stories` by `ticker` and search `list_institutions` by name or slug with `q`.
- Sort `get_stock_holders` by `sharesChange` when you supply a `limit`.
- Page through `get_analyst_market_activity` with `limit` and `offset`, and filter by `action_types`.
- Set `limit` on `get_short_interest` and `get_short_volume` to request a shorter history.
- `to_dict()` on every model and on `PreviewResult` returns plain, JSON-ready data under the API's
  own field names, fields the model does not declare included.
- `IndexHistoryPoint.smoothed` and `IndexHistoryResponse.smoothingDays`: the trailing mean of the
  published readings, and the number of calendar days behind it.
- `matchedEntities` on `DocumentSearchResponse`: the entities a search resolved to, typed by the new
  `MatchedEntity`. Set by `search_documents` and `get_documents_by_entity`.
- `cik` on the entity `get_entity` returns: a company's SEC number, as ten-digit text.
- `epsBasis` on quarterly analyst estimates and on past surprises, and `actualRevenue` on past
  surprises.

### Changed

- Reading a name that does not exist says what the object is and what to write instead: `is_preview`
  for `isPreview`, `price.currentPrice` for `price.current_price`, `result.data["..."]` for a
  dictionary payload. It is still an `AttributeError`.
- A price the response does not carry now reads as `None`, not `0.0`, on `StockPrice`,
  `ExtendedHoursInfo`, `EarningsReaction`, `EarningsOutcomeStatistics` and
  `RankedReportedEarnings.importance`. A price sent as `null` already read as `None`.

### Fixed

- `StockPrice.extendedHours` and `StockQuote.extendedHours` are `ExtendedHoursInfo` objects, as
  typed, so `price.extendedHours.price` works. They came back as plain dictionaries;
  `extendedHours["price"]` and `.get("price")` still work.
- A proxy that refuses the connection (a 4xx answer such as 403 or 407) raises `NetworkError` at
  once instead of after four attempts. A proxy's 5xx answer is still retried.

### Deprecated

- `StockRating.betaNotice`, which is now always an empty string.

## 0.89.0

### Added

- Consumer Pulse covers trending products and companies, products by ticker,
  company social activity, attention for a list of entities and new discoveries.
- `get_entity` returns an entity profile and relationships by slug.
- `get_what_changed` compares SEC risk factors across filings, with optional
  `form` and `limit` filters.

## 0.88.0

### Added

- `StockPrice.expiresEpochSecond` gives the cache expiration in Unix seconds.
  `InsiderTrade.isPlanPurchase` flags purchases made by a plan. Both fields are optional.
- `PreviewResult.withheld_fields` lists paths masked, omitted or shortened in a Free preview.
  An empty list means nothing was withheld. The value is `None` when the list is absent.

### Fixed

- Refused connections and unknown hosts (`EAI_NONAME`) now raise `NetworkError` immediately.
  Temporary DNS failures (`EAI_AGAIN`) still retry with backoff. Both DNS failures keep
  the error code `ENOTFOUND`.
  Timeouts, dropped connections, rate limits and server errors keep their existing retry behavior.

## 0.87.1

### Deprecated

- `source` on fundamentals periods.

## 0.87.0

### Added

- `get_metrics_mean_by(symbol, metric_type="sentiment", dimension="source", start_time=None,
  end_time=None, weighting=None)` returns the mean of a metric per source, publisher or type as
  a `Dict[str, float]`. `weighting="mentions"` weights each day by its mentions, so each mention
  counts once. The `dimension` values are the new `MetricDimension` literal.
- `get_metrics_baselines(symbol, metric_type)` returns the weekly historical and peer baselines
  for a metric, typed by the new `MetricBaselines`, `MetricBaseline`, `MetricBaselineWeek`,
  `MetricBaselineDay` and the `MetricBaselineType` literal. Baseline values are means over stored
  rows, not the daily series' unit; the types' docstrings say how to compare them.

## 0.86.0

### Added

- `get_popular_entities()` returns the most-followed people, products and companies, typed by
  the new `OntologyEntity`. It reads `GET /api/v1/ontology/entities/popular`.

### Changed

- `search_entities(q, type=None, limit=None)` keeps its name and arguments and now reads
  `GET /api/v1/ontology/entities/search`. `/api/v1/kb` is the earlier name for these routes; it
  still works and is deprecated.
- A fundamentals period's `source` is `""` (an empty string) where it used to be `"PROVIDER"`:
  no line on the period comes from the company's SEC filing. `"SEC"` and `"CURATED"` are unchanged.

### Deprecated

- `get_popular_kb_entities()` is the earlier name of `get_popular_entities()`. It still works,
  returns the same rows and emits a `DeprecationWarning`.
- `KBEntity` is the earlier name of `OntologyEntity` and stays exported as an alias of the same
  type.
- `source` on `AnalystConsensusHistoryPoint` is deprecated. The API now always sends it as an
  empty string; it stays in the type so existing code keeps working, and will be removed in a
  future version. Stop reading it.

## 0.85.0

### Added

- `get_fundamentals_pe(ticker, interval=None, range=None, from_date=None, to_date=None)` for
  `GET /api/v1/stocks/fundamentals/pe`: the trailing and forward P/E at the latest price, and
  the trailing P/E over time, typed by the new `FundamentalsPe` (blocks `FundamentalsPeTrailing`,
  `FundamentalsPeForward`, `FundamentalsPeFiscalYear`, `FundamentalsPeHistory`,
  `FundamentalsPePoint`). Trailing P/E uses diluted GAAP EPS for the last twelve months, from
  the filings public before each history date; forward P/E uses the analysts' mean EPS
  estimate for the next twelve months. `interval` is `"daily"`, `"weekly"`, `"quarterly"` (the
  server default) or `"annual"`; `range` is `"1Y"` to `"MAX"` and is not combined with
  `from_date` or `to_date`. `forward["fy1"]` and `forward["fy2"]` are PRO: a free key gets them
  for the sample companies only, and no such keys otherwise. The response carries no prices.
- `ScreenerRow` declares `mentionsLast3D` and `mentionsPrior3D`, the mention counts over the
  last 3 complete New York days and the 3 days before them, the two numbers `mentionVelocity`
  compares. Each is `None` for a stock with no mention history.
- `health()` checks that the API answers and accepts your key, without raising. It sends one
  request, with no retries, to `GET /api/v1`, the API's key check, and returns a `HealthStatus`:
  `ok`, `reachable` (an HTTP response arrived), `key_valid` (`True`, `False` on a 401 or 403,
  `None` when the response says nothing about the key), `status_code`, `latency_ms` and
  `error`, the exception any other method would have raised. The call does not count toward
  the monthly allowance; the per-minute limit still applies.
- `NetworkError`, raised when no HTTP response arrived: a DNS failure, a refused or dropped
  connection, a proxy that refused the tunnel, a TLS failure or a timeout. It is a
  `SentiSenseError`, so `except SentiSenseError` now catches these. `message` gives the
  underlying reason ("Failed to resolve ...", "Connection refused", "Tunnel connection failed:
  403 Forbidden") without urllib3's retry wrapping, `code` names it (`"timeout"`,
  `"proxy_error"`, `"ssl_error"`, `"ENOTFOUND"`, `"ECONNREFUSED"`, `"ECONNRESET"`, or
  `"network_error"`), `status_code` is `None`, and the original `requests` exception is its
  `__cause__` (its `request` stays readable on the `NetworkError`). It is also a
  `requests.exceptions.ConnectionError`, so handlers that catch `requests.ConnectionError` or
  `requests.RequestException` keep working.
- Every client method now declares the shape it returns. The 31 methods that returned plain
  dictionaries (profile, sentiment, chart bars, fundamentals, short interest and float, analyst
  consensus, coverage and calls, Market Mood, story detail, metrics and more) are annotated with
  `TypedDict`s naming each key, and `get_tracker()` declares `PreviewResult[TrackerSnapshot]`.
  New exported types include `StockProfile`, `StockSentiment`, `ChartDataPoint`,
  `AnalystConsensus`, `MarketMood`, `StoryDetail`, `HistoricalRevenue` and `ServingMetric`;
  `InstitutionDetail` gains `successor`, `predecessors` and typed `optionPositions`.
  `get_stock_metrics_breakdown()` keeps `Dict[str, Any]` until its response is documented.
- `AnalystEarningsSurprise` declares `surpriseFlag` (`"SIGN_FLIP"` or `"OUTSIZED"` when the
  surprise percent is withheld).

### Changed

- Dropped connections and timeouts are retried. A failure with no response is retried up to
  `max_retries` times with the same backoff as a server error (about 1, 2 and 4 seconds, plus
  up to a second of jitter), then raised as `NetworkError` with "(gave up after N attempts)"
  in its message. Before, it escaped at once as a raw `requests` exception. With the default
  `max_retries=3`, a machine that cannot reach the API now takes 7 to 10 seconds to fail
  instead of failing at once, and a server that never answers takes up to four times `timeout`
  plus the backoff (about two minutes at the default 30 seconds). A request that timed out
  waiting for its response is sent again; the only non-GET calls are the read-only screener
  runs. Pass `max_retries=0` to fail at once.
- Handlers that caught the narrower `requests` errors no longer match: a timeout used to arrive
  as `requests.exceptions.Timeout`, a proxy failure as `ProxyError`, a TLS failure as
  `SSLError` and a body cut off mid-read as `ChunkedEncodingError`. Catch `NetworkError` and
  check `code` (`"timeout"`, `"proxy_error"`, `"ssl_error"`) instead.
- `get_earnings_calendar(week=, time=)`, `list_institutions(sort=)` and
  `get_documents_by_source(sort=)` are typed to the values the API accepts, as `Literal`s. A
  type checker now flags a plain `str` variable passed there; pass a literal or annotate the
  variable with the `Literal` type.

The consensus types declare each moment once, in epoch seconds: `updatedAtEpoch` on
`AnalystConsensus` and `observedAtEpoch` on a consensus history point. The ISO strings the API
sends beside them, `updatedAt` and `observedAt`, stay readable with `.get()`.

Nothing in the typing changes runtime values: the methods return the same plain dictionaries,
and keys a type does not declare are still there. A type checker sees more: a result assigned to
a `Dict[str, Any]` variable or passed where a `Dict[str, Any]` is expected, or a key set on it,
is now an error. Annotate results with the new types or `Mapping[str, Any]`, and read keys a
type does not declare with `.get()`.

## 0.84.0

### Added

- Sector sentiment rows type the sector's own Score shifts and most mentioned stocks.
  `get_sentiment_sectors()` rows gain `scoreShifts` (a list of `SentimentSectorScoreShift`):
  the sector's largest SentiSense Score shifts, up to 5 `"improving"` stocks (largest first)
  then up to 5 `"deteriorating"` (most negative first). `scoreChange7d` is the 7-day average
  Score minus the 30-day average, two windows ending the same day, not the change since a week
  ago. They also gain `mostMentioned` (a list of `SentimentSectorMostMentioned`): up to 5
  stocks by mentions over the last 7 days, each with its `mentionShare` of the sector's
  `totalMentions` and, when it has one, its 7-day Score. A mention count is attention only and
  says nothing about direction. Each list is empty when nothing qualified, and `None` on an
  older server or a snapshot written before the fields existed.

## 0.83.0

### Added

- Four methods for the API's daily news counts. `get_event_counts(symbol)` and
  `get_market_event_counts()` count, per closed US Eastern day, the news headlines our events
  model classified and how many fall in each of seven categories; `get_headline_scores(symbol)`
  and `get_market_headline_scores()` count the headlines our decision models scored strongly
  for uncertainty, promotional framing and resolution stage. Each takes `days` (1 to 90) or
  `from_date` and `to_date`, and returns a `PreviewResult` whose `data` is a dictionary typed by
  the new `EventCounts` or `HeadlineScores`; read the window as `data["from"]` and `data["to"]`.
  A free key receives the last 7 closed days. They need the server release that serves these
  routes.

## 0.82.0

### Added

- `get_insider_trades()` takes an optional keyword `limit`: the newest `limit` rows of the
  same window, with `result.total_count` holding the number of rows in the whole window on
  every tier. The server caps it at 1000 and rejects a value below 1. Omitting it returns
  every row, as before, and sends exactly the request earlier versions sent. It needs the
  server release of the week of 2026-11-23; an older server ignores it and returns every row.

## 0.81.1

### Fixed

- The `get_earnings_calendar()` docstring now says a PRO key sees the full forward window of
  about 60 days, matching the API. It said about 30 days.

## 0.81.0

### Added

- `AnalystEstimate`, a `TypedDict` naming every key the docs list for one row of
  `get_analyst_estimates().data["estimates"]`: the period (`periodLabel`, `periodType`,
  `fiscalPeriodEnd`), the EPS estimate (`estimateLow`, `estimateMean`, `estimateHigh`,
  `numberOfAnalysts`), the revenue estimate (`revenueLow`, `revenueMean`, `revenueHigh`,
  `numberOfAnalystsRevenue`), and two keys new to the docs, `fiscalQuarter` (such as
  `"Q3 2026"`, the same label as the earnings calendar's) and `calendarPeriod` (the month the
  quarter ends, such as `"Jan 2027"`): set on quarter rows, `None` on year rows. The API already
  sent them all. Rows are still plain dictionaries, so nothing changes at runtime.

### Changed

- `AnalystEstimates.estimates` is now `List[AnalystEstimate]` instead of
  `List[Dict[str, Any]]`. A type checker now knows each row's keys; code that assigns that list
  to a variable annotated `List[Dict[str, Any]]` needs the annotation changed to
  `List[AnalystEstimate]` (or `Sequence[Mapping[str, object]]`).

## 0.80.0

### Added

- `get_stock_holders()` returns a `StockHoldersResult`, a `PreviewResult` that also says
  how the ticker you passed was answered: `requested_ticker` (as you passed it, trimmed
  and upper-cased), `resolution` (`exact`, `spelling`, `share_class` or `rename`) and
  `stored_ticker` (the raw 13F key the quarter's filings are recorded under, not for
  display or joins). Each is `None` when the response does not carry it. The security
  answered for is still the payload's `ticker`. The preview metadata and positional
  construction are unchanged, and the payload reads as before, except that a payload key
  named `requested_ticker`, `resolution` or `stored_ticker` is read with `result["..."]`,
  since those attribute names now carry the envelope's fields. `StockHoldersResult` is
  importable from `sentisense`.

### Fixed

- **Path arguments are now percent-encoded.** Every method that puts a ticker, slug, id or
  metric type into the request path sends it as exactly one path segment, so a value
  containing `?`, `#` or `/` can no longer change which endpoint is called, turn the rest of
  the path into a query string, or cut it off. A `/` inside an argument is now part of that
  value rather than a path separator, and a value that already holds a percent-escape is
  encoded again (`%2F` is sent as `%252F`), so pass values unencoded.
- **`.` and `..` raise `ValueError`.** Neither can name a stock or entity, and URL handling
  collapses both, so the request used to reach a different route. The error names the
  argument and is raised before any request is made.
- Ordinary tickers and slugs are sent exactly as before: `AAPL`, `BRK.B`, `BF-B`,
  `Nancy-Pelosi`, a CIK passed as an int, and the rest. An empty argument still reaches the
  API, which answers it as it always has.
- `get_institutional_bond_flows()` and `get_institutional_option_flows()` no longer say a
  PRO key receives every row. Each list holds up to 50 rows, the largest by total value,
  with no paging past them; a free key receives the top 3, and its `total_count` counts that
  capped list, so it is never more than 50.
- `get_metrics_slices()` no longer presents itself as the way to find what
  `get_metrics_distribution()` can break a metric down by. Today it returns only the
  entity's own type marker (`dimension` `"type"`, `values` `["root"]`); pass
  `dimension="source"` or `"publisher"` to the distribution call directly.
- `get_stock_sentiment()` now says that `sentisenseScore` and `latestDirection` are `None`
  until the day's first reading lands, mid-morning US Eastern, and that `None` there is
  never a Score of zero.
- `get_metrics()` and `get_metrics_distribution()` now state the default window: with
  neither bound passed, the last 7 days.
- `get_earnings_calendar()` documents `week="last"`, the seven days before the current
  week, beside `"this"` and `"next"`.

## 0.79.0

- New `get_sentiment_breadth()`: the daily share of the covered US stock universe leaning
  bullish, neutral or bearish, as a `SentimentBreadth` with `latest` (the newest entry of
  `series`) and `series` (oldest to newest), each a `SentimentBreadthBucket` carrying the
  split by stock and by mention volume plus `sentimentDispersion`. `generatedAt` is Unix
  epoch seconds.
- New `get_sentiment_sectors()`: each GICS sector's news-and-social tone measured against
  the market's own, as a `SentimentSectors` with `marketConsensusRatio` and a
  `SentimentSector` row per sector; `topStock` and `bottomStock` are `SentimentStockRef`
  (`ticker`, `value`).
- New `list_calendars()`: the calendars the API serves, as a `CalendarListResponse` of
  `CalendarListing` rows (`type`, `path`, `description`). It does not count against the
  monthly quota.
- New `get_institutional_bond_flows(report_date)`: the convertible bonds institutions
  reported for a 13F quarter, grouped by company, as a preview result of
  `InstitutionalBondFlow` rows. `bondTickers` is one comma-joined string, not a list. Free
  keys receive the top 3.
- New `get_institutional_option_flows(report_date)`: the call and put positions
  institutions reported for a 13F quarter, by ticker, as a preview result of
  `InstitutionalOptionFlow` rows. These are 13F positions, not the options readings of
  `get_options_overview()` and `get_stock_options_summary()`. Free keys receive the top 3.
- New `get_metrics_slices(symbol, metric_type)`: the dimensions a metric can be split by,
  with the values seen, as a list of `MetricSlice`. A metric with no slices returns `[]`.
- The holders `ticker` (`HoldersHistory.ticker`, and the `ticker` key of
  `get_stock_holders()`) is described in full: the security answered for, per share class
  (`GOOG` is Alphabet's Class C roster, `GOOGL` its Class A), in SentiSense's spelling, and
  possibly different from the ticker requested (`BRKB` gives `BRK.B`, a recognized former
  ticker the current one). Rosters of two classes are separate and must not be added together.

## 0.78.0

- An options summary on a free key carries the monthly dossier allowance:
  `PreviewResult.dossier_allowance`, a `DossierAllowance` with `limit`, `remaining` (full
  dossiers left after this call) and `resetsAt` (Unix epoch seconds). It is set, when
  available, on full dossiers, previews and sample companies alike, and is `None` when the
  response does not carry it, as on a PRO key and on every other endpoint. Earlier versions
  dropped the key while unwrapping. `DossierAllowance` is importable from `sentisense`, and
  `PreviewResult` takes it as a new last constructor argument, so positional construction
  is unchanged.
- A `PreviewResult` restored from a pickle or cache made by an earlier version reads `None`
  for `total_count`, `upgrade`, `sample_company` and `dossier_allowance` when that version
  did not have them, instead of raising `AttributeError`.
- Several options descriptions were corrected to match the API reference. `callOi`, `putOi`
  and `pcOi` are the open interest going into the session, counted at the previous close.
  `atmIv`, `skew25d`, `iv25c` and `iv25p` read the listed expiry closest to 30 calendar days
  out, with no interpolation. `notionalVol`, `premium` and `maxUnusualPremium` are
  estimates at the closing mark, valued at each contract's last trade on a session
  completed from a secondary feed. `OptionsIntradayHistory.cycles` counts the session's
  stored cycles, so `series` can be shorter, and `missingCycles` lists the cycles with no
  stored history. An intraday point's `atmIv` follows a rule related to the end-of-day
  reading but not identical to it, so the two can differ. A free key's overview holds the
  top 25 rows and the top 3 highlights of each board, and the history and intraday history
  descriptions name the sample-company exceptions.

## 0.77.0

- Earnings calendar rows carry the conference call time and webcast link: `EarningsEvent.callTime`
  (an ISO 8601 date-time with the UTC offset, not epoch seconds; it can fall on the day after
  `earningsDate`) and `EarningsEvent.webcastUrl`. Both are `None` unless the company has confirmed the
  date and announced them. This includes the `latestReported` row.

## 0.76.0

- New `search_entities(q, type=None, limit=None)`: find the people, companies, products and
  other entities matching a name, best match first, as a list of `EntitySearchResult` (`name`,
  `urlSlug`, `type`, `ticker`, and on a company `listingCoverage` and `listing`). Pass `urlSlug`
  to `get_metrics`. A query that matches nothing returns `[]`.
- New `get_stock_images(tickers, forced=False)`: icon and logo URLs for up to 600 tickers in one
  call, as a dict of `StockImage` (`iconUrl`, `logoUrl`) keyed by ticker. An ETF carries only
  `iconUrl`, its fund family's image.
- New `get_stock_descriptions(tickers, forced=False)`: company profiles for several tickers, as a
  dict of plain dicts keyed by ticker.
- In both batch lookups a ticker with nothing to return is left out of the dict, and keys are
  spelled as you passed them.
- New `get_popular_stocks()` and `get_popular_stocks_detailed()`: popular tickers, and the same
  stocks as `StockDetail` rows.
- New `get_stock_metrics_breakdown(ticker, metric_type, start_time, end_time)`: one metric for a
  stock broken down by the entities linked to it, returned as a plain dict. `start_time` and
  `end_time` are epoch milliseconds and required.
- `RankedReportedEarnings` declares `afterHoursReactionPct`, the extended-hours move in signed
  percent against the report day's regular close. It is `None` on most rows.
- `StockImage` and `EntitySearchResult` are importable from `sentisense`.

## 0.75.1

- `Story.clusterId` is deprecated: read `Story.id`. The attribute stays and existing code keeps
  working. It is now a copy of `id` and is no longer read from the response.
- `Story.id` falls back to the cluster summary's id when a response has no top-level `id`.

## 0.75.0

- Typed models keep the response keys they do not declare. A field the API adds before this
  package declares it stays readable with `obj.get("name")`, `obj["name"]`, `"name" in obj` or
  `obj.name`, at the top level and inside nested models, and `obj.extra_fields` lists those keys
  as a read-only mapping. Earlier versions discarded them. Declared fields always win; equality,
  `repr()` and `dataclasses.asdict()` stay field-based, and an object built with its constructor
  has no extra fields. `PreviewResult` passes the same access through and now supports `in`.
- New `get_fundamentals_history(ticker, timeframe=None, limit=None)`: up to 40 quarters or 20
  years of full statements, newest first, returned as the API sends them. A period served from an
  SEC-backed record carries `source` (`SEC`, `PROVIDER` or `CURATED`), `lineSources` (the lines
  read from the company's SEC filing, each with its accession number and filing date),
  `sourceRef` and `secFiled`; the four keys are absent on every other period. New opt-in
  annotations `FundamentalsHistory`, `FundamentalsStatement` and `FundamentalsLineSource` type
  the keys.
- Newly declared fields, each `None` when the response omits it: `latestReported` on
  `EarningsCalendar` (a typed `EarningsEvent`, on ticker-filtered requests), `ticker` on
  `Insight`, `seeInstead` on `StockQuote`, `companyName` and `betaNotice` on `StockRating`, and
  `surpriseFlag` on `RankedReportedEarnings`.
- The `get_etf_quote` docstring no longer says `get_stock_quote` answers a fund ticker with an
  HTTP 400; both docstrings now describe the `200` answer and its `seeInstead`.

## 0.74.0

- Analyst action rows from `get_analyst_actions()` and `get_analyst_market_activity()` carry
  `priceTarget`, the price target the firm stated with the action, and `priorPriceTarget`, the
  target it moved from. Each is `None` when the firm stated none or the row is not covered, never
  zero; `priorPriceTarget` is also `None` when the firm kept its target unchanged. Both are PRO:
  free preview rows carry `None` for both. Rows dated before a split of the ticker carry `None`
  for both on `get_analyst_actions()`. Rows remain dictionaries, and calls are unchanged.
- New exported `AnalystAction` type annotates the keys of an action row.

## 0.73.0

- New `get_stock_etfs(ticker, limit=None)`: the ETFs SentiSense tracks that hold a stock, heaviest
  weight first, as a list of `EtfMembership` (`etfTicker`, `etfName`, `weightPct`, `asOfDate`).
  `weightPct` is a percentage (0 to 100), combined across share classes for a company with several;
  `asOfDate` is an ISO date and is per fund. `limit` caps the rows; omit it for all of them. A
  ticker no tracked fund holds returns `[]`. It returns a bare list on every tier.
- `EtfMembership` is importable from `sentisense`.

## 0.72.0

- `get_tracker()` accepts an optional `filter`, a dict such as `{"state": "TX", "category": "local"}`
  or the wire string `"state:TX,category:local"`, to narrow a tracker that declares filters.
  An unknown key or value raises `APIError` with `code == "invalid_filter"` and status 400.
  Existing calls and keyword parameters such as `scope` are unchanged.
- `TrackerListing` gains `filters`: a list of `TrackerFilter` (`key`, `values`), `None` on a
  tracker with no filters.
- `TrackerTableRow` gains the named cells `ticker`, `endsDate` (ISO date) and `statesNamed`, which
  were previously dropped while parsing, and `raw`, the row as received. Any other named cell
  (for example the `market-heatmap` columns) is now readable with `row.get("marketCap")` or
  `row["marketCap"]`.
- `TrackerFilter`, `TrackerListing`, `TrackerSnapshot` and `TrackerTableRow` are importable from
  `sentisense`.

## 0.71.0

- New `get_institution_history(slug_or_cik, quarters=None, tickers=None)`: an institution's 13F
  book filing by filing, newest first, as `InstitutionHistory`. Each `InstitutionHistoryQuarter`
  carries the reported value, positions held and top-10 concentration, and, when the filing
  compares with the quarter before, the position counts and the estimated dollars bought,
  trimmed and exited (`None` otherwise, never zero); `priceEffectUsd` is the remainder after
  `netFlowUsd`, mostly price moves. `tickers` accepts a list and adds
  `positions`: shares and value per filing for each ticker.
- `get_institution_detail()` accepts optional `limit`, `offset`, `sort_by`, `sort_dir`,
  `change_type`, `q` and `min_weight` to page, sort and filter the holdings. `change_type` also
  accepts `"HELD"` (every position still held, whatever its change); values combine as a union.
  Calls without them are unchanged.
- The `InstitutionDetail` annotation gains `priorTotalValueUsd`, `priorPositionsHeld`, `matchTotals`,
  `comparisonStatus` and `comparisonReportDate`. New `InstitutionHolding`
  (`priorValueUsd`, `priorPortfolioWeight`, `estimatedFlowUsd`) and `InstitutionMatchTotals`
  annotations describe a holding row and the filtered-set totals. Every new field is optional
  and absent when it does not apply.

## 0.70.0

- Responses from endpoints that return a `PreviewResult` gain `.sample_company` (wire key
  `sampleCompany`): `True` when a free key received full data because the ticker is one of the
  sample companies, `None` otherwise. It never marks placeholder data.
- On a `PRO_REQUIRED` preview, `.upgrade` may carry `sampleTickers`, the list of sample
  companies whose full data a free key can read.
- KPI coverage rows (`list_kpi_coverage()`) gain an optional `sampleCompany`, `True` on
  the sample companies.

## 0.69.0

- `EarningsEvent` (rows of `get_earnings_calendar()`) gains five optional fields:
  `estimatedRevenue` (consensus revenue), `actualEps` and `actualRevenue`
  (`None` until the company reports), and `epsSurprisePct` and `revenueSurprisePct`
  (`(actual - estimate) / abs(estimate) * 100`, rounded to two decimals; `None` when either side
  is missing or the estimate is 0). A recent row now tells you whether the company beat.
- `EarningsEvent.epsBasis`: `"gaap"` when `actualEps` equals the company's filed GAAP EPS for
  the quarter, `"adjusted"` when it is the company's adjusted figure, `"unknown"` when the
  quarter's statement is not filed yet or the gap is too small to tell; `None` until the company reports. A surprise is only like
  for like when the estimate and the actual share a basis, so show the label next to it.

## 0.68.0

- `get_metrics()` documents four App Store metric types, all daily series for product entities
  that have an app (pass an entity slug such as `"Instagram"`, not a ticker):
  `app_review_count` (new written reviews) and `app_rating` (their average stars, 1 to 5), and
  `app_all_ratings_count` (all new ratings, star-only and written together) and
  `app_all_ratings_avg` (their average stars). Written reviews are a small share of all ratings
  and skew lower. The two all-ratings series have no point on a day with no net new ratings or
  when the store's totals fell; over a range, weight each day's average by the count.

## 0.67.0

- New `get_stock_holders_history(ticker, quarters=None)`, returning
  `PreviewResult[HoldersHistory]`: one stock's institutional ownership quarter by quarter,
  newest first (12 quarters by default, up to 20; free keys see the newest four).
- New `ShareClass` (`ticker`, `primary`). `StockDetail.shareClasses` lists every separately
  listed class of a company, primary first, on the primary class's row of
  `get_all_stocks_detailed()` (the `BRK.B` row lists `BRK.B` then `BRK.A`); it is `None` on
  every other row. `get_stock_profile()` returns the same list as `shareClasses` dicts for such
  a company and omits the key otherwise.
- `get_analyst_estimates()` documents `data["ticker"]`, the listing the per-share figures are
  quoted for (`BRK-A` answers `BRK.B`, `GOOG` answers `GOOGL`). The new `AnalystEstimates`
  TypedDict annotates its keys. Read it with `.get("ticker")`, since older responses omit it.
- `get_earnings_summaries()` now returns `EarningsSummariesResult`, a `PreviewResult` subclass
  that keeps the envelope `ticker` as `result.ticker` (the same meaning; `None` when the
  response omits it). Iteration, `len`, indexing, `.data`, `.is_preview` and `.total_count`
  behave as before.

## 0.66.0

- `SentiSenseClient` reads the `SENTISENSE_API_KEY` environment variable when `api_key` is omitted or empty. An explicit key still wins. With neither, construction raises `AuthenticationError` naming the variable.

## 0.65.0

- Fixed: `Quarter` dropped the `pending` flag, so the documented way to pick the newest
  fully filed quarter, `[q for q in quarters if not q.get("pending")]`, kept the quarter that
  is still filing. `Quarter` now keeps `pending`, `ownershipEligible` and
  `ownershipEligibleAt` (the New York calendar day after the effective SEC filing deadline).
  `pending` is `True` through that deadline day; rows without the flags read as `False`,
  `False` and `None`.
- `OptionsOiWalls` now keeps `totalCallOi` and `totalPutOi` (each side's open interest
  summed across every strike of the expiry) and, when present, `maxPainCallOi` and
  `maxPainPutOi` (the open interest at the `maxPain` strike, even when that strike is not a
  wall, `0` when a side has none there). All four are `None` on snapshots built before they
  existed.
- `get_stock_holders()` takes `report_date` as optional. Omit it and the request carries no
  `reportDate`, so the server serves the ticker's latest settled quarter (echoed in
  `reportDate`, with `selection.mode == "DEFAULT"`) and reports any newer still-filing quarter
  in `earlyFilers`. Existing positional and keyword calls behave as before.
- Docs: `get_stock_holders()` describes the holders fields it already returns: `selection`,
  `earlyFilersStatus` and `earlyFilers`, `notableHolders` and `notableHoldersScope`,
  `comparisonReportDate`, the summary `comparisonStatus`, and the per-row
  `comparisonStatus`.
- Server-side behavior change, no SDK code change: `get_stock_holders()` now returns the roster of
  the share class you ask for. `get_stock_holders("GOOG")` returns Alphabet's Class C holders (it
  used to return the Class A roster), and `BRK.A` and `Z` return their own classes. A renamed
  company's former ticker resolves to its current one, including quarters filed under the old
  symbol. The raw holders response now also carries `requestedTicker`, `resolvedTicker`,
  `resolution` (`exact`, `spelling`, `share_class`, `rename`) and `storedTicker`.

## 0.64.0

- `ScreenerRow` and `EtfScreenerRow` now keep the seven end-of-day options readings the
  screener returns on every row: `ivRank1y`, `pcVol`, `pcVolPctl1y`, `skew25dPctl1y`,
  `optionsInterestScore`, `maxUnusualPremium` and `expectedMove20d`, plus `optionsAsOf`,
  the ISO date of the session they come from. `expectedMove20d` is a fraction of price
  (`0.2` is 20%), the same number as on the options endpoints. Each is `None` when the
  ticker has no reading. The matching field names (`IV_RANK_1Y`, `PC_VOL`, `PC_VOL_PCTL_1Y`,
  `SKEW_25D_PCTL_1Y`, `OPTIONS_INTEREST_SCORE`, `MAX_UNUSUAL_PREMIUM`, `EXPECTED_MOVE_20D`)
  come from `get_screener_fields()` like every other field.

## 0.63.0

- New `get_stock_options_intraday_history(ticker, session=None)`, returning
  `PreviewResult[OptionsIntradayHistory]`: one ticker's numbers at every 15-minute cycle of
  one session's intraday options board, oldest first. `OptionsIntradayHistory` carries
  `ticker`, `session`, `live`, `delayMinutes`, `cycles`, optional `missingCycles` and
  `series`; each `OptionsIntradayPoint` carries `cycle`, `asOf` (epoch seconds), `asOfEt`,
  `callVol`, `putVol`, `pcVol`, `unusualCount`, `maxPremiumPctl1y` and `atmIv`. PRO keys
  only: a free key receives a `PRO_REQUIRED` preview with `data` set to `None`. No data is
  an empty `series`; a malformed or future `session` raises `APIError` with
  `code == "invalid_session"`.
- `OptionsOverview` now keeps `intradayAsOf` (epoch seconds) and `intradayAsOfEt`
  (`"HH:mm ET"`), the time of the intraday board behind `intradayActiveCount` and
  `intradayRanking`.
- Fixed: the options summary's free headline preview lost six of its eight readings.
  `OptionsSummary` now declares the flat preview fields `ivRank1y`, `atmIv`,
  `expectedMove1d`, `pcVol`, `pcVolPctl1y` and `maxPain`; on a full dossier they stay `None`
  and the readings live in `latest`, `context` and `oiWalls` as before.
- `ScreenerRow` now keeps `priceAsOf` (epoch milliseconds, `None` when unknown) and the
  SentiSense Rating fields `ratingLetter`, `ratingScore` and `ratingPercentile`.
- `OptionsHighlight`, `OptionsIntradayHistory` and `OptionsIntradayPoint` are exported from
  the package root.

## 0.62.1

- A `429` with error code `quota_exceeded` (the monthly allowance) is no longer retried.
  It has no `Retry-After` and does not clear until the allowance resets, so the default
  three retries used to block the calling thread for about three minutes before raising.
  It now raises `RateLimitError` on the first response, with the server's message (which
  says when the allowance resets). The per-minute `rate_limit_exceeded` 429 is still
  retried after `Retry-After`. A `429` whose body cannot be read keeps the old behavior.
- Exceptions now carry `.code`, the API's error code from the response body (`None` when
  absent), so a caller can tell `quota_exceeded` from `rate_limit_exceeded`.

## 0.62.0

- Docs: graph `cap` limits non-root nodes; the root is always included in addition.
- Options summaries now retain optional `listingStatus` and `delistedDate`. A
  `DELISTED` marker identifies a frozen last dossier; the date is an ISO calendar
  day and can be absent when unknown. Listed and pending symbols omit both fields.
- Stock graph nodes now retain optional product `category`.
- Exported optional-key dictionary types `AnalystEarningsSurprise` (including nullable
  `surprisePct`) and `InstitutionDetail` (including `positionsHeld`). Existing client
  signatures and dictionary payloads are unchanged. `surprisePct` is a signed true
  percent rounded half-up to two decimals; `surprisePercent` remains the legacy fraction.
- Earnings summaries already expose envelope `totalCount` as `result.total_count`;
  it now counts indexed quarters on PRO as well as FREE. Returned rows can be fewer
  when a body is unavailable or the request is limited. Older responses remain supported.

## 0.61.0

- New `get_etf_quote(ticker)`, returning a typed `EtfQuote`: the ETF counterpart of
  `get_stock_quote`, with day OHLC, 52-week range, volume and trailing dividend yield plus
  fund fundamentals `aum` (USD), `expenseRatio` (a fraction), `nav` and `inceptionDate`.
  Fields the API cannot fill are omitted from the response and read as `None`.
  `timestamp` and `priceAsOf` are epoch milliseconds. `extendedHours` is parsed into a typed
  `ExtendedHoursInfo`. `get_stock_quote` answers an ETF ticker with an HTTP 400
  `ticker_is_etf` error, so route those tickers here.
- New `get_stock_graph(ticker, depth=1, cap=75)`, returning a typed `StockGraph`: the
  company's people, products, product families and peers as `GraphNode` and `GraphEdge`
  lists plus `GraphGroups` and `GraphCounts`. Every identifier is a slug, the same handle
  the metrics endpoints take. Edge `properties` are string-valued and vary by edge type
  (`role` and `since` on a `LEADS` edge, `year` on a `FOUNDED` edge).
- Docs: `get_analyst_coverage` now says that `latestNote["analyst"]`, when present, is an
  object `{"slug", "name"}` rather than a string. `get_analyst_estimates` lists the
  estimate and surprise fields; `surprisePercent` is a fraction rounded to 2 decimals
  (`0.07` = 7%), despite its name. `get_short_interest`, `get_float` and `get_short_volume`
  list their fields and units, and what an uncovered ticker returns. The `get_etf_holdings`
  docstring now names the fields as they appear on `EtfHoldings` (`asOfDate`, `fetchedAt`,
  `nextRefreshDue`, `totalKnownHoldings`). Float: a `freeFloat` of 0 means the symbol has
  no free float (funds such as SPY and QQQ), and `effectiveDate` is `YYYY-MM-DD` or
  `YYYY-MM-DD HH:mm:ss` depending on the data source.
- Deprecated (docs only): the entity `id` on `get_stock_entities` and
  `get_popular_kb_entities` rows is not a stable public identifier. Use `urlSlug` to refer
  to an entity. Both fields are still returned.
- No runtime behavior changed for existing methods.

## 0.60.0

- Options dossiers and the options radar now keep the intraday session fields. On
  `OptionsSummary`: `intradayFlow` (typed `OptionsIntradayFlow`: `unusualCount`,
  `firstSeenEt`, `firstSeenAt`, `flowPctl1y`, `asOfEt`, `asOf`, `live`, `delayMinutes`),
  `largePrintCount`, `largestPrintPctl` and `capabilities`. On `OptionsOverview`:
  `intradayActiveCount`, `intradayRanking` and `capabilities`, plus `builtAt`,
  `highlightPolicy` and `etfHighlightPolicy`. `capabilities.intradayBoard` is typed
  `OptionsIntradayBoardCapability`. These were sent by the server but dropped by the
  parser. All are `None` when the server omits them.
- Daily aggregates (the dossier's `latest` and each history row) now keep
  `maxUnusualPremiumEx0dte` and `unusualOi`, a list of typed `OptionsOiFollowUp` entries.

## 0.59.0

- `PreviewResult` truthiness follows its payload and no longer raises. A `None` payload
  (for example `get_stock_options_summary` on an uncovered or unknown ticker) is falsy,
  has `len()` 0 and iterates as empty, so `if not result:` is safe. An object payload is
  truthy; `if result:` used to raise `TypeError` on one because truthiness fell through to
  `len()`. List and dict payloads behave as before.

## 0.58.0

- Options dossiers now retain open-interest follow-up fields on unusual contracts,
  `maxUnusualPremium` on daily aggregates, and `unusualPremiumPctl1y` in context.
- Options overviews now parse stock and ETF session highlights as typed
  `OptionsHighlight` entries. Omitted highlight arrays default to empty lists.

## 0.57.0

- Fundamentals rows can now carry an `epsBasisRepair` object. For a small list of named
  issuers whose provider restated share counts for a split but left older rows' EPS on the
  pre-split basis, the EPS on those rows is divided by the split ratio so it agrees with the
  share count beside it, and the row says so: `fields` names what changed, `multiplier` is
  the factor applied (divide by it to recover the provider's figure), and
  `splitExecutionDates` lists the splits involved. Share counts and net income are never
  changed. `None` means no repair was applied to that row, not that the row is known to be
  on one basis. The marker describes per-period EPS only; trailing figures such as `epsTTM`
  are untouched. See the `get_fundamentals` and `get_fundamentals_periods` docstrings.
- Chart bars from `get_stock_chart` now carry `adjusted`, always `True`: every bar is
  restated to the stock's current share basis, so volume on old bars of a heavily split
  stock can read many times the raw prints of the day. Prices through `5Y` are
  split-adjusted; `10Y` and `MAX` are split- and dividend-adjusted.

## 0.56.0

- New `get_story_detail(story_id)`, which reads one story in full: its title, summary,
  narrative body and the bullish and bearish views. It returns a dict rather than a typed
  model because the shape is editorial and varies by story. The Node client has had
  `getStoryDetail` since its own story support landed; this closes the gap, and 0.55.0's
  note that a story id "can be passed straight to the story detail endpoint" is now true
  in Python too.
- `Story` gains `id` and `clusterId`. The API returns both, and both carry the same value
  as the existing `cluster.id`, which was previously the only way to reach it.

## 0.55.0 (yanked)

Yanked on PyPI on 2026-09-20: the note below said a story id could be passed straight to the
story detail endpoint, and the Python client had no method for that endpoint until 0.56.0. The
`search_stories` call itself works, so a pinned install is fine; everyone else resolves to
0.56.0.

- New `search_stories(query, days=7, limit=20)`, a free-text search across the AI-curated
  stories. The query is parsed like `search_documents`: explicit entity ids, then entities
  recognised in the text, then the remaining words as keywords that must appear in the
  story's own title or summary. Results are newest first and carry the same `Story` shape
  `get_stories` returns, so a story `id` can be passed straight to the story detail endpoint.
  `days` accepts 1 to 30 (stories older than 30 days are archived), `limit` is capped at 50,
  and a blank query is rejected with a 400.

## 0.54.0

- Earnings and share-count field semantics are now documented on `get_fundamentals`: these
  fields are reported independently by the data provider and are not expected to reconcile
  arithmetically, so dividing an income figure by a share count does not reproduce a reported
  EPS. `epsBasic` and `epsDiluted` name their basis explicitly; `eps` does not.
  `bottomLineNetIncome` is a different line from `netIncome` and can differ from it in sign.
- Both share-count fields are averages across the period, not counts at period end, so neither
  is a correct input to a market capitalisation or a book value per share.
- `sharesOutstanding` is deprecated and stops being populated on 2026-12-15. It is not a
  period-end share count despite its name. Use `weightedAverageSharesDiluted` or
  `weightedAverageSharesBasic` and handle `None`.
- Server-side, `epsDiluted` now carries a value on statement-history rows where it was
  previously `None` on most tickers (a binding defect, not missing provider data). Where the
  latest-period response derives trailing EPS and P/E from it, those can now populate where
  they were `None`, and a valuation that picks its EPS basis from the newest quarter can now
  select the diluted series.


## 0.53.0

- `get_earnings_reactions(ticker)` returns up to twelve measured post-report session moves
  as a direct `EarningsReactions` payload. Each `EarningsReaction` keeps its required,
  nullable `timing` field so inferred sessions remain distinguishable.
- `get_earnings_statistics(window=None)` returns typed market-wide outcome counts, reaction
  rates, coverage, trailing baseline, deviations, and calculation thresholds. It uses the
  preview envelope, while every API key receives the full `EarningsStatistics` body.
- `get_ranked_earnings(...)` returns `RankedEarnings`, with separate recently reported and
  upcoming sections. PRO keys receive the full ranking; FREE keys receive the first three
  rows in each section with `totalInWindow` intact. Optional row fields tolerate omission.

- `get_analyst_consensus_history(ticker, from_date=None, to_date=None, limit=None)` returns
  daily observations of the analyst consensus, ordered by `snapshotDate`. Each row is the
  target band and rating counts as observed on that date; `countsObserved` is `False` when
  the rating panel did not come back that day and the counts are carried. FREE keys receive
  the last 30 days with the distribution fields `None`; PRO keys receive the requested window.
- `get_analyst_called_it(ticker, limit=None)` returns recorded large moves and the covering
  firms that had revised their price targets in that direction beforehand, newest first, with
  `analystName` `None` when the publisher named nobody. FREE keys receive the newest move.

## 0.52.0

- The SentiSense Rating gains a seventh dimension, ``technicals``: where the price sits versus
  its own history, from its distance to its 200-day and 50-day averages, its twelve-month path,
  and how calm or violent its recent sessions have been, with calmer ranking higher. Its ``raw``
  is the distance from the 200-day average in percent. It reads the current trend state and
  forecasts nothing. ``dimensions`` therefore carries seven rows rather than six, in the same
  fixed order with the new one last, and the dimension weights become 20 percent each for crowd
  sentiment and smart money and 12 percent for each of the other five. Both coverage counts move
  up by one so they keep their meaning: a stock is rated at four of seven dimensions, and thin
  coverage is charged below six of seven. ``methodologyVersion`` on rows computed under the new
  method reads ``2026.09-v2``; earlier rows keep the version they were computed under.

## 0.51.0

- `OptionsAggregate` and `OptionsOverviewRow` gain six expected-move fields, all optional and
  all fractions of price over 1, 5 and 20 trading sessions (252 per year). `expectedMove1s1d`,
  `expectedMove1s5d` and `expectedMove1s20d` are the one-sigma industry convention,
  `atmIv * sqrt(h / 252)`, with no calibration applied. `expectedMove1d`, `expectedMove5d` and
  `expectedMove20d` apply the same formula with an empirical scale (1.48 at one session, 1.56 at
  five and twenty), fit on SentiSense's own stored option history, giving a 90% range whose
  measured out-of-sample coverage runs 90.4% to 91.4%. That coverage is a measured historical
  rate, not a guarantee: these fields describe what the option chain implies today against the
  ticker's own past, and carry no direction and no price target.
- They ride on the daily aggregate, so they read the same from `get_stock_options_summary()`'s
  `latest`, from every row of `get_stock_options_history()`, and from both boards of
  `get_options_overview()`. Like every other field in this family they are omitted when the
  server cannot compute them, so they read `None` rather than zero.
- `InsiderTrade` gains `securityBasis`, set when a Form 4 was filed in a security other than
  the listed US share (for example a foreign issuer's ordinary shares). On those rows
  `pricePerShare` is `None` rather than a converted number.
- `EtfHolding` gains `exchange`, `localTicker` and `linkedTicker`. For holdings listed outside
  the US, `ticker` is the local symbol on `exchange`; resolve to a SentiSense stock only through
  `linkedTicker`, which is `None` when there is no US listing.
- `PreviewResult` gains `.upgrade`, set only on a preview, describing how to lift the gate.

## 0.50.0

- `StoryCluster` gains `storySource` and `isLive`, both optional. `storySource` is
  `"ORIGINAL"` for an editorially authored SentiSense Original and `"AI"` for a
  pipeline-generated story; `isLive` is true while the story is still being revised as
  the event develops. Both read `None` against an API build that predates them, so treat
  `None` as "not known" rather than as `"AI"` or `False`.

## 0.49.0

- `StockRating` gains `score`, `bucketLetter`, `riskConditions`, `riskAdjustments` and
  `penaltyPoints` on a rated stock, all optional. `score = percentile - sum(a.points for
  a in riskAdjustments)` and is what `letter` bands; `percentile` is unchanged. New
  `RiskAdjustment` model; `penaltyPoints` is a float.
- The `sentisense_rating` metric series carries the score rather than the percentile.
  Use 0.49.0 instead of 0.48.0.

## 0.47.0

### Added

- **The SentiSense Rating, new to this SDK.** `get_rating(ticker)` returns where a stock
  ranks against the other stocks rated that day: a letter, a percentile, the composite
  behind it, and the six dimensions the composite is blended from. It is a relative
  research signal for informational and educational purposes, not financial, investment or
  trading advice and not a recommendation about any security. Every response carries the
  wording to display alongside a grade in `disclaimer`.
  [Methodology](https://sentisense.ai/methodology/#sentisense-rating).
- Typed models exported from the package root: `StockRating`, `RatingDimension`,
  `RatingSubLeg` and `RatingFlag`.
- `sentisense_rating` is documented as a metric type on `get_metrics()`, which serves the
  daily history of a stock's percentile. It is a time series only: there is no source
  breakdown, so `get_metrics_distribution()` answers with an empty distribution for it.
- `get_analyst_coverage()` now returns `ratingBuckets` next to `firmCount`: how many
  covering firms sit in each rating tier, as `buy`, `hold`, `sell`, `unrated` and `total`.
  Counted over the whole book before the free truncation, so `buy + hold + sell +
  unrated == total` and a free key reads the same numbers as a PRO one. `unrated` is a
  desk with no current rating on record, such as a price-target-only firm. It counts the
  firms in the coverage book, which is a different population from the `strongBuy`
  through `strongSell` survey figures on `get_analyst_consensus()`.

Two shapes to read rather than assume, both gated by tests. **Branch on `rated`.** A rated
stock carries `letter`, `percentile`, `composite`, `ratedCount` and `methodologyVersion`;
an unrated one leaves all five `None` and carries `reason`, `dimensionsPresent` and
`presentDimensions` instead. Not being rated is a normal `200`, not a `404`: ETFs and
tickers outside the swept universe answer that way, and `reason` says which case it is.
And `dimensions` always holds all six rows in a fixed order, including the ones with no
data, which arrive with `present` false and a `None` percentile. Read `present` first and
never substitute zero for a missing percentile: zero is the bottom of the cross-section,
absence is not a position on it.

## 0.46.0

### Added

- **Analyst coverage by name, new to this SDK.** `get_analyst_coverage(ticker)` answers
  "who covers this stock and what did they most recently say", grouped by firm and ordered
  by most recent activity. `get_analyst_profile(slug)` returns one analyst: the firms they
  have published under, the window of notes we hold at each, and their coverage book.
  `get_analyst_calls(slug, limit=None, offset=None)` returns that analyst's price target
  notes, newest first and paged.
- The three surfaces link up: every named analyst on a coverage row carries the `slug` that
  addresses their profile and their calls, so a ticker is one call away from a person's
  full call history. An unknown slug raises `NotFoundError`, which keeps "we hold nothing
  from this analyst" distinguishable from "this analyst does not exist".

Two coverage shapes to read rather than assume. A firm can cover a stock on rating actions
alone, with no price target: that row carries `noteCount` 0, a `None` `latestNote` and a
populated `firmRating`. And a large, publisher-dependent share of notes name no individual
analyst, so a firm can appear with an empty `analysts` list and a non-zero `noteCount`. Read
`attributedNoteCount` and `unattributedNoteCount` off the response rather than hardcoding a
rate. On a FREE key the rows truncate to 5 firms but every response-level count still
describes the whole window.

## 0.45.0

### Added

- `EtfInfo.imageUrl`: the curated landscape card image for a fund, returned by
  `list_etfs()`. It is a wide presentation image rather than a square logo mark, so it
  suits a list row or a profile header. `None` when a fund has no curated image.
- `get_stock_profile()` carries the same `imageUrl` for a tracked ETF ticker. The
  method already returns the raw payload, so this is a documentation change only.

## 0.44.0

### Added

- **Options Intelligence, new to this SDK.** `get_options_overview()` returns the market-wide
  radar, `get_stock_options_summary(ticker)` returns one name's end-of-day dossier, and
  `get_stock_options_history(ticker, window)` returns its daily aggregates as a series over
  `1y`, `2y` or `5y`.
- Typed models for all of it, exported from the package root: `OptionsOverview`,
  `OptionsOverviewRow`, `OptionsSummary`, `OptionsHistory`, `OptionsAggregate`,
  `OptionsContext`, `OptionsOiWalls`, `OptionsWall`, `OptionsUnusualContract`.

Two shapes to know before charting any of it. The radar's `rows` and `etfRows` are
separately-ranked boards with their own aggregates and must not be merged, because every
reading behind a row's score is a percentile of that ticker's own history rather than of the
board. And the two per-ticker methods report no coverage differently: the dossier returns a
`None` payload, the history returns an empty `series`.

## 0.43.0

### Fixed

- **`get_all_stocks_detailed()` now carries the company names it promised.** The API returns
  `simpleName` ("Agilent") and `companyName` ("Agilent Technologies, Inc."), but `StockDetail`
  only declared a `name` field that the API never sends, so every row came back with an empty
  name. `simpleName` and `companyName` are now real fields, and `name` falls back to
  `simpleName` so existing code reads a name instead of `""`.
- **The price methods no longer describe themselves as real-time.** `get_stock_price` and
  `get_stock_prices` said "real-time" while the `StockPrice` model they return said
  "delayed 15 minutes". The delay is the true one, and it is now stated in both places.
  Read `priceAsOf` for the actual age of a reading.
- **The insider transaction fields no longer imply that `transactionType` is enough.**
  Filtering to `BUY`/`SELL` was documented as the way to tally open-market activity, but
  Form 4 code `F`, shares withheld by the issuer to cover taxes at vest, arrives typed as
  `SELL`, so that filter overstates selling. Both fields now say to read the raw
  `transactionCode` and keep only `P` and `S`.
- **The README documented `get_stories(expanded=...)`, which is not an argument.** The
  method takes `limit`, `days`, `offset` and `filter_hours`.
- **The API key link pointed at a retired path.** Keys are issued at
  `app.sentisense.ai/get-api-key`.

### Changed

- **The README was reorganized.** It opens with what the SDK covers, the feature list and
  the key and docs links, then a contents list, then Install, Quick Start, Authentication
  and Configuration, Response Shapes, the API reference grouped by subject, and Error
  Handling. The client's constructor options and the two response wrappers were previously
  undocumented, and roughly half the client's methods were missing from the reference:
  insider trading, congressional trading, insights, earnings calendar, market mood,
  indexes, trackers, quotes, peers, headline sentiment and the market summary are all
  documented now.

### Added

- `StockDetail.brandColor` and `StockDetail.socialDominance` (value, rank, percentile), both
  already present in the response and previously discarded.
- Mechanical gates on the new docs: every `client.x(...)` call inside a README code fence
  must resolve, the Score keeps one spelling across the README and both metrics docstrings,
  and `StockDetail` must keep carrying the company names the README promises. The method
  tables were already gated; the runnable snippets were not.
- Quick Start now opens with the tracked universe (`get_all_stocks()` /
  `get_all_stocks_detailed()`) and shows the SentiSense Score series
  (`get_metrics(ticker, metric_type="sentisense_score")`) alongside sentiment polarity.

## 0.42.0

### Added

- **`limit` and `offset` on `get_politician_member(slug)`**: `recentTrades` is one page of a
  member's history, and the server now returns 200 by default rather than everything. Most
  members have a few dozen disclosures and still arrive complete in one call; a handful have
  thousands, and the longest is over 12,000. Read `result.total_count` for the size of the
  whole history and page through it. Both arguments are keyword-only and optional, so calls
  that omit them send exactly the request they sent before.

  `result.profile` and `result.topTickers` describe the whole history whatever page you ask
  for, so `profile.totalTrades` does not shrink with a small `limit`.

### Fixed

- `PreviewResult.total_count` is no longer documented as `None` on full responses. Paged
  endpoints carry it on every tier: it is what tells you a page is not the whole set.

## 0.41.0

### Added

- **`get_politician_directory(q=None, limit=50, offset=0)`**: discover tracked members of
  Congress and the page slug identifying each, so you can find who to query without knowing
  slugs upfront. Summary only, no trade data; use `get_politician_member(slug)` for filings.
  Not tier-gated, so free and PRO callers get the same full response.

  Unlike `get_politician_members()`, the directory includes members who have **left
  Congress**, carrying `former` and `servedUntil`. That roster lists who currently holds
  office, so a former member was previously reachable only if you already knew their slug.

## 0.40.0

### Added

- **`priceAsOf` on `StockPrice` and `StockQuote`**: when the market data behind
  `currentPrice` is from, in Unix milliseconds. Read it for freshness rather than
  `timestamp`, which is when the response was served and therefore always reads as now.
  `None` means unknown age, not fresh. Appended to both dataclasses so positional
  construction keeps binding the same arguments.

### Fixed

- `timestamp` is no longer documented as the price's age; it is the serve time of the
  response.

## 0.39.0

### Added

- **Screener: `get_screener_fields()`, `list_screens()`, `run_screen()` and `run_etf_screen()`.**
  Filter the tracked universe on the SentiSense Score, attention, analyst consensus,
  technicals and price in a single query. A plan is `{"filters": [...], "sort": {...}}` with
  each filter `{"fieldName": ..., "op": ..., "value": ...}`, ANDed together; `limit` is passed
  as a keyword argument and rides next to the plan on the request body, defaulting to 100 and
  capping at 500. `tickers` is optional and omitting it screens the whole tracked universe.
  Results carry `matched`, the pre-limit count, so truncation is visible, and every row carries
  the full field set rather than only the fields you filtered on.
- **`list_screens()` returns the curated screens with a runnable plan each**, so
  `client.run_screen(screen.plan)` works with nothing to rebuild. Their filters identify the
  field with `field` rather than `fieldName`; both keys are accepted on the way in.
- **New types**: `ScreenerFieldCatalog`, `ScreenerField`, `ScreenerFieldOption`, `FeaturedScreen`,
  `ScreenerResults`, `ScreenerRow`, `EtfScreenerResults`, `EtfScreenerRow`.

### Notes

- Three field semantics are documented on the methods because guessing them wrong produces a
  screen that looks fine and means nothing: `ANALYST_RATING_MEAN` is inverted (1.0 is strong
  buy, so bullish is `LTE`), `MA_CROSS_STATE` is ordinal (`1` golden cross, `-1` death cross,
  `0` neither), and `SENTIMENT_DIRECTION` is the sign of the 7-day SentiSense Score with a
  neutral band of plus-or-minus 5, not a polarity reading.
- Filter the Score fields on the band edges 5 / 13 / 23. Polarity-scale values like `0.5`
  behave as "any positive score". Nulls never match in either direction.

## 0.38.0

### Added

- **Listing lifecycle on `StockPrice`: `listingStatus`, `delistedDate` and `delistingReason`.**
  `get_stock_price` and `get_stock_prices` now parse the same three fields `StockQuote`
  already carried, so a stock that has stopped trading no longer reads as an ordinary live
  price. They are `None` for an ordinarily listed stock, which is almost every ticker.
  `"DELISTED"` means every price field is frozen at the last trade before `delistedDate`,
  so do not render `changePercent` as a market move; `"PENDING_DELISTING"` means a merger
  or take-private is scheduled while the stock still trades, so the figures are current.
  The profile payload carries the same three keys.

## 0.37.0

### Added

- **`get_earnings_summaries(ticker, limit=None)`.** The per-quarter earnings analysis report:
  one `EarningsQuarter` per fiscal period carrying the editorial headline, the KPI cards
  with year-over-year deltas, the guidance language as management phrased it, and a
  summary of the earnings call. Auto-unwrapped, so iterate the result or read
  `result.data`, and branch on `result.is_preview`: a PRO key receives every hydrated
  quarter in full, a FREE key receives the latest quarter shaped rather than truncated
  (section titles in `summaryTopics` and `transcriptTopics`, `guidanceDirection` in place
  of the guidance language, two KPI cards plus `kpiHighlightCount`). A ticker with no
  stored quarter answers with an empty list rather than a 404, and a quarter can gain its
  call summary on a later read, so branch on `hasTranscript` and compare
  `transcriptGeneratedAt` against `generatedAt` rather than assuming a fixed lag.

- **`get_recent_earnings(days=None, limit=None)`.** The cross-ticker view of who reported
  recently, newest first, as `RecentEarningsEntry` rows. Every key receives the full
  window it asks for. The window is bounded by `reportDate`, so a quarter reported inside
  it appears even when its call summary lands later. This is the backward-looking feed;
  `get_earnings_calendar` remains the forward-looking one.

- New types: `EarningsQuarter`, `EarningsKpiHighlight`, `EarningsSource` and
  `RecentEarningsEntry`, all exported from the package root.

## 0.36.0

### Added

- **`list_indexes()`, `get_index(index_id)` and `get_index_history(index_id, days=180)`.**
  Typed access to the published indexes, with models for the listing, the snapshot, its
  constituents and the history series. A basket index fills `constituents`, `basketSize`,
  `coverage` and `totalMentions`; a composite index returns `None` for all four by
  construction, so check for `None` before iterating.

## 0.35.0

### Added

- **`get_stock_ai_summary(ticker, depth="basic")`.** The curated AI research report was
  reachable from the Node SDK but not from here, so Python callers had to hand-roll the
  request. `depth="basic"` returns the one-paragraph summary; `depth="deep"` returns the
  full report plus `moatRating` and `aiDisruptionRisk`, and consumes one report view per
  call on metered tiers. The response is flat, not a preview envelope, and a ticker with
  no published report answers with `status` of `"NOT_AVAILABLE"` rather than raising, so
  branch on `status` before reading `sections`. Note that `lastUpdated` here is epoch
  milliseconds, unlike the epoch-second timestamps elsewhere in this SDK.

## 0.34.0

### Added

- **`get_politician_activity` can page.** The endpoint reports thousands of trades for a
  wide lookback but answers with the first page only, so the previous signature could
  reach a small fraction of the window with no way to advance. Added keyword-only
  `limit` and `offset`, sent only when supplied; read `result.total_count` to size the
  window first. Omitting both produces exactly the request the previous release sent.

- **`get_stock_holders` gained keyword-only `limit`, `offset`, `sort_by` and
  `sort_dir`.** A megacap quarter is roughly 6,000 holder rows and 1.5 MB, which used to
  arrive in one unbounded response. Paged responses carry `returnedCount` and `offset`
  next to the rows. Omitting every paging argument keeps the original request.

- **`StockQuote.reportedCurrency`.** Names the currency the filer reports in and travels
  with the quote's filing-derived fields (`epsTTM`, `peRatio`). `None` means unknown,
  not USD. Price fields remain in the exchange's listing currency, which for an ADR is
  USD even when the filer reports in something else.

### Fixed

- **`get_stock_chart` declared the wrong return type.** It was annotated
  `Dict[str, Any]` while the endpoint has always answered with a bare list of bars
  (verified across 1D, 1M, 1Y, 5Y, 10Y and MAX). The package ships `py.typed`, so type
  checkers were steering callers into `chart["close"]`, which raises at runtime. Now
  annotated `List[Dict[str, Any]]`. Runtime behaviour is unchanged.

- **The chart adjustment boundary is 10Y, not 5Y.** The docstring said ranges of 5Y and
  longer were split- and dividend-adjusted. Sampled live on two tickers with very
  different payout rates: 5Y weekly closes match the unadjusted daily series exactly,
  while 10Y and MAX carry a dividend discount. Only 10Y and MAX are dividend-adjusted.

- **`mentionShare` does not sum to exactly 100.** The `get_stock_sentiment` docstring
  promised it did. Each source's share is rounded independently, so the list sums to
  about 100; sampled across 7 tickers, 3 summed to 101. Reworded, and callers are told
  not to reconstruct per-source counts from the shares.

- **`get_stock_entities` documented fields the endpoint never sends.** The docstring
  listed `entityId`, `name`, `type`; the wire sends `id`, `displayName`, `type`,
  `relatedStock`, `urlSlug`, plus nullable `title`, `category` and `iconUrl`.

- **README corrections.** Removed `get_story(cluster_id)`, which was listed in the
  method table but has never existed and raised `AttributeError`; its endpoint is now
  named in the "Not yet in the Python SDK" section instead. Corrected the documented
  `get_metrics` default, which is `"sentiment"` and was shown as `"mentions"`. Added
  `DeepHistoryUnavailable` to the exception table, which reads as exhaustive. Dropped
  the stale claim that `/api/v1/stocks/{ticker}/entities` is unavailable, since
  `get_stock_entities` has shipped since 0.30.0.

Documentation claims of this kind are now covered by tests rather than review, so a
README default, an advertised method, or a missing exception row fails the build.

## 0.33.0

### Added

- **`get_stock_sentiment(ticker)`.** One call for a stock's headline sentiment picture: the
  SentiSense Score with its 30-day regime (`sentisenseScore`, `sentisenseScoreAvg30d`,
  `scoreLabel`, `direction`, `trend`, `scoreSparkline`), mention volume and social dominance,
  per-source tone in `bySource`, plus related tickers, story drivers, a narrative and an FAQ.
  Available in full on every API-key tier. Use `get_metrics(..., metric_type="sentiment")`
  instead when you need a time series over a specific window.

### Fixed

- **`Retry-After` is now validated and clamped.** A large value previously blocked the calling
  thread for its full duration, and on the rate-limit path a non-numeric value (the header may
  legally carry an HTTP-date) raised `ValueError` out of the client. Waits are now bounded at 30
  seconds for deep-history retries and 120 seconds for rate limiting, and any non-finite or
  unparseable value falls back to the default wait.

## 0.32.0

There is no 0.31.0 on PyPI. The version was bumped locally and the work went out inside
this release; the entries below were reconstructed after the fact and were missing from
the 0.32.0 release notes.

### Added

- **`DeepHistoryUnavailable`, and automatic retries on deep chart ranges.** `10Y` and
  `MAX` answer `202` the first time a rarely-requested stock is asked for, while its
  history is assembled. `get_stock_chart` now retries that automatically, honouring
  `Retry-After`, and raises `DeepHistoryUnavailable` if the series is still not ready.
  It never substitutes a shorter range, so a successful call always carries the
  timeframe you asked for.

- **`5Y`, `10Y` and `MAX` documented on `get_stock_chart`.** `MAX` returns the full
  available history, up to about 26 years. `ALL` is a legacy alias of `5Y` and is still
  accepted.

- **`reportedCurrency` on fundamentals responses.** Names the currency the filer reports in
  ("USD", "KRW", "EUR", ...). Statement figures are as reported in that currency and are never
  converted to US dollars; foreign companies listed as ADRs file in their home currency while
  their listed share price is in USD. When the key is absent the currency is unknown, not
  implicitly USD. For non-USD filers the API serves `peRatio` / `psRatio` / `pbRatio` as `None`
  on purpose: a USD price over a home-currency per-share figure is a unit mismatch, so do not
  recompute them client-side.

### Documented

- **Cash-flow keys on `get_fundamentals`.** `operatingCashFlow`, `investingCashFlow`,
  `financingCashFlow`, `capitalExpenditure` (signed as filed, so normally negative) and
  `freeCashFlow`, which is `None` rather than a guess when capital expenditure is
  unavailable. Do not substitute `operatingCashFlow + investingCashFlow`: investing cash
  flow also carries securities and acquisition activity and can flip the sign.

- **`get_metrics` and `get_metrics_distribution` accept an entity slug**, not just a
  ticker. Slugs are case-insensitive; discover them via `get_stock_entities()`.

## 0.30.0

### Breaking (removed)

- `get_all_kb_entities`. The unpaginated full-entity dump endpoint has been retired
  server-side (HTTP 410). Use `get_popular_kb_entities()` for suggestions, or
  `get_stock_entities(ticker)` for the entities related to a ticker.

### Added

- `get_stock_entities(ticker)`: the tracked entities related to a stock (executives,
  products, organizations). Already available in the Node SDK as `stocks.getEntities`.

## 0.29.0

Removed methods whose endpoints no longer work. All were unusable at runtime, so this
breaks only code that was already failing.

### Breaking (removed)

- `get_mentions`, `get_mention_count`, `get_mention_count_by_source`, `get_sentiment`,
  `get_sentiment_by_source`, `get_average_sentiment`. These called the v1
  `/entity-metrics/` endpoints, which the API retired in March 2026 (HTTP 410). Use
  `get_metrics(symbol, metric_type=...)` and `get_metrics_distribution(symbol, metric_type=...)`
  instead.
- `get_kb_entity`. Its endpoint returned 400/404 for every id form, so it never worked.
  Use `get_popular_kb_entities()`. (This entry originally also pointed at
  `get_all_kb_entities`, which was itself removed in 0.30.0.)

## 0.28.0

- `get_institutional_flows`: `report_date` is now optional (omit it for the latest quarter);
  added quarter coverage fields.
- `get_market_summary`: `total_mentions` / `top_active_stocks` documented as no longer populated.

---

The entries below cover releases that shipped before this file existed. They were
reconstructed from the commit history, so they are terser than the ones above and record
what changed rather than why. Only versions that reached PyPI are listed: several numbers
were bumped locally and their work went out inside the next published release, which is
noted where it happened.

## 0.27.0

- `youtube` added to the document source vocabulary.
- Documented the metric value scalar and the transaction-type vocabulary.

## 0.26.0

- `sort` parameter on `get_documents_by_source`.

## 0.25.0

- The search, source and entity document methods return a typed `DocumentSearchResponse`
  instead of a bare dict.
- Structured `assetMetadata` on congressional trades (asset kind, and option type, strike
  and expiry where the disclosure is an option).
- `movingAverage200Day` on `StockQuote`.
- 0.23.0 and 0.24.0 were bumped locally; their work went out in this release.

## 0.22.1

- Documented bare `tickers` against formatted `displayTickers` on `Story`.
- `get_sentiment_by_source` repointed to the v2 metrics endpoint. The method was later
  removed in 0.29.0 along with the rest of the v1 metrics family.
- Unit tests updated to match the typed response models.

## 0.22.0

- Earnings calendar endpoint and its types.
- `accessTier` on tracker listings.

## 0.21.1

- `list_trackers()` and `get_tracker()` for the unified trackers API.
- Fixed the preview unwrap on `get_tracker`, and added citation fields to tracker metrics.

## 0.21.0

- `list_institutions()` for institution discovery.
- `total_count` surfaced on `PreviewResult`.
- Fundamentals, short interest, float, short volume and knowledge base entity methods.
- `kbEntityId` on `SimilarStock` deprecated.
- 0.20.0 was bumped locally; its work went out in this release.

## 0.19.0

- `get_fundamentals_periods()`.
- `PreviewResult.data`, so list-wrapped endpoints have a payload accessor that does not
  depend on attribute delegation.
- Clarified the units of `weightCovered` on the ETF aggregates.

## 0.18.0

- ETF response cleanup: camelCase holdings keys, epoch-second timestamps, and
  `topContributors` always populated rather than tier-dependent.
- `StoryCluster.createdAt` renamed to `clusteredAt`, in epoch seconds.
- `Story.brokeAt` widened to `Optional[int]`.
- 0.16.1 and 0.17.0 were bumped locally; their work went out in this release.

## 0.16.0

- Typed the ETF aggregate responses.
- `PreviewResult` falls back to dict-style access when the wrapped payload is a plain dict,
  so the proxy stays transparent for endpoints without a typed model.

## 0.15.0

- ETF endpoints.
- `ExtendedHoursInfo`, and the current `currentPrice` semantics: it is always the
  regular-session price, with extended-hours activity in a nested object.
- Documented the `session` field on chart bars and the full timeframe set.
- 0.13.0 and 0.14.0 were bumped locally; their work went out in this release.

## 0.12.0

- Analyst ratings, company KPIs, institution detail, market mood, and the range, latest
  and user insight methods.
- Typed KPI models, with `list_kpi_coverage()` and `get_kpi_types()`.
- 0.11.0 was bumped locally; its work went out in this release.

## 0.10.1

- `get_stock_quote()` and `get_similar_stocks()`.
- Typed dataclasses with dict-style access preserved, and the preview envelope unwrapped
  automatically into `PreviewResult`.
- `avgClosePrice` and `dollarFlowUsd` on `InstitutionalFlow`.
- 0.10.0 was bumped locally; its work went out in this release.

## 0.9.0

- The same code as 0.8.1, published the same day. The bump promoted the congressional
  trading endpoints and the unified response wrapper from a patch to a minor release.

## 0.8.1

- Congressional trading endpoints.
- Automatic retry with backoff on failed requests.
- Corrected the return types and docstrings on the institutional and metrics methods.

## 0.8.0

- Insights endpoints.

## 0.7.0

- Insider trading endpoints.

## 0.6.0

- `get_market_summary()`.

## 0.5.0

- The v2 metrics methods `get_metrics()` and `get_metrics_distribution()`.

## 0.4.0

- Further document and story response type updates.

## 0.3.0

- Document and story endpoint response types updated.

## 0.2.1

- `get_institutional_flows()` corrected for the split inflows and outflows response shape.

## 0.2.0

- News, social media and sentiment endpoints.

## 0.1.0

- First release.
