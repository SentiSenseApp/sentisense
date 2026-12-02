"""Fields the live API sends as null are typed Optional.

Each field below was seen null in live responses while the release was checked (a story
with no reliability scores has no primary publisher, a fund has no share-of-voice reading,
and so on). Typing them as plain values would let a type checker accept code that fails
on the first null.
"""

import typing

import pytest

from sentisense import (
    AnalystConsensus,
    AnalystConsensusHistoryPoint,
    MetricDistribution,
    SentimentSourceTone,
    StockSentiment,
    StoryDetail,
    StoryRelatedEntity,
)

NULLABLE = [
    (StoryDetail, "primaryCategory"),
    (StoryDetail, "primaryPublisher"),
    (StoryRelatedEntity, "frequency"),
    (StockSentiment, "socialDominance"),
    (MetricDistribution, "dimensionDisplayName"),
    (MetricDistribution, "granularity"),
]


@pytest.mark.parametrize("tp, field", NULLABLE, ids=lambda x: getattr(x, "__name__", x))
def test_field_is_optional(tp, field):
    hint = typing.get_type_hints(tp)[field]
    assert type(None) in typing.get_args(hint), "%s.%s should be Optional" % (tp.__name__, field)


def test_mention_share_is_a_float():
    # The API sends the whole-number percent as a JSON number like 70.0.
    assert typing.get_type_hints(SentimentSourceTone)["mentionShare"] is float


def test_consensus_times_are_typed_once():
    # The response carries each moment twice, as an ISO string and in epoch seconds; the
    # typed model declares the epoch-seconds name only.
    assert "updatedAt" not in typing.get_type_hints(AnalystConsensus)
    assert "updatedAtEpoch" in typing.get_type_hints(AnalystConsensus)
    assert "observedAt" not in typing.get_type_hints(AnalystConsensusHistoryPoint)
    assert "observedAtEpoch" in typing.get_type_hints(AnalystConsensusHistoryPoint)
