"""Gate: every public client method declares the shape it returns.

A return annotation of ``Dict[str, Any]``, ``Any``, a bare ``dict`` or a generic left
unparameterized tells a type checker nothing about the keys a caller reads, so a misspelt
key or a changed shape passes silently. Every public method of ``SentiSenseClient`` names
what it returns instead: a model, a ``TypedDict``, or a container of them. The scan walks
the annotation itself (lists, dicts, unions, ``PreviewResult[...]``), not the fields of the
types it names.

The second half checks that the types bite: a type checker must reject a misspelt key on a
typed return, which it would accept on ``Dict[str, Any]``. That part needs mypy, which this
repository does not depend on: run ``uv run --with pytest --with mypy pytest tests``.
"""

import inspect
import typing
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, TypeVar

import pytest

from sentisense import ChartDataPoint, PreviewResult, SentiSenseClient, StockPrice

# Methods allowed to keep an untyped return, each with a one-line reason. An entry that is
# typed, or no longer a public method, fails the gate, so the list cannot outlive its reason.
ALLOWLIST: Dict[str, str] = {
    "get_stock_metrics_breakdown": (
        "the API docs list no response fields for the breakdown, so a type would invent them"
    ),
}

_MISSING = object()


def _public_methods() -> List[str]:
    return sorted(
        name
        for name, member in inspect.getmembers(SentiSenseClient, inspect.isfunction)
        if not name.startswith("_")
    )


def untyped_parts(tp: Any) -> List[str]:
    """Every part of the annotation ``tp`` that leaves the returned shape unknown."""
    if tp is _MISSING:
        return ["no return annotation"]
    if tp is Any:
        return ["Any"]
    if tp in (dict, list, object):
        return ["bare %s" % tp.__name__]
    if isinstance(tp, TypeVar):
        return ["type variable %s" % tp.__name__]
    origin = typing.get_origin(tp)
    if origin is None:
        if inspect.isclass(tp) and getattr(tp, "__parameters__", ()):
            return ["%s without a type parameter" % tp.__name__]
        return []
    if origin is typing.Literal:
        return []
    args = typing.get_args(tp)
    if not args or all(isinstance(arg, TypeVar) for arg in args):
        return ["%r without a type parameter" % tp]
    found: List[str] = []
    for arg in args:
        found.extend(untyped_parts(arg))
    return found


def _offenders() -> Dict[str, List[str]]:
    found = {}
    for name in _public_methods():
        annotation = getattr(SentiSenseClient, name).__annotations__.get("return", _MISSING)
        parts = untyped_parts(annotation)
        if parts:
            found[name] = parts
    return found


def test_the_gate_sees_the_client():
    assert len(_public_methods()) > 100, "method enumeration broke; the gate is not running"


def test_every_public_method_names_its_return_shape():
    offenders = {name: parts for name, parts in _offenders().items() if name not in ALLOWLIST}
    assert not offenders, (
        "Public methods whose return annotation leaves the shape unknown. Declare a TypedDict "
        "or model for the wire shape (field names from the API docs) and annotate with it:\n%s"
        % "\n".join("  %s: %s" % (name, ", ".join(parts)) for name, parts in offenders.items())
    )


def test_every_allowlist_entry_is_still_needed():
    offenders = _offenders()
    stale = sorted(name for name in ALLOWLIST if name not in offenders)
    assert not stale, "ALLOWLIST entries that are typed or gone; remove them: %s" % stale


class TestTheScannerBites:
    """The scan itself, on known annotations, so a slip in it cannot pass quietly."""

    @pytest.mark.parametrize(
        "annotation",
        [
            Any,
            dict,
            Dict,
            Dict[str, Any],
            List[Dict[str, Any]],
            Dict[str, Dict[str, Any]],
            PreviewResult,
            PreviewResult[Any],
            PreviewResult[Dict[str, Any]],
            PreviewResult[List[Dict[str, Any]]],
            typing.Optional[Dict[str, Any]],
            Mapping[str, Any],
            Sequence[Any],
            _MISSING,
        ],
        ids=repr,
    )
    def test_flags_an_untyped_annotation(self, annotation):
        assert untyped_parts(annotation)

    @pytest.mark.parametrize(
        "annotation",
        [
            StockPrice,
            List[StockPrice],
            List[ChartDataPoint],
            Dict[str, StockPrice],
            PreviewResult[List[StockPrice]],
            typing.Optional[str],
            typing.Literal["a", "b"],
            type(None),
        ],
        ids=repr,
    )
    def test_passes_a_typed_annotation(self, annotation):
        assert untyped_parts(annotation) == []


