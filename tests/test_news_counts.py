"""Unit tests for the news event counts and headline scores methods.

Contracts gated here:

* Each method calls its own path; the entity methods put the identifier in one path segment
  and refuse one that cannot fill it, before any request is sent.
* ``days``, ``from_date`` and ``to_date`` go on the query string as ``days``, ``from`` and
  ``to``, and only when given.
* The preview envelope unwraps: ``data`` is the payload dictionary, and a free preview carries
  ``is_preview`` and ``preview_reason``.
* The exported TypedDicts declare exactly the keys the response carries, at every level.
* The day identities the docs state hold on the fixtures.

The fixtures are full responses in the API's shape with synthetic values.
"""

import copy
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from sentisense import (
    EventCategory,
    EventCounts,
    EventCountsDay,
    HeadlineScore,
    HeadlineScoreCounts,
    HeadlineScoreLevel,
    HeadlineScores,
    HeadlineScoresDay,
    PreviewResult,
    SentiSenseClient,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load(name):
    return json.loads((FIXTURES / name).read_text())


EVENT_COUNTS = _load("event_counts.json")
HEADLINE_SCORES = _load("headline_scores.json")
MARKET_EVENT_COUNTS = _load("market_event_counts.json")
MARKET_HEADLINE_SCORES = _load("market_headline_scores.json")


@pytest.fixture
def client():
    return SentiSenseClient("test-api-key")


def _mock_response(json_data):
    resp = MagicMock()
    resp.status_code = 200
    resp.ok = True
    resp.json.return_value = json_data
    return resp


def _preview(full):
    body = copy.deepcopy(full)
    body["isPreview"] = True
    body["previewReason"] = "PRO_REQUIRED"
    body["upgrade"] = {"url": "https://app.sentisense.ai/pricing"}
    return body


ENTITY_METHODS = [
    ("get_event_counts", "event-counts", EVENT_COUNTS),
    ("get_headline_scores", "headline-scores", HEADLINE_SCORES),
]
MARKET_METHODS = [
    ("get_market_event_counts", "/api/v2/metrics/market/event-counts", MARKET_EVENT_COUNTS),
    ("get_market_headline_scores", "/api/v2/metrics/market/headline-scores", MARKET_HEADLINE_SCORES),
]


class TestRequest:
    @pytest.mark.parametrize("method, route, body", ENTITY_METHODS)
    @patch.object(SentiSenseClient, "_get")
    def test_entity_path_and_default_params(self, mock_get, client, method, route, body):
        mock_get.return_value = _mock_response(body)
        getattr(client, method)("EXMP")
        mock_get.assert_called_once_with("/api/v2/metrics/entity/EXMP/%s" % route, params={})

    @pytest.mark.parametrize("method, route, body", ENTITY_METHODS)
    @patch.object(SentiSenseClient, "_get")
    def test_entity_slug_and_reserved_characters_stay_in_one_segment(
        self, mock_get, client, method, route, body
    ):
        mock_get.return_value = _mock_response(body)
        getattr(client, method)("Example-Entity")
        getattr(client, method)("A/B?C")
        paths = [c.args[0] for c in mock_get.call_args_list]
        assert paths == [
            "/api/v2/metrics/entity/Example-Entity/%s" % route,
            "/api/v2/metrics/entity/A%%2FB%%3FC/%s" % route,
        ]

    @pytest.mark.parametrize("method, route, body", ENTITY_METHODS)
    @pytest.mark.parametrize("symbol", ["", "   ", ".", ".."])
    @patch.object(SentiSenseClient, "_get")
    def test_unusable_symbol_raises_before_any_request(
        self, mock_get, client, method, route, body, symbol
    ):
        with pytest.raises(ValueError):
            getattr(client, method)(symbol)
        mock_get.assert_not_called()

    @pytest.mark.parametrize("method, path, body", MARKET_METHODS)
    @patch.object(SentiSenseClient, "_get")
    def test_market_path_and_default_params(self, mock_get, client, method, path, body):
        mock_get.return_value = _mock_response(body)
        getattr(client, method)()
        mock_get.assert_called_once_with(path, params={})

    @patch.object(SentiSenseClient, "_get")
    def test_days_is_sent_as_days(self, mock_get, client):
        mock_get.return_value = _mock_response(EVENT_COUNTS)
        client.get_event_counts("EXMP", days=7)
        assert mock_get.call_args.kwargs["params"] == {"days": 7}

    @patch.object(SentiSenseClient, "_get")
    def test_dates_are_sent_as_from_and_to(self, mock_get, client):
        mock_get.return_value = _mock_response(MARKET_HEADLINE_SCORES)
        client.get_market_headline_scores(from_date="2026-11-01", to_date="2026-11-22")
        assert mock_get.call_args.kwargs["params"] == {"from": "2026-11-01", "to": "2026-11-22"}

    @patch.object(SentiSenseClient, "_get")
    def test_positional_window_arguments(self, mock_get, client):
        mock_get.return_value = _mock_response(HEADLINE_SCORES)
        client.get_headline_scores("EXMP", None, "2026-10-07", "2026-11-22")
        assert mock_get.call_args.kwargs["params"] == {"from": "2026-10-07", "to": "2026-11-22"}


class TestResponse:
    @pytest.mark.parametrize("method, route, body", ENTITY_METHODS)
    @patch.object(SentiSenseClient, "_get")
    def test_full_response_unwraps(self, mock_get, client, method, route, body):
        mock_get.return_value = _mock_response(body)
        result = getattr(client, method)("EXMP")
        assert isinstance(result, PreviewResult)
        assert result.is_preview is False
        assert result.preview_reason is None
        assert result.data == body["data"]
        assert result.data["from"] <= result.data["to"]

    @pytest.mark.parametrize("method, path, body", MARKET_METHODS)
    @patch.object(SentiSenseClient, "_get")
    def test_free_preview_keeps_the_shape(self, mock_get, client, method, path, body):
        mock_get.return_value = _mock_response(_preview(body))
        result = getattr(client, method)()
        assert result.is_preview is True
        assert result.preview_reason == "PRO_REQUIRED"
        assert result.data == body["data"]
        assert result.data["entity"] == "market"

    def test_days_are_oldest_first_and_as_of_is_the_newest(self):
        for body in (EVENT_COUNTS, HEADLINE_SCORES, MARKET_EVENT_COUNTS, MARKET_HEADLINE_SCORES):
            data = body["data"]
            dates = [d["date"] for d in data["days"]]
            assert dates == sorted(dates)
            assert data["asOf"] == dates[-1]
            assert data["timezone"] == "America/New_York"


def _keys(type_):
    return set(type_.__annotations__)


class TestDeclaredKeys:
    """The TypedDicts name exactly the keys on the wire, so a typed read never misses one."""

    @pytest.mark.parametrize("body", [EVENT_COUNTS, MARKET_EVENT_COUNTS])
    def test_event_counts_keys(self, body):
        data = body["data"]
        assert set(data) == _keys(EventCounts)
        for category in data["categories"]:
            assert set(category) == _keys(EventCategory)
        for day in data["days"]:
            assert set(day) == _keys(EventCountsDay)

    @pytest.mark.parametrize("body", [HEADLINE_SCORES, MARKET_HEADLINE_SCORES])
    def test_headline_scores_keys(self, body):
        data = body["data"]
        assert set(data) == _keys(HeadlineScores)
        for score in data["scores"]:
            assert set(score) == _keys(HeadlineScore)
            for level in score["levels"]:
                assert set(level) == _keys(HeadlineScoreLevel)
        for day in data["days"]:
            assert set(day) == _keys(HeadlineScoresDay)
            for counts in day["scores"].values():
                assert set(counts) == _keys(HeadlineScoreCounts)


class TestDayIdentities:
    @pytest.mark.parametrize("body", [EVENT_COUNTS, MARKET_EVENT_COUNTS])
    def test_event_counts_add_up(self, body):
        data = body["data"]
        keys = [c["key"] for c in data["categories"]]
        assert keys == ["RESULTS", "PRODUCT", "ANALYST", "DEALS", "LEGAL", "PEOPLE", "MACRO"]
        for day in data["days"]:
            assert list(day["categories"]) == keys
            assert day["withEvent"] == day["classified"] - day["noEvent"]
            assert day["withEvent"] == sum(day["categories"].values())
            assert day["classified"] <= day["headlines"]

    @pytest.mark.parametrize("body", [HEADLINE_SCORES, MARKET_HEADLINE_SCORES])
    def test_headline_scores_add_up(self, body):
        data = body["data"]
        scores = {s["key"]: s for s in data["scores"]}
        assert list(scores) == ["UNCERTAINTY", "PROMOTION", "RESOLUTION"]
        for day in data["days"]:
            assert day["strongHeadlines"] <= day["rated"] <= day["headlines"]
            for key, counts in day["scores"].items():
                levels = scores[key]["levels"]
                assert len(counts["levels"]) == len(levels)
                strong = sum(n for n, level in zip(counts["levels"], levels) if level["strong"])
                assert counts["strong"] == strong
                assert counts["rated"] <= day["rated"]

    def test_levels_are_contiguous_and_the_top_is_open(self):
        for score in HEADLINE_SCORES["data"]["scores"]:
            levels = score["levels"]
            for lower, upper in zip(levels, levels[1:]):
                assert lower["to"] == upper["from"]
            assert levels[-1]["to"] is None
            assert all(level["strong"] == (level["from"] >= score["strongFrom"]) for level in levels)
