"""Every name 1.0.0 removed says what to use instead, however it is asked for."""

import copy
import json
import pickle
from unittest.mock import MagicMock, patch

import pytest

import sentisense
from sentisense import SentiSenseClient


def _call(method, payload, *args):
    response = MagicMock()
    response.json.return_value = payload
    client = SentiSenseClient(api_key="ssk_test")
    with patch.object(client, "_get", return_value=response):
        return getattr(client, method)(*args)


def _model(name):
    if name == "story":
        return _call("get_stories", [{"id": "s", "clusterId": "s"}])[0]
    if name == "stock":
        return _call("get_all_stocks_detailed", [{"ticker": "A", "simpleName": "Agilent"}])[0]
    if name == "similar":
        return _call("get_similar_stocks", [{"symbol": "MSFT"}], "AAPL")[0]
    if name == "documents":
        return _call("search_documents", {"documents": [], "searchTicker": "kb/etf/1"}, "x")
    if name == "rating":
        return _call("get_rating", {"ticker": "A", "rated": False, "betaNotice": ""}, "A")
    if name == "ranked":
        body = {"rankingVersion": "v1", "reported": {"rows": []}, "upcoming": {"rows": []}}
        return _call("get_ranked_earnings", {"isPreview": False, "previewReason": None, "data": body})
    detail = _call("get_entity", {"entity": {"id": "kb/person/1", "iconUrl": None}, "relatedEntities": [{"id": "kb/person/2"}]}, "x")
    return detail.entity if name == "entity" else detail.relatedEntities[0]


@pytest.mark.parametrize("model, name, instead", [
    ("story", "clusterId", "Use 'id'."),
    ("stock", "name", "Use 'simpleName' or 'companyName'."),
    ("similar", "kbEntityId", "Use 'symbol'."),
    ("documents", "searchTicker", "Use 'matchedEntities'"),
    ("rating", "betaNotice", "Nothing replaces it"),
    ("ranked", "rankingVersion", "Nothing replaces it"),
    ("entity", "iconUrl", "Nothing replaces it"),
    ("entity", "relation", "'relatedEntities'"),
    ("related", "id", "Use 'urlSlug'."),
    ("related", "iconUrl", "Nothing replaces it"),
])
def test_a_removed_field_names_its_replacement(model, name, instead):
    row = _model(model)
    asks = [lambda: getattr(row, name), lambda: (row if model != "ranked" else row.data)[name]]
    asks.append(lambda: (row if model != "ranked" else row.data).get(name))
    for ask in asks:
        with pytest.raises(AttributeError) as raised:
            ask()
        assert f"'{name}' was removed in sentisense 1.0.0. " in str(raised.value)
        assert instead in str(raised.value)
    assert not hasattr(row, name)


STATEMENT = {"ticker": "A", "revenue": 1.0, "sharesOutstanding": None, "source": "", "dataSource": ""}
HISTORY = {"history": [{"snapshotDate": "2026-12-01", "source": ""}]}


@pytest.mark.parametrize("row, name, instead", [
    (lambda: _call("get_stock_entities", [{"id": "kb/person/1", "urlSlug": "x"}], "A")[0], "id", "Use 'urlSlug'."),
    (lambda: _call("get_popular_entities", [{"iconUrl": None}])[0], "iconUrl", "Nothing replaces it"),
    (lambda: _call("get_fundamentals", STATEMENT, "A"), "sharesOutstanding", "weightedAverageSharesDiluted"),
    (lambda: _call("get_fundamentals", STATEMENT, "A"), "source", "Use 'lineSources'."),
    (lambda: _call("get_fundamentals_history", {"dataSource": "", "periods": []}, "A"), "dataSource", "Use 'lineSources'."),
    (lambda: _call("get_fundamentals_history", {"periods": [STATEMENT]}, "A")["periods"][0], "sharesOutstanding", "weightedAverageSharesDiluted"),
    (lambda: _call("get_analyst_consensus_history", {"data": HISTORY}, "A").data["history"][0], "source", "Nothing replaces it"),
    (lambda: _call("get_stock_metrics_breakdown", {"entities": [{"hierarchicalKey": "x"}]}, "A", "sentiment", 1, 2)["entities"][0], "hierarchicalKey", "Use 'entityId'."),
])
def test_a_removed_dictionary_key_names_its_replacement(row, name, instead):
    row = row()
    for ask in (lambda: row[name], lambda: row.get(name), lambda: row.get(name, 0)):
        with pytest.raises(KeyError) as raised:
            ask()
        assert "was removed in sentisense 1.0.0" in str(raised.value) and instead in str(raised.value)
    assert name not in row


def test_the_rows_are_still_ordinary_dictionaries():
    row = _call("get_fundamentals", STATEMENT, "A")
    assert isinstance(row, dict) and row == {"ticker": "A", "revenue": 1.0}
    assert json.loads(json.dumps(row)) == row == copy.deepcopy(row) == pickle.loads(pickle.dumps(row))
    assert row.get("netIncome") is None and row.get("netIncome", 5) == 5
    with pytest.raises(KeyError, match="^'netIncome'$"):
        row["netIncome"]


def test_the_method_and_the_type_name_their_replacements():
    client = SentiSenseClient(api_key="ssk_test")
    with pytest.raises(AttributeError, match=r"Use 'get_popular_entities\(\)'"):
        client.get_popular_kb_entities()
    with pytest.raises(AttributeError, match="has no attribute 'nothing'$"):
        client.nothing
    with pytest.raises(ImportError, match="Use 'OntologyEntity'"):
        from sentisense import KBEntity  # noqa: F401
    with pytest.raises(ImportError, match="Use 'OntologyEntity'"):
        from sentisense.types import KBEntity  # noqa: F401
    assert not hasattr(sentisense, "nothing")


def test_the_documented_ways_to_yaml():
    # yaml.safe_dump takes exact built-in types only, so that is what each way has to give.
    def exact(value):
        if isinstance(value, dict):
            return type(value) is dict and all(exact(item) for item in value.values())
        if isinstance(value, list):
            return type(value) is list and all(exact(item) for item in value)
        return value is None or type(value) in (str, int, float, bool)

    history = _call("get_fundamentals_history", {"periods": [STATEMENT]}, "A")
    assert not exact(history)
    assert exact(json.loads(json.dumps(history)))
    assert exact(dict(_call("get_stock_entities", [{"id": "kb/person/1", "urlSlug": "x"}], "A")[0]))
    assert exact(_call("get_analyst_consensus_history", {"data": HISTORY}, "A").to_dict())
    assert exact(_call("get_stock_quote", {"ticker": "A", "extendedHours": {"price": 1.0}}, "A").to_dict())
