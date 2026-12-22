"""SentiSense API exceptions."""

from typing import Optional

import requests


class SentiSenseError(Exception):
    """Base exception for all SentiSense SDK errors.

    ``code`` is the API's machine-readable error code (the ``error`` field of the response
    body, for example ``"quota_exceeded"``), or ``None`` when the response carried none.
    """

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response: Optional[requests.Response] = None,
        code: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.response = response
        self.code = code


class AuthenticationError(SentiSenseError):
    """Raised on 401 or 403 responses (invalid or missing API key)."""


class NotFoundError(SentiSenseError):
    """Raised on 404 responses."""


class DeepHistoryUnavailable(SentiSenseError):
    """Raised when a deep chart range is still being assembled.

    The API answers ``202`` for ``10Y`` and ``MAX`` the first time a rarely-requested
    stock is asked for, while its history is built. It deliberately does not substitute
    a shorter range, so a successful response always carries the timeframe you asked
    for. Retry after a few seconds.
    """


class RateLimitError(SentiSenseError):
    """Raised on 429 responses. Check ``code`` to tell the two apart:

    - ``"rate_limit_exceeded"``: the per-minute limit. The client retries it after
      ``Retry-After`` before raising, so you see this only once retries are used up.
    - ``"quota_exceeded"``: the monthly allowance is used up. It is raised on the first
      response without retrying, and ``message`` says when the allowance resets.
    """

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response: Optional[requests.Response] = None,
        retry_after: Optional[int] = None,
        code: Optional[str] = None,
    ):
        super().__init__(message, status_code, response, code=code)
        self.retry_after = retry_after


class TemporarilyUnavailable(SentiSenseError):
    """Raised when the server is briefly out of upstream capacity.

    The API answers ``503`` with a ``Retry-After`` header saying when it expects to be
    ready. The client honours that header automatically, so you normally never see this;
    it is raised only when the requested wait is longer than the client is willing to
    sleep for. ``retry_after`` carries the server's figure in seconds, so a batch job can
    keep the results it already has and resume later rather than retrying into a server
    that has told you it is not ready.
    """

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response: Optional[requests.Response] = None,
        retry_after: Optional[float] = None,
    ):
        super().__init__(message, status_code, response)
        self.retry_after = retry_after


class APIError(SentiSenseError):
    """Raised on other non-2xx responses."""


class NetworkError(SentiSenseError, requests.exceptions.ConnectionError):
    """Raised when a request got no HTTP response at all.

    Refused connections and unknown hosts (``EAI_NONAME``) fail immediately. The client
    retries temporary DNS failures (``EAI_AGAIN``) up to ``max_retries`` times with backoff.
    Both DNS failures carry ``code == "ENOTFOUND"``. A proxy that answers with a refusal
    (403, 407) also fails immediately. Dropped connections, other proxy failures, TLS
    failures and timeouts use the configured retry limit.

    ``status_code`` is ``None``, because no response arrived. ``code`` names the failure:
    ``"timeout"`` when no response arrived within ``timeout``, ``"proxy_error"`` when a proxy
    refused or could not open the connection, ``"ssl_error"`` for a TLS failure, the system
    error name when there is one (``"ENOTFOUND"`` for a DNS failure, ``"ECONNREFUSED"``,
    ``"ECONNRESET"``), and ``"network_error"`` otherwise. ``message`` carries the underlying
    reason, and the original ``requests`` exception is kept as ``__cause__``.

    It is also a ``requests.exceptions.ConnectionError``, so a handler written for the raw
    ``requests`` errors this client used to let through (``except requests.ConnectionError``
    or ``except requests.RequestException``) still catches it. A timeout used to arrive as
    ``requests.exceptions.Timeout``; catch ``NetworkError`` and check ``code == "timeout"``.
    """


def _raise_for_status(response: requests.Response) -> None:
    """Raise a typed SentiSenseError for non-2xx responses."""
    if response.ok:
        return

    code: Optional[str] = None
    try:
        body = response.json()
        message = body.get("message") or body.get("error") or response.reason
        if isinstance(body.get("error"), str):
            code = body["error"]
    except (ValueError, KeyError, AttributeError):
        message = response.reason or f"HTTP {response.status_code}"

    status = response.status_code
    kwargs = dict(message=message, status_code=status, response=response, code=code)

    if status in (401, 403):
        raise AuthenticationError(**kwargs)
    elif status == 404:
        raise NotFoundError(**kwargs)
    elif status == 429:
        ra_header = response.headers.get("Retry-After")
        retry_after: Optional[int] = None
        if ra_header:
            try:
                retry_after = int(ra_header)
            except ValueError:
                pass
        raise RateLimitError(**kwargs, retry_after=retry_after)
    else:
        raise APIError(**kwargs)
