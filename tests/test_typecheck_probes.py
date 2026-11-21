"""Type-checker probes: code a typed caller would write must pass mypy.

Each file in ``tests/typecheck/`` reads response keys the way a caller would, through the
exported types. A key the docs list but a ``TypedDict`` leaves out is a mypy error there,
even though nothing fails at runtime.

Needs mypy, which this repository does not depend on: run the suite with
``uv run --with pytest --with mypy pytest tests``. Without mypy these tests are skipped.
"""

from pathlib import Path

import pytest

mypy_api = pytest.importorskip(
    "mypy.api", reason="mypy not installed: uv run --with pytest --with mypy pytest tests"
)

TESTS = Path(__file__).resolve().parent
SRC = TESTS.parent / "src"
PROBES = sorted((TESTS / "typecheck").glob("*_probe.py"))


def test_there_are_probes():
    assert PROBES


@pytest.mark.parametrize("probe", PROBES, ids=[p.name for p in PROBES])
def test_probe_passes_mypy(probe, tmp_path, monkeypatch):
    # Resolve `sentisense` to this checkout's src/, never to an installed copy.
    monkeypatch.setenv("MYPYPATH", str(SRC))
    # Checked from a copy outside the repository: mypy names a file's module by walking up
    # through parent folders that hold an __init__.py, and a folder above a checkout can.
    copy = tmp_path / probe.name
    copy.write_text(probe.read_text(encoding="utf-8"), encoding="utf-8")
    stdout, stderr, status = mypy_api.run([
        str(copy),
        "--no-incremental",
        "--cache-dir", str(tmp_path / "mypy_cache"),
        "--no-error-summary",
        "--hide-error-context",
    ])
    assert status == 0, "mypy rejected %s:\n%s%s" % (probe.name, stdout, stderr)
