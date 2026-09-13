"""Skip policy for integration tests that need a live data root (T055 / FR-021).

Fixture-backed cases always run.  Tests marked ``requires_real_data`` run only
when ``LPF_DATA_ROOT`` is set and that path contains at least one
``*.events.json``.  The default ``./data`` tree is ignored on purpose: a
developer machine with Liga Profesional files must not make CI-equivalent
runs (no env var) execute against a private corpus.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

_ENV_VAR = "LPF_DATA_ROOT"


def configured_real_data_root() -> Path | None:
    """Return the live data root if ``LPF_DATA_ROOT`` is set and has events."""
    raw = os.environ.get(_ENV_VAR, "").strip()
    if not raw:
        return None
    root = Path(raw).expanduser()
    events = root / "events"
    if not events.is_dir():
        return None
    if not any(events.rglob("*.events.json")):
        return None
    return root.resolve()


def pytest_runtest_setup(item: pytest.Item) -> None:
    if item.get_closest_marker("requires_real_data") is None:
        return
    if configured_real_data_root() is None:
        pytest.skip(
            f"{_ENV_VAR} is not set or does not contain events; "
            "fixture-backed tests still run"
        )


@pytest.fixture()
def real_data_root() -> Path:
    """Resolved ``LPF_DATA_ROOT`` for tests marked ``requires_real_data``."""
    root = configured_real_data_root()
    if root is None:
        pytest.skip(
            f"{_ENV_VAR} is not set or does not contain events; "
            "fixture-backed tests still run"
        )
    return root
