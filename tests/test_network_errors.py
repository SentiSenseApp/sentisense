"""Failures with no HTTP response: wrapped, explained, retried, and reported by ``health()``.

A request that never gets a response (DNS, refused or dropped connection, a proxy that
refuses the tunnel, TLS, a timeout) used to escape as a raw ``requests`` exception, so
``except SentiSenseError`` missed it, and it was never retried. It is now a
``NetworkError`` with the reason in its message, a short ``code``, and the original
exception as ``__cause__``.
"""

import errno
import socket
import types as _types
from unittest.mock import MagicMock

import pytest
import requests
from urllib3.exceptions import MaxRetryError, NewConnectionError
from urllib3.exceptions import ProxyError as Urllib3ProxyError

import sentisense.client as client_module
from sentisense import (
    AuthenticationError,
    HealthStatus,
    NetworkError,
    SentiSenseClient,
    SentiSenseError,
)

HEALTH_URL = "https://app.sentisense.ai/api/v1"


def _response(status, json_data=None, headers=None):
    resp = MagicMock()
    resp.status_code = status
    resp.ok = 200 <= status < 300
    resp.reason = "Reason"
    resp.headers = headers or {}
    resp.json.return_value = json_data if json_data is not None else {}
    return resp


def _client(outcomes, **kwargs):
    """A client whose session answers each call with the next outcome (a response or an exception)."""
    client = SentiSenseClient("test-api-key", **kwargs)
    pending = iter(outcomes)
    calls = []

    def send(url, **kw):
        calls.append(url)
        outcome = next(pending)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    client.session = _types.SimpleNamespace(get=send, post=send)
    client.calls = calls  # type: ignore[attr-defined]
    return client


def _refused():
    reason = NewConnectionError(
        None, "Failed to establish a new connection: [Errno 61] Connection refused"
    )
    reason.__cause__ = ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused")
    return requests.exceptions.ConnectionError(MaxRetryError(None, "/x", reason=reason))


def _reset():
    return requests.exceptions.ConnectionError(ConnectionResetError(errno.ECONNRESET, "Connection reset"))


def _dns_failure(code=socket.EAI_NONAME):
    detail = "Temporary failure in name resolution" if code == socket.EAI_AGAIN else "Name or service not known"
    reason = NewConnectionError(None, f"Failed to resolve 'no-such-host.invalid' ({detail})")
    reason.__cause__ = socket.gaierror(code, detail)
    return requests.exceptions.ConnectionError(MaxRetryError(None, "/x", reason=reason))


def _proxy_403(answer="403 Forbidden"):
    reason = Urllib3ProxyError(
        "Unable to connect to proxy", OSError(f"Tunnel connection failed: {answer}")
    )
    return requests.exceptions.ProxyError(MaxRetryError(None, "/x", reason=reason))


@pytest.fixture
def slept(monkeypatch):
    waits = []
    monkeypatch.setattr(client_module.time, "sleep", waits.append)
    return waits


class TestProxyAnswers:
    @pytest.mark.parametrize("answer", ["403 Forbidden", "407 Proxy Authentication Required"])
    def test_a_refusal_is_not_retried(self, slept, answer):
        client = _client([_proxy_403(answer)], max_retries=3)
        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()
        assert excinfo.value.code == "proxy_error"
        assert "gave up" not in str(excinfo.value)
        assert slept == []

    def test_a_proxy_server_error_is_retried(self, slept):
        client = _client([_proxy_403("502 Bad Gateway")] * 3, max_retries=2)
        with pytest.raises(NetworkError, match="gave up after 3 attempts"):
            client.get_market_status()
        assert len(slept) == 2