# ── The types bite under a type checker ──────────────────────

# Each line reads a key no response declares, or passes a value the API rejects. On a
# ``Dict[str, Any]`` return a type checker accepts every one; on the typed returns each must
# be an error. One expected error per line.
MISTAKES = """\
from sentisense import SentiSenseClient

def mistakes(client: SentiSenseClient) -> None:
    client.get_stock_profile("AAPL")["companyNmae"]
    client.get_stock_descriptions(["AAPL"])["AAPL"]["sectr"]
    client.get_stock_sentiment("AAPL").data["sentisenseScor"]
    client.get_stock_entities("AAPL")[0]["slug"]
    client.get_stock_ai_summary("AAPL")["section"]
    client.get_stock_chart("AAPL")[0]["closePrice"]
    client.get_fundamentals("AAPL")["revenues"]
    client.get_current_fundamentals("AAPL")["peRatio"]
    client.get_fundamentals_history("AAPL")["period"]
    client.get_historical_revenue("AAPL")["dataPoint"]
    client.get_short_interest("AAPL")["points"]
    client.get_float("AAPL")["float"]
    client.get_short_volume("AAPL")["points"]
    client.get_activist_positions("2025-12-31").data[0]["entityName"]
    client.get_institution_detail("Berkshire-Hathaway").data["holding"]
    client.list_institutions()["institution"]
    client.get_politician_directory()["member"]
    client.get_analyst_consensus("AAPL").data["targetAverage"]
    client.get_analyst_consensus_history("AAPL").data["rows"]
    client.get_analyst_called_it("AAPL").data["move"]
    client.get_analyst_actions("AAPL").data[0]["action"]
    client.get_analyst_estimates("AAPL").data["estimate"]
    client.get_analyst_market_activity().data[0]["grade"]
    client.get_analyst_coverage("AAPL").data["firms"]
    client.get_analyst_profile("dan-ives").data["firm"]
    client.get_analyst_calls("dan-ives").data[0]["target"]
    client.get_popular_entities()[0]["slug"]
    client.get_popular_kb_entities()[0]["slug"]
    client.get_market_mood()["score"]
    client.get_story_detail("c1")["body"]
    client.get_metrics("AAPL")[0]["metricValues"]
    client.get_metrics_distribution("AAPL")["shares"]
    client.get_earnings_calendar(week="tomorrow")
    client.get_earnings_calendar(time="after_hours")
    client.list_institutions(sort="aum")
    client.get_documents_by_source("news", sort="newest")
"""


def test_a_misspelt_key_is_a_type_error(tmp_path, monkeypatch):
    mypy_api = pytest.importorskip(
        "mypy.api", reason="mypy not installed: uv run --with pytest --with mypy pytest tests"
    )
    monkeypatch.setenv("MYPYPATH", str(Path(__file__).resolve().parent.parent / "src"))
    snippet = tmp_path / "mistakes.py"
    snippet.write_text(MISTAKES, encoding="utf-8")
    stdout, stderr, _ = mypy_api.run([
        str(snippet),
        "--no-incremental",
        "--cache-dir", str(tmp_path / "mypy_cache"),
        "--no-error-summary",
        "--hide-error-context",
    ])
    first = MISTAKES.splitlines().index("def mistakes(client: SentiSenseClient) -> None:") + 2
    expected = set(range(first, len(MISTAKES.splitlines()) + 1))
    flagged = {
        int(line.split(":")[1])
        for line in stdout.splitlines()
        if line.startswith(str(snippet)) and ": error:" in line
    }
    missed = sorted(expected - flagged)
    assert not missed, "mypy accepted these lines, so their return is not typed:\n%s\n%s%s" % (
        "\n".join(MISTAKES.splitlines()[n - 1] for n in missed), stdout, stderr
    )
