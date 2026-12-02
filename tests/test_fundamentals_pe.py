"""get_fundamentals_pe: the request it sends and the response shape its types declare.

The fixture keeps the live response's keys with synthetic values: a quarterly answer with
the two fiscal-year blocks, a weekly answer as a free key gets it for a ticker outside the
sample companies (no ``fy1`` or ``fy2`` key, points without period keys, no ``range``
because dates were sent), and a fund, which has no statements and answers with reasons
instead of figures.
"""

import json
import typing
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from sentisense import (
    FundamentalsPe,
    FundamentalsPeFiscalYear,
    FundamentalsPeForward,
    FundamentalsPeHistory,
    FundamentalsPePoint,
    FundamentalsPeTrailing,
    SentiSenseClient,
)

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "fundamentals_pe.json").read_text())
PATH = "/api/v1/stocks/fundamentals/pe"
PERIOD_KEYS = ("fiscalYear", "fiscalPeriod", "periodEndDate", "filingDate", "q4Derived")


def _call(payload, *args, **kwargs):
    client = SentiSenseClient("test-api-key")
    response = MagicMock(status_code=200, ok=True)
    response.json.return_value = payload
    with patch.object(client, "_get", return_value=response) as get:
        result = client.get_fundamentals_pe(*args, **kwargs)
    return result, get


class TestRequest:
    def test_defaults_send_only_the_ticker(self):
        _, get = _call(FIXTURES["quarterly"], "EXMP")
        get.assert_called_once_with(PATH, params={"ticker": "EXMP"})

    def test_interval_and_range_are_forwarded(self):
        _, get = _call(FIXTURES["quarterly"], "EXMP", interval="annual", range="10Y")
        get.assert_called_once_with(
            PATH, params={"ticker": "EXMP", "interval": "annual", "range": "10Y"}
        )

    def test_dates_are_sent_as_from_and_to(self):
        _, get = _call(
            FIXTURES["weekly_free_key"], "EXMPL", interval="weekly",
            from_date="2026-11-01", to_date="2026-11-28",
        )
        get.assert_called_once_with(
            PATH,
            params={"ticker": "EXMPL", "interval": "weekly", "from": "2026-11-01", "to": "2026-11-28"},
        )

    def test_one_date_alone_is_sent_alone(self):
        _, get = _call(FIXTURES["quarterly"], "EXMP", from_date="2026-06-01")
        get.assert_called_once_with(PATH, params={"ticker": "EXMP", "from": "2026-06-01"})


class TestResponse:
    def test_returns_the_response_as_received(self):
        result, _ = _call(FIXTURES["quarterly"], "EXMP")
        assert result == FIXTURES["quarterly"]

    def test_fiscal_years_are_read_with_get_on_a_free_key(self):
        result, _ = _call(FIXTURES["weekly_free_key"], "EXMPL")
        forward = result["forward"]
        assert "fy1" not in forward and "fy2" not in forward
        assert forward.get("fy1") is None
        assert result["trailing"]["notMeaningful"] is True
        assert result["trailing"]["peRatio"] is None

    def test_weekly_points_carry_no_period_keys(self):
        result, _ = _call(FIXTURES["weekly_free_key"], "EXMPL")
        assert result["history"]["range"] is None
        for point in result["history"]["points"]:
            for key in PERIOD_KEYS:
                assert key not in point

    def test_a_fund_answers_with_reasons_not_an_error(self):
        result, _ = _call(FIXTURES["fund"], "EXMPF")
        assert result["trailing"]["unavailableReason"] == "NO_STATEMENTS"
        assert result["forward"]["unavailableReason"] == "NO_ESTIMATES"
        assert result["history"]["points"] == []
        assert result["history"]["firstDate"] is None


# Every key in a fixture is declared on the type that describes its block, and every
# declared key appears in some fixture, so the types and the fixture cannot drift apart.
BLOCK_TYPES = {
    "": FundamentalsPe,
    "trailing": FundamentalsPeTrailing,
    "forward": FundamentalsPeForward,
    "forward.fy1": FundamentalsPeFiscalYear,
    "forward.fy2": FundamentalsPeFiscalYear,
    "history": FundamentalsPeHistory,
    "history.points[]": FundamentalsPePoint,
}


def _blocks(payload):
    yield "", payload
    for name in ("trailing", "forward", "history"):
        yield name, payload[name]
    for name in ("fy1", "fy2"):
        if payload["forward"].get(name) is not None:
            yield "forward." + name, payload["forward"][name]
    for point in payload["history"]["points"]:
        yield "history.points[]", point


@pytest.mark.parametrize("case", sorted(FIXTURES))
def test_every_fixture_key_is_declared(case):
    for block, value in _blocks(FIXTURES[case]):
        declared = typing.get_type_hints(BLOCK_TYPES[block])
        undeclared = sorted(set(value) - set(declared))
        assert undeclared == [], "%s %s: %s" % (case, block or "top level", undeclared)


def test_every_declared_key_is_in_a_fixture():
    seen = {block: set() for block in BLOCK_TYPES}
    for payload in FIXTURES.values():
        for block, value in _blocks(payload):
            seen[block].update(value)
    for block, tp in BLOCK_TYPES.items():
        missing = sorted(set(typing.get_type_hints(tp)) - seen[block])
        assert missing == [], "%s declares keys no fixture shows: %s" % (tp.__name__, missing)


def test_plan_dependent_and_nullable_keys_are_typed_optional():
    forward = typing.get_type_hints(FundamentalsPeForward)
    for name in ("fy1", "fy2", "epsNTM", "peRatio", "unavailableReason"):
        assert type(None) in typing.get_args(forward[name]), name
    trailing = typing.get_type_hints(FundamentalsPeTrailing)
    for name in ("priceAsOf", "epsTTM", "peRatio", "periodEndDate", "unavailableReason"):
        assert type(None) in typing.get_args(trailing[name]), name
    # TypedDicts here are total=False: no key is promised, so a free key's missing fy1
    # and fy2 cannot break a type-checked caller.
    for tp in BLOCK_TYPES.values():
        assert tp.__total__ is False, tp.__name__