class TestWrapping:
    def test_a_refused_connection_is_a_sentisense_error_with_its_cause(self, slept):
        original = _refused()
        client = _client([original], max_retries=0)

        with pytest.raises(SentiSenseError) as excinfo:
            client.get_market_status()

        err = excinfo.value
        assert isinstance(err, NetworkError)
        assert err.__cause__ is original
        assert err.status_code is None
        assert err.code == "ECONNREFUSED"
        assert "Connection refused" in err.message
        assert "app.sentisense.ai" in err.message
        assert slept == []

    def test_a_dns_failure_is_named_enotfound(self, slept):
        client = _client([_dns_failure()], max_retries=0)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert excinfo.value.code == "ENOTFOUND"
        assert "Failed to resolve 'no-such-host.invalid'" in str(excinfo.value)

    def test_a_proxy_refusal_keeps_the_proxys_reason(self, slept):
        original = _proxy_403()
        client = _client([original], max_retries=0)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        err = excinfo.value
        assert err.code == "proxy_error"
        assert "Tunnel connection failed: 403 Forbidden" in err.message
        # The urllib3 pool and retry wrapping is stripped from the message.
        assert "Max retries exceeded" not in err.message
        assert err.__cause__ is original

    def test_a_timeout_is_named_timeout(self, slept):
        client = _client([requests.exceptions.ReadTimeout("Read timed out. (read timeout=30)")],
                         max_retries=0)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert excinfo.value.code == "timeout"
        assert excinfo.value.message.startswith("Timed out waiting for app.sentisense.ai")

    def test_a_tls_failure_is_named_ssl_error(self, slept):
        client = _client([requests.exceptions.SSLError("certificate verify failed")], max_retries=0)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert excinfo.value.code == "ssl_error"
        assert "certificate verify failed" in excinfo.value.message

    def test_an_unexplained_connection_error_still_gets_a_code_and_message(self, slept):
        client = _client([requests.exceptions.ConnectionError()], max_retries=0)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert excinfo.value.code == "network_error"
        assert excinfo.value.message.startswith("Could not reach app.sentisense.ai: ")

    def test_a_request_error_that_is_not_a_network_failure_propagates_unchanged(self, slept):
        original = requests.exceptions.InvalidHeader("Invalid leading whitespace in header value")
        client = _client([original])

        with pytest.raises(requests.exceptions.InvalidHeader) as excinfo:
            client.get_market_status()

        assert excinfo.value is original
        assert len(client.calls) == 1
        assert slept == []

    def test_handlers_written_for_raw_requests_errors_still_catch_it(self, slept):
        # Before this release these failures escaped as requests exceptions; code that
        # caught those keeps working.
        client = _client([_refused(), _proxy_403()], max_retries=0)

        with pytest.raises(requests.exceptions.ConnectionError):
            client.get_market_status()
        with pytest.raises(requests.exceptions.RequestException) as excinfo:
            client.get_market_status()
        assert isinstance(excinfo.value, NetworkError)

    def test_urllib3_object_repr_prefix_is_stripped_from_the_message(self, slept):
        # urllib3 2.x names the connection object, address and all, before its reason.
        reason = NewConnectionError(
            None,
            "Failed to establish a new connection: [Errno 61] Connection refused",
        )
        reason.args = (
            "<urllib3.connection.HTTPSConnection object at 0x10890bf10>: Failed to establish "
            "a new connection: [Errno 61] Connection refused",
        )
        client = _client(
            [requests.exceptions.ConnectionError(MaxRetryError(None, "/x", reason=reason))],
            max_retries=0,
        )

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert "object at 0x" not in excinfo.value.message
        assert excinfo.value.message == (
            "Could not reach app.sentisense.ai: Failed to establish a new connection: "
            "[Errno 61] Connection refused"
        )

    def test_the_original_request_stays_readable(self, slept):
        sent = requests.Request("GET", "https://app.sentisense.ai/api/v1/stocks/market-status").prepare()
        original = requests.exceptions.ConnectionError("refused", request=sent)
        client = _client([original], max_retries=0)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert excinfo.value.request is sent

    def test_an_os_level_connect_timeout_is_named_timeout(self, slept):
        reason = NewConnectionError(None, "Failed to establish a new connection: timed out")
        reason.__cause__ = TimeoutError(errno.ETIMEDOUT, "Operation timed out")
        client = _client(
            [requests.exceptions.ConnectionError(MaxRetryError(None, "/x", reason=reason))],
            max_retries=0,
        )

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert excinfo.value.code == "timeout"

    def test_windows_socket_error_names_match_the_documented_ones(self, slept, monkeypatch):
        monkeypatch.setitem(client_module.errno.errorcode, 99999, "WSAECONNREFUSED")
        reason = NewConnectionError(None, "Failed to establish a new connection")
        reason.__cause__ = OSError(99999, "No connection could be made")
        client = _client(
            [requests.exceptions.ConnectionError(MaxRetryError(None, "/x", reason=reason))],
            max_retries=0,
        )

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert excinfo.value.code == "ECONNREFUSED"

    def test_an_error_that_is_not_from_requests_is_left_alone(self, slept):
        client = _client([KeyError("not a request failure")])

        with pytest.raises(KeyError):
            client.get_market_status()


