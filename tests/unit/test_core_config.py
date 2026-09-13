"""Tests for the data-root cascade in ``lpf.core.config``.

Covers FR-013, research.md R6 and the "explicit > environment > default"
precedence rule documented in data-model.md §DataRootOrigin.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from lpf.core.config import (
    DataRootOrigin,
    DataRootResolution,
    configure,
    get_data_root,
    reset,
    resolve_data_root,
)

_ENV_VAR = "LPF_DATA_ROOT"


@pytest.fixture(autouse=True)
def _clean_config(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Ensure each test starts with a clean cascade state.

    Resets the module-level explicit override and removes LPF_DATA_ROOT
    from the environment so tests are fully isolated (research.md R9).
    """
    reset()
    monkeypatch.delenv(_ENV_VAR, raising=False)
    yield
    reset()


# ---------------------------------------------------------------------------
# Level 3 – default
# ---------------------------------------------------------------------------

class TestDefaultLevel:
    def test_origin_is_default_when_no_explicit_and_no_env(self) -> None:
        r = resolve_data_root()
        assert r.origin == DataRootOrigin.default

    def test_default_path_ends_with_data(self) -> None:
        r = resolve_data_root()
        assert r.path.name == "data"

    def test_path_is_absolute(self) -> None:
        r = resolve_data_root()
        assert r.path.is_absolute()

    def test_get_data_root_returns_default(self) -> None:
        r = get_data_root()
        assert r.origin == DataRootOrigin.default

    def test_resolution_does_not_check_existence(self, tmp_path: Path) -> None:
        """Resolving a non-existent path must NOT raise (research.md R6)."""
        r = resolve_data_root(explicit=str(tmp_path / "does-not-exist"))
        assert r.origin == DataRootOrigin.explicit
        assert not r.path.exists()  # confirmed non-existent, yet no exception


# ---------------------------------------------------------------------------
# Level 2 – environment variable
# ---------------------------------------------------------------------------

class TestEnvironmentLevel:
    def test_env_var_wins_over_default(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        env_root = str(tmp_path / "env-root")
        monkeypatch.setenv(_ENV_VAR, env_root)
        r = resolve_data_root()
        assert r.origin == DataRootOrigin.environment
        assert r.path == Path(env_root).resolve()

    def test_env_path_is_absolute(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv(_ENV_VAR, str(tmp_path / "env-root"))
        r = resolve_data_root()
        assert r.path.is_absolute()

    def test_env_var_does_not_need_to_exist(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Environment-level path existence is NOT validated (research.md R6)."""
        monkeypatch.setenv(_ENV_VAR, "/nonexistent/path/from/env")
        r = resolve_data_root()
        assert r.origin == DataRootOrigin.environment


# ---------------------------------------------------------------------------
# Level 1 – explicit argument
# ---------------------------------------------------------------------------

class TestExplicitArgumentLevel:
    def test_explicit_arg_wins_over_env_and_default(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv(_ENV_VAR, str(tmp_path / "env-root"))
        explicit_root = tmp_path / "explicit-root"
        r = resolve_data_root(explicit=explicit_root)
        assert r.origin == DataRootOrigin.explicit
        assert r.path == explicit_root.resolve()

    def test_explicit_arg_accepts_string(self, tmp_path: Path) -> None:
        r = resolve_data_root(explicit=str(tmp_path / "my-data"))
        assert r.origin == DataRootOrigin.explicit

    def test_explicit_arg_accepts_path_object(self, tmp_path: Path) -> None:
        r = resolve_data_root(explicit=tmp_path / "my-data")
        assert r.origin == DataRootOrigin.explicit

    def test_explicit_arg_path_is_absolute(self, tmp_path: Path) -> None:
        r = resolve_data_root(explicit=tmp_path / "my-data")
        assert r.path.is_absolute()


# ---------------------------------------------------------------------------
# Level 1 – configure() module-level explicit
# ---------------------------------------------------------------------------

class TestConfigureFunction:
    def test_configure_sets_explicit_level(self, tmp_path: Path) -> None:
        configure(tmp_path / "configured")
        r = get_data_root()
        assert r.origin == DataRootOrigin.explicit
        assert r.path == (tmp_path / "configured").resolve()

    def test_configure_wins_over_env(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv(_ENV_VAR, str(tmp_path / "env-root"))
        configure(tmp_path / "configured")
        r = get_data_root()
        assert r.origin == DataRootOrigin.explicit

    def test_explicit_arg_wins_over_configure(self, tmp_path: Path) -> None:
        """A per-call explicit argument overrides the module-level setting."""
        configure(tmp_path / "configured")
        r = resolve_data_root(explicit=tmp_path / "per-call")
        assert r.path == (tmp_path / "per-call").resolve()

    def test_configure_accepts_string(self, tmp_path: Path) -> None:
        configure(str(tmp_path / "configured"))
        r = get_data_root()
        assert r.origin == DataRootOrigin.explicit

    def test_configure_does_not_validate_existence(self) -> None:
        """Non-existent path must not raise (research.md R6)."""
        configure("/totally/nonexistent/path")
        r = get_data_root()
        assert r.origin == DataRootOrigin.explicit


# ---------------------------------------------------------------------------
# reset()
# ---------------------------------------------------------------------------

class TestReset:
    def test_reset_clears_configure(self, tmp_path: Path) -> None:
        configure(tmp_path / "configured")
        reset()
        r = get_data_root()
        assert r.origin == DataRootOrigin.default

    def test_reset_is_idempotent(self) -> None:
        reset()
        reset()
        r = get_data_root()
        assert r.origin == DataRootOrigin.default


# ---------------------------------------------------------------------------
# DataRootResolution contract
# ---------------------------------------------------------------------------

class TestDataRootResolution:
    def test_path_always_absolute(self) -> None:
        r = DataRootResolution(Path("relative/path"), DataRootOrigin.default)
        assert r.path.is_absolute()

    def test_frozen(self) -> None:
        r = DataRootResolution(Path("/tmp/x"), DataRootOrigin.default)
        with pytest.raises((AttributeError, TypeError)):
            r.path = Path("/tmp/y")  # type: ignore[misc]

    def test_origin_values(self) -> None:
        assert DataRootOrigin.explicit.value    == "explicit"
        assert DataRootOrigin.environment.value == "environment"
        assert DataRootOrigin.default.value     == "default"
