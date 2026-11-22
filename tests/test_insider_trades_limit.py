"""``get_insider_trades`` takes an optional ``limit``.

Omitting it has to keep sending exactly the request earlier versions sent, so callers
who never pass it see no change. Passing it has to reach the wire as ``limit``, and the
envelope's ``totalCount`` (the size of the whole window) has to read through.
"""

from unittest.mock import MagicMock, patch

import pytest
import requests

from sentisense import InsiderTrade, SentiSenseClient


class _Sent(Exception):
    """Raised by the mocked transport once it has seen the request."""


@pytest.fixture
def client():
    return SentiSenseClient("test-api-key")


def _mock_response(json_data):
    resp = MagicMock()
    resp.status_code = 200
    resp.ok = True
    resp.reason = "OK"
    resp.json.return_value = json_data
    return resp


def _prepared_url(client, *args, **kwargs):
    """The URL requests would put on the wire for this call. Nothing is sent."""
    seen = {}

    def transport(url, **kw):
        seen["url"], seen["params"] = url, kw.get("params")
        raise _Sent

    with patch.object(client.session, "get", side_effect=transport):
        with pytest.raises(_Sent):
            client.get_insider_trades(*args, **kwargs)
    return requests.Request("GET", seen["url"], params=seen["params"]).prepare().url


BASE = "https://app.sentisense.ai/api/v1/insider/trades"


class TestInsiderTradesQueryString:
    def test_without_limit_the_request_is_unchanged(self, client):
        assert _prepared_url(client, "NVDA") == BASE + "/NVDA?lookbackDays=90"

    def test_without_limit_and_a_lookback(self, client):
        assert _prepared_url(client, "NVDA", 365) == BASE + "/NVDA?lookbackDays=365"

    def test_limit_is_sent(self, client):
        assert (
            _prepared_url(client, "NVDA", 365, limit=10)
            == BASE + "/NVDA?lookbackDays=365&limit=10"
        )

    def test_limit_with_the_default_lookback(self, client):
        assert _prepared_url(client, "brk.b", limit=1) == BASE + "/BRK.B?lookbackDays=90&limit=1"

    @pytest.mark.parametrize("limit", [0, -1, 5000])
    def test_out_of_range_values_are_left_to_the_server(self, client, limit):
        # The server rejects values below 1 and caps values above 1000; the SDK
        # forwards what it was given rather than guessing at either rule.
        assert _prepared_url(client, "NVDA", limit=limit) == (
            BASE + "/NVDA?lookbackDays=90&limit=%d" % limit
        )

    def test_limit_is_keyword_only(self, client):
        with pytest.raises(TypeError):
            client.get_insider_trades("NVDA", 90, 10)  # type: ignore[misc]


class TestInsiderTradesTotalCount:
    @patch.object(SentiSenseClient, "_get")
    def test_total_count_reads_through(self, mock_get, client):
        mock_get.return_value = _mock_response(
            {
                "isPreview": False,
                "previewReason": None,
                "totalCount": 137,
                "data": [
                    {"ticker": "NVDA", "transactionCode": "S", "insiderName": "Jane Doe"},
                    {"ticker": "NVDA", "transactionCode": "P", "insiderName": "John Roe"},
                ],
            }
        )
        result = client.get_insider_trades("NVDA", limit=2)
        mock_get.assert_called_once_with(
            "/api/v1/insider/trades/NVDA", params={"lookbackDays": 90, "limit": 2}
        )
        assert result.total_count == 137
        assert len(result) == 2
        assert isinstance(result[0], InsiderTrade)
        assert result[0].ticker == "NVDA"

    @patch.object(SentiSenseClient, "_get")
    def test_without_limit_total_count_stays_absent(self, mock_get, client):
        mock_get.return_value = _mock_response(
            {"isPreview": False, "previewReason": None, "data": []}
        )
        result = client.get_insider_trades("NVDA")
        mock_get.assert_called_once_with(
            "/api/v1/insider/trades/NVDA", params={"lookbackDays": 90}
        )
        assert result.total_count is None
