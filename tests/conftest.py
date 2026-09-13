"""Shared pytest configuration for the unified ``lpf`` test suite.

Responsibilities
----------------
1. Force matplotlib to use the non-interactive ``Agg`` backend before any
   test imports it, preventing figure display attempts in headless CI
   (research.md R9, FR-020).

2. Provide a ``data_root`` fixture that gives each test an isolated,
   temporary data directory.

3. Provide an ``autouse`` fixture that resets the analytics singletons
   (``DataLoader``, ``PlayerRegistry``, ``TeamRegistry``) between tests
   so that state from one test does not leak into the next (research.md R9).
   The fixture is tolerant of ``ImportError``; before the analytics domain
   is migrated (T022) the singletons simply don't exist and the fixture
   becomes a no-op.

4. Provide a ``reset_core_config`` autouse fixture that clears the
   module-level explicit override in ``lpf.core.config`` between tests,
   mirroring the per-test isolation already used in test_core_config.py.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

_TESTS_ROOT = Path(__file__).resolve().parent
_FIXTURES_ROOT = _TESTS_ROOT / "fixtures"
_EVENTS_FIXTURE = (
    _FIXTURES_ROOT
    / "events"
    / "test-torneo"
    / "home-team"
    / "away-team"
    / "2026-01-01"
    / "test_match_001.events.json"
)
_PLAYERS_FIXTURE = _FIXTURES_ROOT / "players" / "players_2026.json"

# ---------------------------------------------------------------------------
# 1. Matplotlib backend — must be set BEFORE matplotlib.pyplot is imported
# ---------------------------------------------------------------------------

try:
    import matplotlib
    matplotlib.use("Agg")
except ImportError:
    # matplotlib not installed (analytics extra absent) — skip silently
    pass


# ---------------------------------------------------------------------------
# 2. Test data-root fixture
# ---------------------------------------------------------------------------

@pytest.fixture()
def data_root(tmp_path: Path) -> Path:
    """Return an isolated, empty data root directory for the current test.

    Creates the canonical sub-directories so that consumers don't need to
    worry about ``mkdir`` in simple tests.

    Yields
    ------
    Path
        ``tmp_path / "data"`` — an empty data root.
    """
    root = tmp_path / "data"
    root.mkdir()
    (root / "events").mkdir()
    (root / "raw").mkdir()
    (root / "players").mkdir()
    (root / "logs").mkdir()
    (root / "reports").mkdir()
    return root


@pytest.fixture()
def fixture_data_root() -> Path:
    """Return ``tests/fixtures/``, which is itself a valid data root."""
    return _FIXTURES_ROOT


@pytest.fixture()
def sample_events_file() -> Path:
    """Return the path to the minimal fixture event JSON file."""
    return _EVENTS_FIXTURE


@pytest.fixture()
def sample_players_file() -> Path:
    """Return the path to the minimal fixture players JSONP file."""
    return _PLAYERS_FIXTURE


# ---------------------------------------------------------------------------
# 3. Analytics singleton reset (autouse)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _reset_analytics_singletons() -> Iterator[None]:
    """Reset analytics domain singletons before each test.

    Clears ``DataLoader``, ``PlayerRegistry`` and ``TeamRegistry``
    class-level ``_instance`` pointers so tests always start from a clean
    state.  A new ``DataLoader`` instance also gets an empty event cache on
    first access.

    The fixture is silent when the analytics domain hasn't been migrated yet
    (``ImportError`` is swallowed).
    """
    yield

    # Post-test teardown — reset every singleton that might have been created
    try:
        from lpf.analytics.data.loader import DataLoader
        DataLoader._instance = None
    except ImportError:
        pass

    try:
        from lpf.analytics.data.player_registry import PlayerRegistry
        PlayerRegistry._instance = None
    except ImportError:
        pass

    try:
        from lpf.analytics.data.team_registry import TeamRegistry
        TeamRegistry._instance = None
    except ImportError:
        pass


# ---------------------------------------------------------------------------
# 4. lpf.core.config reset (autouse)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _reset_core_config() -> Iterator[None]:
    """Clear the module-level explicit data-root override between tests."""
    from lpf.core.config import reset
    reset()
    yield
    reset()
