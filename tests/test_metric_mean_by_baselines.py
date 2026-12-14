"""Unit tests for ``get_metrics_mean_by`` and ``get_metrics_baselines``.

Contracts gated here:

* Mean-by puts the dimension in the path and sends only the window and weighting the
  caller set; the result is the API's flat dict, unchanged.
* Baselines sends no query and returns the API's dict, unchanged, with the documented keys.
* Each path argument is one percent-encoded segment, and an empty, whitespace-only, ``.``
  or ``..`` argument raises ``ValueError`` before any request.
* The two keys the API sends but the SDK leaves undeclared on purpose (a day's ``dayName``,
  a second name for ``dayOfWeek``, and a baseline's ``ttlDays``) stay undeclared.

The fixture is a live capture from 2026-12-13, trimmed to one week and two days.
"""

import json
from pathlib import Path
from typing import Dict, get_type_hints
from unittest.mock import MagicMock, patch

import pytest
import requests

import sentisense
from sentisense import (
    MetricBaseline,
    MetricBaselineDay,
    MetricBaselines,
    MetricBaselineWeek,
    SentiSenseClient,
)

FIXTURE = json.loads(
    (Path(__file__).resolve().parent / "fixtures" / "metric_mean_by_baselines_live.json").read_text()
)


@pytest.fixture
def client():
    return SentiSenseClient("test-api-key")


def _mock_response(json_data):
    resp = MagicMock()
    resp.status_code = 200
    resp.ok = True
    resp.json.return_value = json_data
    return resp


class TestMeanByRequest:
    @patch.object(SentiSenseClient, "_get")
    def test_defaults_are_sentiment_by_source_with_no_query(self, mock_get, client):
        mock_get.return_value = _mock_response(FIXTURE["meanBySource"])
        result = client.get_metrics_mean_by("AAPL")
        mock_get.assert_called_once_with(
            "/api/v2/metrics/entity/AAPL/metric/sentiment/mean-by/source", params={}
        )
        assert result == FIXTURE["meanBySource"]
        assert all(isinstance(v, float) for v in result.values())

    @patch.object(SentiSenseClient, "_get")
    def test_window_and_weighting_are_forwarded(self, mock_get, client):
        mock_get.return_value = _mock_response(FIXTURE["meanBySourceWeighted"])
        result = client.get_metrics_mean_by(
            "Tim-Cook",
            "sentiment",
            "publisher",
            start_time=1795996800000,
            end_time=1796601600000,
            weighting="mentions",
        )
        mock_get.assert_called_once_with(
            "/api/v2/metrics/entity/Tim-Cook/metric/sentiment/mean-by/publisher",
            params={"startTime": 1795996800000, "endTime": 1796601600000, "weighting": "mentions"},
        )
        assert result == FIXTURE["meanBySourceWeighted"]

    @patch.object(SentiSenseClient, "_get")
    def test_one_end_of_the_window_alone(self, mock_get, client):
        mock_get.return_value = _mock_response({})
        assert client.get_metrics_mean_by("AAPL", "mentions", "type", end_time=1796601600000) == {}
        assert mock_get.call_args.kwargs["params"] == {"endTime": 1796601600000}

    def test_reserved_characters_stay_inside_their_segment(self, client):
        with patch.object(client.session, "get", return_value=_mock_response({})) as get:
            client.get_metrics_mean_by("A/B?x", "senti ment", "so#urce")
        url = requests.Request("GET", get.call_args[0][0]).prepare().url
        assert "/entity/A%2FB%3Fx/metric/senti%20ment/mean-by/so%23urce" in url

    @pytest.mark.parametrize(
        "args, name",
        [
            (("", "sentiment", "source"), "symbol"),
            (("AAPL", "  ", "source"), "metric_type"),
            (("AAPL", "sentiment", ".."), "dimension"),
            (("AAPL", "sentiment", "."), "dimension"),
        ],
    )
    def test_unusable_path_argument_raises_before_any_request(self, client, args, name):
        with patch.object(client.session, "get") as get:
            with pytest.raises(ValueError) as caught:
                client.get_metrics_mean_by(*args)
        assert name in str(caught.value)
        get.assert_not_called()


