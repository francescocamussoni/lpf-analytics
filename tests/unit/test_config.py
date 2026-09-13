"""Unit tests for ``lpf.analytics.configure`` as a cascade shortcut (T024)."""

from __future__ import annotations

from pathlib import Path

import pytest

from lpf.analytics.config import configure, get_data_root_path
from lpf.core.config import DataRootOrigin, get_data_root, reset


def test_configure_with_explicit_path(tmp_path: Path) -> None:
    configure(data_root=tmp_path)
    resolution = get_data_root()
    assert resolution.origin == DataRootOrigin.explicit
    assert resolution.path == tmp_path.resolve()
    assert get_data_root_path() == tmp_path.resolve()


def test_configure_without_args_is_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LPF_DATA_ROOT", raising=False)
    reset()
    configure()
    assert get_data_root().origin == DataRootOrigin.default


def test_configure_does_not_require_existing_path(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    configure(data_root=missing)
    assert get_data_root().origin == DataRootOrigin.explicit
    assert get_data_root_path() == missing.resolve()
    assert not missing.exists()


def test_cascade_reads_env_without_configure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    reset()
    resolution = get_data_root()
    assert resolution.origin == DataRootOrigin.environment
    assert resolution.path == tmp_path.resolve()


def test_configure_overwrites_previous_root(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    configure(data_root=first)
    configure(data_root=second)
    assert get_data_root_path() == second.resolve()
