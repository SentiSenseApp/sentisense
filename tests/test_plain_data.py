"""Plain-data output, the errors for a misspelled name, and prices a response leaves out."""

import dataclasses
import inspect
import json
import pickle
import typing
from unittest.mock import MagicMock, patch

import pytest

import sentisense.types as T
from sentisense import SentiSenseClient
from sentisense.types import (
    EarningsReaction,
    EarningsStatistics,
    ExtendedHoursInfo,
    PreviewResult,
    RankedEarnings,
    StockGraph,
    StockPrice,
    StockQuote,
)


def _call(method, payload, *args):
    response = MagicMock()
    response.json.return_value = payload
    client = SentiSenseClient(api_key="ssk_test")
    with patch.object(client, "_get", return_value=response):
        return getattr(client, method)(*args)


class TestToDict:
    def test_a_model_keeps_api_names_nested_models_and_undeclared_fields(self):
        payload = {
            "ticker": "AAPL",
            "currentPrice": 342.01,
            "extendedHours": {"session": "pre", "price": 341.5, "newNested": 1},
            "newField": {"a": [1, 2]},
        }
        plain = _call("get_stock_quote", payload, "AAPL").to_dict()
        assert json.loads(json.dumps(plain)) == plain
        assert plain["ticker"] == "AAPL" and plain["currentPrice"] == 342.01
        assert plain["extendedHours"]["price"] == 341.5
        assert plain["extendedHours"]["newNested"] == 1
        assert plain["newField"] == {"a": [1, 2]}
        assert plain["marketCap"] is None

    def test_a_preview_reads_as_the_response_did(self):
        payload = {
            "isPreview": True,
            "previewReason": "PRO_REQUIRED",
            "totalCount": 162,
            "upgrade": {"plan": "PRO"},
            "withheldFields": ["data[5:]"],
            "data": [{"ticker": "NVDA", "transactionCode": "P", "isPlanPurchase": False}],
        }
        plain = _call("get_insider_trades", payload, "NVDA").to_dict()
        assert {k: v for k, v in plain.items() if k != "data"} == {
            k: v for k, v in payload.items() if k != "data"
        }
        assert plain["data"][0]["isPlanPurchase"] is False
        json.dumps(plain)

    def test_a_dictionary_payload_and_an_absent_one(self):
        sentiment = {"isPreview": False, "previewReason": None, "data": {"sentisenseScore": 24.4}}
        assert _call("get_stock_sentiment", sentiment, "AAPL").to_dict() == sentiment
        assert PreviewResult(None, False, None).to_dict()["data"] is None

    def test_the_holders_envelope_keeps_its_own_fields(self):
        payload = {
            "isPreview": False, "previewReason": None, "totalCount": 2, "data": {"holders": []},
            "requestedTicker": "FB", "resolution": "rename", "storedTicker": "FB",
        }
        assert _call("get_stock_holders", payload, "FB").to_dict() == payload

    def test_lists_of_models_inside_models(self):
        graph = StockGraph.from_dict({
            "ticker": "AAPL", "root": "AAPL",
            "nodes": [{"slug": "AAPL", "name": "Apple", "type": "COMPANY"}],
            "edges": [{"source": "AAPL", "target": "Tim-Cook", "type": "CEO"}],
        })
        plain = graph.to_dict()
        assert plain["nodes"][0]["slug"] == "AAPL" and plain["edges"][0]["target"] == "Tim-Cook"
        json.dumps(plain)


class TestAttributeErrors:
    @pytest.fixture
    def sentiment(self):
        return _call(
            "get_stock_sentiment",
            {"isPreview": False, "previewReason": None, "data": {"ticker": "AAPL", "sentisenseScore": 24.4}},
            "AAPL",
        )

    def test_a_wire_name_of_the_envelope_points_at_the_wrapper(self, sentiment):
        with pytest.raises(AttributeError, match="'PreviewResult' object has no attribute 'isPreview'.*'is_preview'"):
            sentiment.isPreview

    def test_another_spelling_of_a_payload_key_points_at_data(self, sentiment):
        with pytest.raises(AttributeError, match=r"result\.data\['sentisenseScore'\]"):
            sentiment.sentisense_score

    def test_an_unknown_name_lists_the_payload_keys(self, sentiment):
        with pytest.raises(AttributeError, match="keys 'ticker', 'sentisenseScore'"):
            sentiment.nothing

    def test_a_long_payload_lists_only_its_first_keys(self):
        result = PreviewResult({f"k{i}": i for i in range(40)}, False, None)
        with pytest.raises(AttributeError) as excinfo:
            result.nothing
        assert "'k11', ..." in str(excinfo.value) and "k12" not in str(excinfo.value)

    def test_a_list_and_an_absent_payload(self):
        with pytest.raises(AttributeError, match="a list of 2 rows"):
            PreviewResult([1, 2], False, None).ticker
        with pytest.raises(AttributeError, match="carries no data"):
            PreviewResult(None, False, None).ticker

    def test_a_model_suggests_the_api_spelling(self):
        with pytest.raises(AttributeError, match="'StockPrice' object has no attribute 'current_price'. Did you mean 'currentPrice'"):
            StockPrice(ticker="AAPL").current_price
        with pytest.raises(AttributeError, match="has no attribute 'nothing'$"):
            StockPrice(ticker="AAPL").nothing

    def test_probes_still_work(self, sentiment):
        assert not hasattr(sentiment, "isPreview")
        assert getattr(sentiment, "nothing", 7) == 7
        assert sentiment.sentisenseScore == 24.4
        assert pickle.loads(pickle.dumps(sentiment)).data == sentiment.data


