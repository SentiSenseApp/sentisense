"""The test suite never reaches the network.

Every request this package sends goes through ``requests``' ``HTTPAdapter.send``. This
file replaces it for the whole test run with one that records the URL and raises, so a
test that forgets to mock the session fails instead of calling the live API. Tests that
patch ``client.session.get`` (or ``request``) never reach the adapter and are unaffected.

A blocked request also fails the test that made it at teardown, even if the test caught
the error. The record lives on the replacement function (``blocked_requests``), so it is
the same list however this file is imported.
"""

import pytest
import requests.adapters

NO_NETWORK_MARKER = "_sentisense_tests_no_network"


class NetworkBlocked(RuntimeError):
    """Raised when a test tries to send a real HTTP request."""


def _install_guard():
    current = requests.adapters.HTTPAdapter.send
    if getattr(current, NO_NETWORK_MARKER, False):
        return current

    def blocked_send(self, request, *args, **kwargs):
        url = str(request.url)[:120]
        blocked_send.blocked_requests.append(url)
        raise NetworkBlocked(
            "Tests may not reach the network (requested %s). Mock the client's session "
            "in this test." % url
        )

    blocked_send.blocked_requests = []
    setattr(blocked_send, NO_NETWORK_MARKER, True)
    requests.adapters.HTTPAdapter.send = blocked_send
    return blocked_send


_install_guard()


@pytest.fixture(autouse=True)
def _fail_on_blocked_request():
    blocked = _install_guard().blocked_requests
    blocked.clear()
    yield
    if blocked:
        urls = list(blocked)
        blocked.clear()
        pytest.fail("This test tried to reach the network: %s" % ", ".join(urls))
