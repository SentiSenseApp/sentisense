"""Request shapes and nested decoding across the product research routes."""

import dataclasses
import json
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

from sentisense import (
    APIError, EntityDetail, PreviewResult, PulseAttention, PulseCompanySocial, PulseDiscoveries, PulseEntities,
    PulsePlatform, PulseStockProducts, PulseTrending, SentiSenseClient, UpgradeHint, WhatChanged,
)
from sentisense.types import APIModel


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
    assert result.rows[0].company.ticker == "EX" and result.rows[0].attention.anomaly is None
    spike = result.rows[1]
    assert spike.company.listing == "XETRA: EXC" and spike.company.ticker is None
    assert spike.links.social.endswith("/Example-Cola/social")
    assert spike.attention.change == 60.5 and spike.attention.driverLevels == {"search": 2}
    assert spike.attention.drivers == ["mentions", "search"]
    anomaly = spike.attention.anomaly
    assert (anomaly.kind, anomaly.since, anomaly.zscore) == ("spike", "2026-11-30", 3.58)
    assert anomaly.drivers == ["mentions"]
    assert spike.attention.confidence.historyDays == 42
    assert spike.attention.coverage.observedThrough == "2026-12-01"
    assert spike.attention.contributors[0].perDay.baseline == 10


def test_products(client):
    with patch.object(client, "_get", return_value=response("stockProducts")) as get:
        result = client.get_pulse_stock_products("ex", days=90)
    get.assert_called_once_with("/api/v1/pulse/stocks/EX", params={"days": 90})
    assert result.sampleCompany and not result.isPreview
    assert result.priceChange7d == -0.024 and result.withheldFields is None
    assert result.products[1].mentions7d == 0 and result.products[1].wow is None
    row = result.products[0]
    assert (row.mentions7d, row.mentionsPrior7d, row.wow) == (141, 62, 1.2742)
    assert (row.appReviewCount7d, row.appRating) == (1450, 4.3)
    assert (row.sentiment, row.sentimentDelta7d) == (0.1, 0.05)
    assert row.mentionsDaily[-1] == 17 and row.unpricedAttention is False
    assert result.unpricedAttention[0].urlSlug is None
    assert result.unpricedAttention[1].urlSlug == "Example-Maps"
    assert result.unpricedAttention[1].flaggedOn == "2026-11-30"


@pytest.mark.parametrize("method,args,case,path", [
    ("get_pulse_stock_products", ("EX",), "stockProductsPreview", "products[].mentionsDaily"),
    ("get_pulse_company_social", ("EX",), "companySocialPreview", "window"),
    ("get_pulse_entities", (["EX"],), "entities", "rows[].mentionsDaily"),
])
def test_previews(client, method, args, case, path):
    with patch.object(client, "_get", return_value=response(case)):
        result = getattr(client, method)(*args)
    assert result.isPreview and result.previewReason == "PRO_REQUIRED"
    assert result.withheldFields == [path] and result.upgrade["plan"] == "PRO"


@pytest.mark.parametrize("series", [False, True])
def test_social(client, series):
    with patch.object(client, "_get", return_value=response("companySocial")) as get:
        result = client.get_pulse_company_social("Example", window="7d", series=series)
    get.assert_called_once_with(
        "/api/v1/pulse/companies/Example/social", params={"window": "7d", "series": str(series).lower()}
    )
    assert result.products[0].platforms[0].series == [("2026-12-01", 101.5)]
    assert result.products[0].platforms[1].change == 0.3
    assert result.officialPosts.posts == 0 and result.officialPosts.change is None
    assert result.officialPosts.topPost is None
    posts = result.products[0].officialPosts
    assert (posts.weekStart, posts.weekEnd) == (1795478400, 1796083200)
    assert (posts.posts, posts.interactions, posts.change) == (9, 4150000, 8.4)
    assert posts.topPost.url == "https://www.instagram.com/p/DdExample01/"
    assert (posts.topPost.publishedAt, posts.topPost.interactions) == (1795800000, 910000)
    account = result.accounts[0]
    assert (account.platform, account.handle, account.asOf) == ("instagram", "example", "2026-11-30")
    assert (account.metrics[0].metric, account.metrics[0].value, account.metrics[0].change) == (
        "followers", 37200000, 0.4
    )
    assert account.metrics[1].change is None
    waiting = result.products[1].attention
    assert waiting.change is None and waiting.coverage.observedThrough is None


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
    assert result.rows[2].parentListing == "KRX: 000000"
    assert result.rows[2].parentListingCoverage == "public_untracked"
    assert result.meta.maxIds == 10 and result.windowDays == 30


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
    row = result.rows[1]
    assert (row.discoveredOn, row.groundingTier) == ("2026-11-30", "Direct")
    assert (row.mentionCount, row.distinctDocCount) == (17, 16)
    assert (row.parentName, row.parentTicker, row.urlSlug) == ("Example", "EX", "Example-2-Flash")
    assert result.rows[2].parentListing == "KRX: 000000"


def test_entity_detail(client):
    with patch.object(client, "_get", return_value=response("getEntity")) as get:
        result = client.get_entity("Example-App")
    get.assert_called_once_with("/api/v1/ontology/entities/Example-App")
    assert result.profile.maker.ticker == "EX"
    assert result.relatedEntities[0].relation.direction == "outbound"
    assert result.latestMetrics["sentisense_score"] == 0
    assert result.entity.appId == "1234567890" and result.description == "A utility app."
    assert result.profile.family.urlSlug == "Example-Apps"
    assert (result.profile.introduced, result.profile.retired) == ("2024-03", "2026-10")
    line = result.profile.modelLines[0]
    assert (line.name, line.introduced, line.retired) == ("Example App 2", "2025-06", "2026-09")
    assert result.profile.appStoreUrl.endswith("id1234567890") and result.profile.xHandle == "exampleapp"
    assert result.relatedEntities[1].relation.properties.introduced == "2025-06"