def _nested_models(tp, kind="one"):
    if inspect.isclass(tp) and issubclass(tp, T.APIModel):
        return [(kind, tp)]
    origin, args = typing.get_origin(tp), typing.get_args(tp)
    if origin is typing.Union:
        return [found for arg in args for found in _nested_models(arg)]
    if origin is list and args:
        return _nested_models(args[0], "list")
    if origin is dict and len(args) == 2:
        return _nested_models(args[1], "dict")
    return []


NESTED = [
    (cls, f.name, kind, model)
    for cls in vars(T).values()
    if inspect.isclass(cls) and issubclass(cls, T.APIModel) and cls is not T.APIModel
    for f in dataclasses.fields(cls)
    for kind, model in _nested_models(typing.get_type_hints(cls)[f.name])
]


@pytest.mark.parametrize("cls, name, kind, model", NESTED, ids=lambda x: getattr(x, "__name__", x))
def test_a_declared_nested_model_is_one_at_run_time(cls, name, kind, model):
    """A field typed as a model must not come back as the raw dictionary."""
    sent = {"one": {"zzUnknown": 1}, "list": [{"zzUnknown": 1}], "dict": {"k": {"zzUnknown": 1}}}[kind]
    if (cls.__name__, name) == ("InstitutionHistory", "positions"):
        sent = {"k": sent}  # a list per ticker
    first = getattr(cls.from_dict({name: sent}), name)
    while isinstance(first, (list, dict)) and first:
        first = first[0] if isinstance(first, list) else next(iter(first.values()))
    assert isinstance(first, model)


class TestMissingPrices:
    """An account without market prices gets null prices. An absent one must not read as zero."""

    PRICES = {"price": None, "change": None, "changePercent": None}

    @pytest.mark.parametrize("sent", [PRICES, {}], ids=["null", "absent"])
    def test_a_quote(self, sent):
        quote = StockQuote.from_dict({"ticker": "AAPL", "marketCap": 5e12, "extendedHours": {"session": "pre", **sent}})
        assert quote.currentPrice is None and quote.volume is None
        assert isinstance(quote.extendedHours, ExtendedHoursInfo)
        assert quote.extendedHours.session == "pre"
        assert quote.extendedHours.price is None and quote.extendedHours.changePercent is None
        assert quote.extendedHours["session"] == "pre" and quote.extendedHours.get("price", 0) is None

    def test_extended_hours_read_as_an_object(self):
        price = StockPrice.from_dict({"ticker": "AAPL", "extendedHours": {"session": "post", "price": 341.5}})
        assert price.extendedHours.price == 341.5 and price.extendedHours["price"] == 341.5
        assert StockPrice.from_dict({"ticker": "AAPL", "extendedHours": None}).extendedHours is None

    @pytest.mark.parametrize("sent", [{"priorClose": None, "nextClose": None, "movePct": None}, {}], ids=["null", "absent"])
    def test_an_earnings_reaction(self, sent):
        row = EarningsReaction.from_dict({"reportDate": "2026-11-02", "timing": "AMC", **sent})
        assert (row.priorClose, row.nextClose, row.movePct) == (None, None, None)

    @pytest.mark.parametrize("sent", [{"fell": None, "rose": None, "flat": None}, {}], ids=["null", "absent"])
    def test_earnings_statistics(self, sent):
        stats = EarningsStatistics.from_dict({"beat": {"count": 1, "withReaction": 1, **sent}})
        assert (stats.beat.fell, stats.beat.rose, stats.beat.flat) == (None, None, None)
        assert stats.beat.count == 1

    @pytest.mark.parametrize("sent", [{"importance": None, "movePct": None}, {}], ids=["null", "absent"])
    def test_ranked_earnings(self, sent):
        ranked = RankedEarnings.from_dict({"reported": {"rows": [{"ticker": "AAPL", **sent}]}, "upcoming": {"rows": [{"ticker": "MU", "importance": 0.4}]}})
        assert ranked.reported.rows[0].importance is None
        assert ranked.upcoming.rows[0].importance == 0.4

    def test_real_zeros_survive(self):
        price = StockPrice.from_dict({"ticker": "AAPL", "currentPrice": 1.0, "change": 0.0, "volume": 0})
        assert price.change == 0.0 and price.volume == 0


def test_price_expiration_and_plan_purchases_reach_the_caller():
    prices = _call("get_stock_prices", [{"ticker": "AAPL", "expiresEpochSecond": 1792512000}, {"ticker": "MSFT"}], ["AAPL", "MSFT"])
    assert [p.expiresEpochSecond for p in prices] == [1792512000, None]
    payload = {"isPreview": True, "previewReason": "PRO_REQUIRED", "data": [{"isPlanPurchase": True}, {"isPlanPurchase": False}, {}]}
    assert [t.isPlanPurchase for t in _call("get_insider_trades", payload, "TSM")] == [True, False, None]


def test_a_search_names_the_entities_it_matched():
    match = {"entityType": "ETF", "name": "Vanguard S&P 500 ETF", "ticker": "VOO", "urlSlug": "Vanguard-SP-500-ETF"}
    found = _call("search_documents", {"documents": [], "matchedEntities": [match]}, "Vanguard S&P 500")
    assert found.matchedEntities[0].urlSlug == "Vanguard-SP-500-ETF" and found.matchedEntities[0].ticker == "VOO"
    assert _call("search_documents", {"documents": [], "matchedEntities": []}, "x").matchedEntities == []
    assert _call("get_documents_by_ticker", {"documents": []}, "AAPL").matchedEntities is None


def test_a_company_entity_carries_its_cik():
    detail = _call("get_entity", {"entity": {"urlSlug": "NVIDIA-Corporation", "cik": "0001045810"}}, "NVDA")
    assert detail.entity.cik == "0001045810" and dict(detail.entity.extra_fields) == {}