class TestRetries:
    def test_temporary_dns_failure_exhausts_retries_and_keeps_the_public_code(self, slept):
        failures = [_dns_failure(socket.EAI_AGAIN) for _ in range(4)]
        client = _client(failures)
        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert len(client.calls) == 4
        assert len(slept) == 3
        assert excinfo.value.code == "ENOTFOUND"
        assert excinfo.value.__cause__ is failures[-1]
        assert "gave up after 4 attempts" in excinfo.value.message

    def test_temporary_dns_failure_can_recover_on_the_last_retry(self, slept):
        client = _client([
            _dns_failure(socket.EAI_AGAIN),
            _dns_failure(socket.EAI_AGAIN),
            _response(200, {"status": "open"}),
        ], max_retries=2)

        assert client.get_market_status().status == "open"
        assert len(client.calls) == 3
        assert len(slept) == 2

    @pytest.mark.parametrize("failure,code", [(_refused, "ECONNREFUSED"), (_dns_failure, "ENOTFOUND")])
    def test_connection_setup_fails_without_backoff(self, slept, failure, code):
        original = failure()
        client = _client([original] * 4)
        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert len(client.calls) == 1
        assert slept == []
        assert excinfo.value.code == code
        assert excinfo.value.__cause__ is original
        assert "attempts" not in excinfo.value.message

    @pytest.mark.parametrize("cause,detail", [
        (ConnectionRefusedError("connect failed"), "Connection refused"),
        (socket.gaierror("getaddrinfo failed"), "DNS lookup failed"),
    ])
    def test_explains_a_short_socket_error(self, slept, cause, detail):
        client = _client([requests.exceptions.ConnectionError(cause)])
        with pytest.raises(NetworkError, match=detail):
            client.get_market_status()
        assert slept == []

    def test_a_dropped_connection_is_retried_with_backoff(self, slept):
        client = _client([_reset(), _response(200, {"status": "open"})], max_retries=3)

        assert client.get_market_status().status == "open"
        assert len(client.calls) == 2
        assert len(slept) == 1 and 1.0 <= slept[0] < 2.0

    def test_a_timeout_is_retried(self, slept):
        client = _client(
            [requests.exceptions.ConnectTimeout("timed out"), _response(200, {"status": "open"})],
            max_retries=1,
        )

        assert client.get_market_status().status == "open"
        assert len(client.calls) == 2

    def test_a_body_cut_off_mid_read_is_retried(self, slept):
        client = _client(
            [requests.exceptions.ChunkedEncodingError("Connection broken"),
             _response(200, {"status": "open"})],
            max_retries=1,
        )

        assert client.get_market_status().status == "open"

    def test_backoff_grows_and_the_last_failure_is_raised_with_the_attempt_count(self, slept):
        client = _client([_reset(), _reset(), _reset()], max_retries=2)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert len(client.calls) == 3
        assert len(slept) == 2
        assert 1.0 <= slept[0] < 2.0 and 2.0 <= slept[1] < 3.0
        assert "(gave up after 3 attempts)" in excinfo.value.message

    def test_max_retries_zero_fails_at_once(self, slept):
        client = _client([_reset()], max_retries=0)

        with pytest.raises(NetworkError) as excinfo:
            client.get_market_status()

        assert len(client.calls) == 1
        assert slept == []
        assert "attempts" not in excinfo.value.message

    def test_a_screener_run_is_retried_too(self, slept):
        client = _client([_reset(), _response(200, {"results": [], "matched": 0})],
                         max_retries=1)

        client._request("post", "/api/v1/screener/execute", json={})
        assert len(client.calls) == 2


