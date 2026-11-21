"""Proves the suite cannot reach the network.

With no mock in place, a client call fails on the guard in ``tests/conftest.py`` and
nothing is sent. Each test checks for the guard before it calls anything, so if the guard
were ever removed these tests fail without sending a request to the live API.
"""

import pytest
import requests.adapters

from sentisense import SentiSenseClient

MARKER = "_sentisense_tests_no_network"


def _guard():
    send = requests.adapters.HTTPAdapter.send
    assert getattr(send, MARKER, False) is True, "the no-network guard is not installed"
    return send


def test_the_http_adapter_is_the_guard():
    assert isinstance(_guard().blocked_requests, list)


def test_an_unmocked_client_call_is_blocked_recorded_and_not_sent():
    blocked = _guard().blocked_requests
    client = SentiSenseClient("test-api-key", max_retries=0)
    with pytest.raises(RuntimeError, match="Tests may not reach the network"):
        client.get_stock_price("AAPL")
    assert blocked == ["https://app.sentisense.ai/api/v1/stocks/price?ticker=AAPL"]
    # Cleared here because this test makes the attempt on purpose; any other test that
    # leaves an entry behind fails at teardown.
    blocked.clear()
