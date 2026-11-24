"""Every field the API docs list is declared on the matching type.

``tests/fixtures/documented_fields.json`` holds a copy of the field names in the docs'
response tables. This test fails when a documented field is not declared, when a declared
field is not documented (a typed field is a public promise, and an undocumented one is
usually a second name for a documented value), or when the list of known gaps below is out
of date. When the docs gain a field, update the fixture, then declare it.
"""

import json
from pathlib import Path

import pytest

from sentisense import (
    AnalystEarningsSurprise,
    AnalystEstimate,
    AnalystEstimates,
    EventCategory,
    EventCounts,
    EventCountsDay,
    HeadlineScore,
    HeadlineScoreCounts,
    HeadlineScoreLevel,
    HeadlineScores,
    HeadlineScoresDay,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "documented_fields.json").read_text(encoding="utf-8")
)

ESTIMATES = "GET /api/v1/analyst/{ticker}/estimates"
EVENT_COUNTS = "GET /api/v2/metrics/entity/{entityId}/event-counts"
HEADLINE_SCORES = "GET /api/v2/metrics/entity/{entityId}/headline-scores"

# The type each documented table is declared by.
TYPE_FOR_TABLE = {
    ESTIMATES: {
        "data": AnalystEstimates,
        "estimates[]": AnalystEstimate,
        "surprises[]": AnalystEarningsSurprise,
    },
    EVENT_COUNTS: {
        "data": EventCounts,
        "categories[]": EventCategory,
        "days[]": EventCountsDay,
    },
    HEADLINE_SCORES: {
        "data": HeadlineScores,
        "scores[]": HeadlineScore,
        "levels[]": HeadlineScoreLevel,
        "days[]": HeadlineScoresDay,
        "days[].scores.<key>": HeadlineScoreCounts,
    },
}

# Documented fields not declared yet. They are still readable: the client returns every
# key the API sends. Remove a name here when you declare it; the test fails until you do.
NOT_YET_DECLARED = {
    ESTIMATES: {
        "surprises[]": ["surpriseFlag"],
    },
}

CASES = [
    (endpoint["endpoint"], table, documented)
    for endpoint in FIXTURE["endpoints"]
    for table, documented in endpoint["tables"].items()
]


def test_the_fixture_lists_at_least_one_table():
    assert CASES


@pytest.mark.parametrize("endpoint,table,documented", CASES, ids=[f"{e} {t}" for e, t, _ in CASES])
def test_documented_fields_are_declared(endpoint, table, documented):
    declared_type = TYPE_FOR_TABLE.get(endpoint, {}).get(table)
    assert declared_type is not None, "map %s %s to its type in TYPE_FOR_TABLE" % (endpoint, table)
    declared = set(declared_type.__annotations__)
    gaps = NOT_YET_DECLARED.get(endpoint, {}).get(table, [])

    missing = [f for f in documented if f not in declared and f not in gaps]
    assert missing == [], "documented on %s %s but not declared on %s" % (
        endpoint, table, declared_type.__name__)

    undocumented = sorted(f for f in declared if f not in documented)
    assert undocumented == [], "declared on %s but not in the docs table" % declared_type.__name__

    now_declared = [f for f in gaps if f in declared]
    assert now_declared == [], "declared on %s: remove from NOT_YET_DECLARED" % declared_type.__name__

    not_documented = [f for f in gaps if f not in documented]
    assert not_documented == [], "NOT_YET_DECLARED lists fields the docs do not"


def test_every_known_gap_names_a_table_in_the_fixture():
    tables = {(e, t) for e, t, _ in CASES}
    for endpoint, by_table in NOT_YET_DECLARED.items():
        for table in by_table:
            assert (endpoint, table) in tables, "%s %s" % (endpoint, table)