class TestHealth:
    def test_a_configuration_error_is_reported_not_raised(self):
        client = _client([requests.exceptions.InvalidURL("Invalid URL 'x': No host supplied")])

        status = client.health()

        assert not status.ok and status.reachable is False
        assert isinstance(status.error, SentiSenseError)
        assert not isinstance(status.error, NetworkError)
        assert "No host supplied" in status.error.message

    def test_ok_when_the_api_answers_and_takes_the_key(self):
        client = _client([_response(200, {"status": "open"})])

        status = client.health()

        assert isinstance(status, HealthStatus)
        assert status.ok and status.reachable and status.key_valid is True
        assert status.status_code == 200
        assert status.error is None
        assert status.latency_ms >= 0
        assert client.calls == [HEALTH_URL]

    def test_a_refused_key_is_reachable_but_not_valid(self):
        client = _client([_response(401, {"error": "unauthorized", "message": "Invalid API key"})])

        status = client.health()

        assert not status.ok
        assert status.reachable is True
        assert status.key_valid is False
        assert status.status_code == 401
        assert isinstance(status.error, AuthenticationError)

    def test_no_response_reports_the_network_reason_without_raising(self):
        original = _proxy_403()
        client = _client([original])

        status = client.health()

        assert not status.ok
        assert status.reachable is False
        assert status.key_valid is None
        assert status.status_code is None
        assert isinstance(status.error, NetworkError)
        assert status.error.code == "proxy_error"
        assert status.error.__cause__ is original

    def test_a_server_error_says_nothing_about_the_key_and_is_not_retried(self, slept):
        client = _client([_response(503), _response(200)], max_retries=3)

        status = client.health()

        assert status.reachable is True
        assert status.key_valid is None
        assert status.status_code == 503
        assert len(client.calls) == 1
        assert slept == []

    def test_an_error_raised_before_sending_is_reported_not_raised(self):
        # A REQUESTS_CA_BUNDLE path that does not exist raises a plain OSError from requests.
        client = _client([OSError("Could not find a suitable TLS CA certificate bundle")])

        status = client.health()

        assert not status.ok and status.reachable is False and status.key_valid is None
        assert isinstance(status.error, SentiSenseError)
        assert "TLS CA certificate bundle" in status.error.message

    def test_a_2xx_that_is_not_the_apis_json_is_not_ok(self):
        page = _response(200)
        page.json.side_effect = ValueError("Expecting value")
        client = _client([page])

        status = client.health()

        assert not status.ok
        assert status.reachable is True and status.key_valid is None
        assert status.status_code == 200
        assert "not the API's JSON" in status.error.message

    def test_a_redirect_loop_got_responses_so_it_is_reachable(self):
        loop = requests.exceptions.TooManyRedirects("Exceeded 30 redirects.", response=_response(302))
        client = _client([loop])

        status = client.health()

        assert not status.ok and status.reachable is True and status.status_code == 302

    def test_a_rate_limited_key_is_reported_unknown_not_invalid(self):
        client = _client([_response(429, {"error": "rate_limit_exceeded"})])

        status = client.health()

        assert not status.ok and status.reachable
        assert status.key_valid is None
        assert status.error.code == "rate_limit_exceeded"
