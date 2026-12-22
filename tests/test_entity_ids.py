"""Entity ids have one spelling, whichever one the API sends, and either works as an argument."""

from unittest.mock import MagicMock, patch

import pytest

from sentisense import SentiSenseClient
from sentisense.types import EntityDetail, RelatedEntity, _public_id


def _call(method, payload, *args):
    response = MagicMock()
    response.json.return_value = payload
    client = SentiSenseClient(api_key="ssk_test")
    with patch.object(client, "_get", return_value=response) as get:
        return getattr(client, method)(*args), get


@pytest.mark.parametrize("sent, read", [
    ("kb/person/65", "kb-person-65"),
    ("kb-person-65", "kb-person-65"),
    ("kb/product/9f3a", "kb-product-9f3a"),
    ("Tim-Cook", "Tim-Cook"),
    ("kb/a/b/c", "kb/a/b/c"),
    (None, None),
])
def test_one_spelling(sent, read):
    assert _public_id(sent) == read


@pytest.mark.parametrize("slash", [True, False])
def test_every_id_reads_the_same_before_and_after_the_api_switches(slash):
    def kb(kind, number):
        return f"kb/{kind}/{number}" if slash else f"kb-{kind}-{number}"

    stocks, _ = _call("get_all_stocks_detailed", [{"ticker": "AAPL", "kbEntityId": kb("company", 1)}])
    assert stocks[0].kbEntityId == "kb-company-1"
    etfs, _ = _call("list_etfs", [{"ticker": "VOO", "kbEntityId": kb("etf", 28)}])
    assert etfs[0].kbEntityId == "kb-etf-28"
    documents, _ = _call(
        "get_documents_by_ticker", {"documents": [{"id": "1", "sentiment": [{"entityId": kb("etf", 28)}]}]}, "VOO")
    assert documents.documents[0].sentiment[0].entityId == "kb-etf-28"
    story, _ = _call("get_story_detail", {"id": "s", "relatedEntities": [{"entityId": kb("person", 1)}]}, "s")
    assert story["relatedEntities"][0]["entityId"] == "kb-person-1"
    breakdown, _ = _call(
        "get_stock_metrics_breakdown",
        {"kbEntityId": kb("company", 1),
         "entities": [{"entityId": kb("person", 1), "hierarchicalKey": f"{kb('company', 1)}#x", "value": 2}]},
        "AAPL", "sentiment", 1, 2)
    assert breakdown == {"kbEntityId": "kb-company-1", "entities": [{"entityId": "kb-person-1", "value": 2}]}


def test_only_the_entity_you_asked_for_has_an_id():
    row = {"displayName": "x", "type": "PERSON", "iconUrl": None}
    detail = EntityDetail.from_dict({
        "entity": {**row, "id": "kb/person/66"}, "relatedEntities": [{**row, "id": "kb/company/35", "relation": {"type": "LEADS"}}],
    })
    assert detail.entity.id == "kb-person-66" and dict(detail.entity.extra_fields) == {}
    related = detail.relatedEntities[0]
    assert isinstance(related, RelatedEntity) and related.relation.type == "LEADS"
    assert not hasattr(related, "id") and dict(related.extra_fields) == {}


@pytest.mark.parametrize("asked", ["kb/person/66", "kb-person-66"])
def test_either_spelling_works_as_an_argument(asked):
    _, get = _call("get_entity", {"entity": {}}, asked)
    assert get.call_args.args[0] == "/api/v1/ontology/entities/kb-person-66"
    _, get = _call("get_documents_by_entity", {"documents": []}, asked)
    assert get.call_args.args[0] == "/api/v1/documents/entity/kb-person-66"
