"""Request shapes and nested decoding across the product research routes."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

from sentisense import APIError, PulsePlatform, SentiSenseClient, WhatChanged


CASES = json.loads((Path(__file__).parent / "fixtures/consumer_pulse.json").read_text())


@pytest.fixture
def client():
    return SentiSenseClient("test-api-key")


def response(case):
    result = requests.Response()
    result.status_code = 200
    result._content = json.dumps(CASES[case]).encode()
    return result


def test_trending(client):
    with patch.object(client, "_get", return_value=response("trending")) as get:
        result = client.get_pulse_trending(window="30d", kind="company", limit=12)
    get.assert_called_once_with(
        "/api/v1/pulse/trending", params={"window": "30d", "kind": "company", "limit": 12}
    )
    assert result.rows[0].kind == "company"
    assert result.rows[0].attention.contributors[0].perDay.current == 9
    assert result.previewReason == "NEW_PLAN" and result.isPreview
    assert result.upgrade["plan"] == "PRO"
    assert result.withheldFields == ["rows"] and result.totalCount == 12
    assert result.futureField == "kept"


def test_products(client):
    with patch.object(client, "_get", return_value=response("stockProducts")) as get:
        result = client.get_pulse_stock_products("ex", days=90)
    get.assert_called_once_with("/api/v1/pulse/stocks/EX", params={"days": 90})
    assert result.sampleCompany and not result.isPreview
    assert result.priceChange7d is None and result.products[0].mentions7d == 0
    assert result.unpricedAttention[0].urlSlug is None


@pytest.mark.parametrize("series", [False, True])
def test_social(client, series):
    with patch.object(client, "_get", return_value=response("companySocial")) as get:
        result = client.get_pulse_company_social("Example", window="7d", series=series)
    get.assert_called_once_with(
        "/api/v1/pulse/companies/Example/social", params={"window": "7d", "series": str(series).lower()}
    )
    assert result.products[0].platforms[0].series == [("2026-12-01", 101.5)]
    assert result.officialPosts.posts == 0 and result.officialPosts.change is None


def test_platform_series_keeps_valid_points_and_distinguishes_missing_data():
    assert PulsePlatform.from_dict({}).series is None
    assert PulsePlatform.from_dict({"series": []}).series == []
    row = PulsePlatform.from_dict({"series": [None, ["short"], ["2026-12-01", 0]]})
    assert row.series == [("2026-12-01", 0)]


def test_attention_rows(client):
    with patch.object(client, "_get", return_value=response("entities")) as get:
        result = client.get_pulse_entities(["Example-App", "EX"], days=7)
    get.assert_called_once_with("/api/v1/pulse/entities", params={"ids": "Example-App,EX", "days": 7})
    assert result.rows[0].wow is None and result.rows[0].newField == "kept"
    assert result.meta.maxIds == 10 and result.withheldFields is None


def test_ids_are_one_request_even_over_limit(client):
    ids = [str(i) for i in range(61)]
    error = requests.Response()
    error.status_code = 400
    error._content = b'{"error":"too_many_ids","message":"Too many ids"}'
    with patch.object(client.session, "get", return_value=error) as get:
        with pytest.raises(APIError) as caught:
            client.get_pulse_entities(ids)
        assert caught.value.code == "too_many_ids"
        assert get.call_count == 1
        assert get.call_args.kwargs["params"] == {"ids": ",".join(ids)}
        with pytest.raises(TypeError):
            client.get_pulse_entities("EX")


def test_discoveries(client):
    with patch.object(client, "_get", return_value=response("discoveries")) as get:
        result = client.get_pulse_discoveries(limit=4)
    get.assert_called_once_with("/api/v1/pulse/discoveries", params={"limit": 4})
    assert result.rows[0].urlSlug is None and result.rows[0].state == "under_review"


def test_entity_detail(client):
    with patch.object(client, "_get", return_value=response("getEntity")) as get:
        result = client.get_entity("Example-App")
    get.assert_called_once_with("/api/v1/ontology/entities/Example-App")
    assert result.profile.maker.ticker == "EX"
    assert result.relatedEntities[0].relation.direction == "outbound"
    assert result.latestMetrics["sentisense_score"] == 0


def test_what_changed(client):
    with patch.object(client, "_get", return_value=response("getWhatChanged")) as get:
        result = client.get_what_changed("ex", form="10-K", limit=2)
    get.assert_called_once_with("/api/v1/stocks/EX/what-changed", params={"form": "10-K", "limit": 2})
    assert isinstance(result, WhatChanged)
    assert result.sample_company and result.total_count == 2
    assert result.data[0].diff.blocks[0].newParagraphs == 1
    assert result.data[0].diff.blocks[0].oldExcerpt is None
    with patch.object(client, "_get", return_value=response("preview")) as get:
        preview = client.get_what_changed("EX")
    get.assert_called_once_with("/api/v1/stocks/EX/what-changed", params={})
    assert preview.data[0].diff is None
    assert preview.preview_reason == "NEW_PLAN" and preview.withheld_fields == ["data[].diff"]


@pytest.mark.parametrize("method,case", [
    ("get_pulse_stock_products", "stockProducts"), ("get_pulse_company_social", "companySocial"),
    ("get_entity", "getEntity"), ("get_what_changed", "getWhatChanged"),
])
def test_path_segments(client, method, case):
    call = getattr(client, method)
    with patch.object(client, "_get", return_value=response(case)) as get:
        for invalid in ("", " ", ".", ".."):
            with pytest.raises(ValueError):
                call(invalid)
        get.assert_not_called()
        call("A/B?# %")
        assert "A%2FB%3F%23%20%25" in get.call_args.args[0]


def test_options_are_keyword_only(client):
    for call, args in [
        (client.get_pulse_trending, ("7d",)), (client.get_pulse_stock_products, ("EX", 7)),
        (client.get_pulse_company_social, ("EX", "7d")), (client.get_pulse_entities, (["EX"], 7)),
        (client.get_pulse_discoveries, (2,)), (client.get_what_changed, ("EX", "10-K")),
    ]:
        with pytest.raises(TypeError):
            call(*args)
