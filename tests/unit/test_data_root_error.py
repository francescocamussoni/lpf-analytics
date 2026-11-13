"""FR-016 data errors: resolved path + cascade origin (T049).

``DataRootError`` replaces the old ``EnvironmentError`` for missing
configuration.  Every data-availability failure reports ``path`` and
``origin`` (``explicit`` / ``environment`` / ``default``).
"""

from __future__ import annotations

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader, DataRootError
from lpf.cli.app import exit_code_for, main
from lpf.core.config import DataRootOrigin

_ENV_VAR = "LPF_DATA_ROOT"


def test_data_root_error_is_file_not_found() -> None:
    err = DataRootError(
        "missing",
        path=Path("data"),
        origin=DataRootOrigin.default,
    )
    assert isinstance(err, FileNotFoundError)
    assert exit_code_for(err) == 1


def test_missing_root_reports_explicit_origin(tmp_path: Path) -> None:
    missing = tmp_path / "missing-explicit"
    lpf.analytics.configure(data_root=missing)

    with pytest.raises(DataRootError) as excinfo:
        DataLoader.get_instance().find_matches()

    err = excinfo.value
    assert err.origin is DataRootOrigin.explicit
    assert err.path == missing.resolve()
    assert str(missing.resolve()) in str(err)
    assert "origin: explicit" in str(err)


def test_missing_root_reports_environment_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "missing-env"
    monkeypatch.setenv(_ENV_VAR, str(missing))

    with pytest.raises(DataRootError) as excinfo:
        DataLoader.get_instance().find_matches()

    err = excinfo.value
    assert err.origin is DataRootOrigin.environment
    assert err.path == missing.resolve()
    assert "origin: environment" in str(err)


def test_missing_root_reports_default_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(_ENV_VAR, raising=False)

    with pytest.raises(DataRootError) as excinfo:
        DataLoader.get_instance().find_matches()

    err = excinfo.value
    assert err.origin is DataRootOrigin.default
    assert err.path == (tmp_path / "data").resolve()
    assert "origin: default" in str(err)


def test_unknown_equipo_includes_path_and_origin(
    fixture_data_root: Path,
) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)

    with pytest.raises(DataRootError, match="Unknown equipo") as excinfo:
        DataLoader.get_instance().load_events_with_rival("nonexistent-fc")

    err = excinfo.value
    assert err.origin is DataRootOrigin.explicit
    assert str(fixture_data_root.resolve()) in str(err)
    assert "origin: explicit" in str(err)


def test_unknown_torneo_includes_path_and_origin(
    fixture_data_root: Path,
) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)

    with pytest.raises(DataRootError, match="Unknown torneo") as excinfo:
        DataLoader.get_instance().require_torneo("nonexistent-torneo")

    err = excinfo.value
    assert err.origin is DataRootOrigin.explicit
    assert str(fixture_data_root.resolve()) in str(err)
    assert "origin: explicit" in str(err)


def test_no_data_for_known_equipo_in_missing_torneo(
    fixture_data_root: Path,
) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)

    with pytest.raises(DataRootError, match="No event data") as excinfo:
        DataLoader.get_instance().load_events_with_rival(
            "home-team", torneo="nonexistent-torneo", anio="2026"
        )

    message = str(excinfo.value)
    assert "home-team" in message
    assert "nonexistent-torneo" in message
    assert "origin: explicit" in message
    assert str(fixture_data_root.resolve()) in message


def test_public_api_missing_root_raises_data_root_error(tmp_path: Path) -> None:
    missing = tmp_path / "no-root"
    lpf.analytics.configure(data_root=missing)

    with pytest.raises(DataRootError) as excinfo:
        lpf.analytics.analyze_shots(equipo="home-team")

    assert type(excinfo.value) is DataRootError
    assert "origin: explicit" in str(excinfo.value)


def test_cli_empty_root_reports_origin_on_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty-data"
    empty.mkdir()
    (empty / "events").mkdir()

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(empty),
                "analyze",
                "radar",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ]
        )

    captured = capsys.readouterr()
    assert excinfo.value.code == 1
    assert "origin: explicit" in captured.err
    assert str(empty) in captured.err or empty.name in captured.err