class TestBaselinesRequest:
    @patch.object(SentiSenseClient, "_get")
    def test_path_and_no_query(self, mock_get, client):
        mock_get.return_value = _mock_response(FIXTURE["baselines"])
        result = client.get_metrics_baselines("AAPL", "sentiment")
        mock_get.assert_called_once_with("/api/v2/metrics/entity/AAPL/baselines/sentiment")
        assert result == FIXTURE["baselines"]

    @patch.object(SentiSenseClient, "_get")
    def test_documented_keys_on_the_live_shape(self, mock_get, client):
        mock_get.return_value = _mock_response(FIXTURE["baselines"])
        result = client.get_metrics_baselines("AAPL", "sentiment")
        assert result["metricType"] == "sentiment"
        assert result["defaultBaseline"] == "HISTORICAL_WEEKLY"
        assert result["showByDefault"] is True
        assert result["availableBaselines"] == ["HISTORICAL_WEEKLY", "PEER_WEEKLY"]
        historical = result["baselines"]["HISTORICAL_WEEKLY"]
        assert historical["baselineType"] == "HISTORICAL_WEEKLY"
        assert historical["peerGroup"] is None
        assert isinstance(historical["lastUpdated"], int)
        week = historical["weeklyData"][0]
        assert week["weekOf"] == "2026-W49"
        assert isinstance(week["averageValue"], float)
        assert isinstance(week["dataPoints"], int)
        assert isinstance(week["weekStartTimestamp"], int)
        day = week["dailyData"][0]
        assert day["dayOfWeek"] == "SATURDAY"
        assert isinstance(day["baselineValue"], float)
        assert isinstance(day["dataPoints"], int)
        assert day["hasReliableData"] is True
        assert result["baselines"]["PEER_WEEKLY"]["peerGroup"] == "peers"

    @patch.object(SentiSenseClient, "_get")
    def test_empty_when_no_baseline_has_been_computed(self, mock_get, client):
        mock_get.return_value = _mock_response(FIXTURE["baselinesEmpty"])
        result = client.get_metrics_baselines("AAPL", "sentisense_score")
        assert result["baselines"] == {}
        assert result["availableBaselines"] == []

    @pytest.mark.parametrize("args, name", [(("", "sentiment"), "symbol"), (("AAPL", ".."), "metric_type")])
    def test_unusable_path_argument_raises_before_any_request(self, client, args, name):
        with patch.object(client.session, "get") as get:
            with pytest.raises(ValueError) as caught:
                client.get_metrics_baselines(*args)
        assert name in str(caught.value)
        get.assert_not_called()


class TestTypes:
    def test_declared_keys_match_the_fixture_minus_the_undeclared_pair(self):
        baseline = FIXTURE["baselines"]["baselines"]["HISTORICAL_WEEKLY"]
        week = baseline["weeklyData"][0]
        day = week["dailyData"][0]
        assert set(MetricBaselines.__annotations__) == set(FIXTURE["baselines"])
        assert set(MetricBaseline.__annotations__) == set(baseline) - {"ttlDays"}
        assert set(MetricBaselineWeek.__annotations__) == set(week)
        assert set(MetricBaselineDay.__annotations__) == set(day) - {"dayName"}

    def test_return_annotations(self):
        mean_by = get_type_hints(SentiSenseClient.get_metrics_mean_by)
        baselines = get_type_hints(SentiSenseClient.get_metrics_baselines)
        assert mean_by["return"] == Dict[str, float]
        assert baselines["return"] is MetricBaselines

    def test_literal_aliases_are_exported(self):
        assert sentisense.MetricDimension.__args__ == ("source", "publisher", "type")
        assert sentisense.MetricBaselineType.__args__ == ("HISTORICAL_WEEKLY", "PEER_WEEKLY")