def test_person_and_company_detail(client):
    with patch.object(client, "_get", return_value=response("getEntityPerson")):
        person = client.get_entity("Alex-Example")
    assert person.entity.title == "CEO, Founder" and person.profile.nationality == "Uruguayan"
    current, former = person.profile.roles
    assert (current.role, current.since, current.until) == ("CEO", "2015", None)
    assert (former.until, former.company.listing) == ("2009", "KRX: 000000")
    assert (person.profile.founderOf[0].year, person.profile.founderOf[0].company.ticker) == ("1999", "EX")
    leads, _, founded, product = person.relatedEntities
    assert leads.relation.properties.role == "CEO" and leads.relation.via is None
    assert founded.relation.properties.year == "1999"
    assert product.relation.via.urlSlug == "Example"
    with patch.object(client, "_get", return_value=response("getEntityCompany")):
        company = client.get_entity("Example-Phones")
    assert company.entity.listing == "KRX: 000000"
    assert (company.profile.founded, company.profile.headquarters) == ("1969", "Montevideo, Uruguay")
    assert company.relatedEntities[0].relation.direction == "mutual"


def test_what_changed(client):
    with patch.object(client, "_get", return_value=response("getWhatChanged")) as get:
        result = client.get_what_changed("ex", form="10-K", limit=2)
    get.assert_called_once_with("/api/v1/stocks/EX/what-changed", params={"form": "10-K", "limit": 2})
    assert isinstance(result, WhatChanged)
    assert result.sample_company and result.total_count == 2
    filing = result.data[0]
    assert (filing.filedAt, filing.reportDate) == ("2026-12-01", "2026-09-30")
    assert filing.edgarUrl.startswith("https://www.sec.gov/") and filing.materialityLabel == "MINOR"
    assert (filing.diff.paragraphsAdded, filing.diff.paragraphsModified, filing.diff.paragraphsRemoved) == (1, 2, 3)
    assert (filing.diff.charsAdded, filing.diff.charsRemoved) == (80, 70)
    assert (filing.diff.changedRatio, filing.diff.noveltyRatio) == (0.2, 0.1)
    assert filing.diff.topNewTerms == ["text"] and filing.diff.identical is False
    added, modified, removed = filing.diff.blocks
    assert added.newParagraphs == 1 and added.oldExcerpt is None and added.similarity is None
    assert (modified.similarity, modified.oldExcerpt, modified.newExcerpt) == (0.6, "Before", "After")
    assert removed.oldParagraphs == 1 and removed.newExcerpt is None
    assert result.data[1].diff is None and result.data[1].noMaterialChanges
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


RESPONSES = {
    "trending": PulseTrending, "stockProducts": PulseStockProducts, "stockProductsPreview": PulseStockProducts,
    "companySocial": PulseCompanySocial, "companySocialPreview": PulseCompanySocial,
    "entities": PulseEntities, "discoveries": PulseDiscoveries,
    "getEntity": EntityDetail, "getEntityPerson": EntityDetail, "getEntityCompany": EntityDetail,
    "getWhatChanged": WhatChanged, "preview": WhatChanged,
}


def test_every_response_key_is_declared_and_every_declared_field_is_served(client):
    """A misspelled field name fails here: its wire key is undeclared, and nothing ever fills it."""
    sent = defaultdict(set)

    def collect(model, body):
        if isinstance(model, APIModel):
            sent[type(model)].update(body)
            for f in dataclasses.fields(model):
                collect(getattr(model, f.name), body.get(f.name))
        elif isinstance(model, list):
            for item, row in zip(model, body):
                collect(item, row)

    assert set(RESPONSES) == set(CASES)
    for case, cls in RESPONSES.items():
        body = CASES[case]
        assert set(body.get("upgrade", {})) <= set(UpgradeHint.__annotations__)
        if cls is WhatChanged:
            with patch.object(client, "_get", return_value=response(case)):
                result = client.get_what_changed("EX")
            assert isinstance(result, PreviewResult)
            collect(result.data, body["data"])
        else:
            collect(cls.from_dict(body), body)
    # The client drops these before a caller sees the entity.
    for cls in sent:
        sent[cls] -= set(cls._REMOVED)
    differences = {
        cls.__name__: keys ^ {f.name for f in dataclasses.fields(cls)} for cls, keys in sent.items()
    }
    assert {name: keys - {"futureField", "newField"} for name, keys in differences.items()} == {
        name: set() for name in differences
    }
    assert len(differences) > 30


def test_null_values_keep_the_default_and_null_rows_are_skipped():
    attention = PulseAttention.from_dict({
        "change": None, "drivers": None, "contributors": [None, {"driver": "mentions"}],
        "anomaly": {"drivers": None},
    })
    assert attention.change is None and attention.drivers == [] and attention.anomaly.drivers == []
    assert [c.driver for c in attention.contributors] == ["mentions"]
    page = PulseEntities.from_dict({"rows": [None, {"mentionsDaily": None}], "withheldFields": None})
    assert [row.mentionsDaily for row in page.rows] == [[]] and page.withheldFields is None
    assert PulseTrending.from_dict({"rows": None}).rows == []
    detail = EntityDetail.from_dict({"profile": {"roles": None}, "relatedEntities": None})
    assert detail.profile.roles is None and detail.relatedEntities == []
