"""End-to-end data-root precedence on both domains (T046 / US3).

Flag ``--data-dir`` / ``configure()`` beats ``LPF_DATA_ROOT``, which beats
``./data``.  Scraping and analytics MUST resolve the same path and origin.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from lpf.cli.app import main
from lpf.core.config import DataRootOrigin, reset

_ENV_VAR = "LPF_DATA_ROOT"


def _seed(root: Path, fixture_data_root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fixture_data_root / "events", root / "events", dirs_exist_ok=True)
    shutil.copytree(fixture_data_root / "players", root / "players", dirs_exist_ok=True)
    models = fixture_data_root / "models"
    if models.is_dir():
        shutil.copytree(models, root / "models", dirs_exist_ok=True)
    return root


def _json_from_main(capsys: pytest.CaptureFixture[str], argv: list[str]) -> dict:
    with pytest.raises(SystemExit) as excinfo:
        main(argv)
    captured = capsys.readouterr()
    assert excinfo.value.code == 0, captured
    return json.loads(captured.out)


@pytest.fixture(autouse=True)
def _isolate_cascade(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    reset()
    monkeypatch.delenv(_ENV_VAR, raising=False)
    yield
    reset()


def test_domains_share_env_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = tmp_path / "shared-root"
    shared.mkdir()
    monkeypatch.setenv(_ENV_VAR, str(shared))

    from lpf.analytics.config import get_data_root_path
    from lpf.scraping.settings import build_settings

    settings = build_settings()
    analytics_path = get_data_root_path()
    assert settings.data_dir == analytics_path == shared.resolve()
    assert settings.data_root_origin == DataRootOrigin.environment


def test_domains_share_explicit_root_over_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_root = tmp_path / "from-env"
    flag_root = tmp_path / "from-flag"
    env_root.mkdir()
    flag_root.mkdir()
    monkeypatch.setenv(_ENV_VAR, str(env_root))

    from lpf.analytics.config import configure as analytics_configure
    from lpf.analytics.config import get_data_root_path
    from lpf.scraping.settings import build_settings

    analytics_configure(flag_root)
    settings = build_settings(data_dir=flag_root)
    assert settings.data_dir == get_data_root_path() == flag_root.resolve()
    assert settings.data_root_origin == DataRootOrigin.explicit


def test_cli_flag_beats_env_for_scrape_and_analyze(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_root = _seed(tmp_path / "env-data", fixture_data_root)
    flag_root = _seed(tmp_path / "flag-data", fixture_data_root)
    monkeypatch.setenv(_ENV_VAR, str(env_root))

    status = _json_from_main(
        capsys,
        ["--json", "--data-dir", str(flag_root), "scrape", "status"],
    )
    shots = _json_from_main(
        capsys,
        [
            "--json",
            "--data-dir",
            str(flag_root),
            "analyze",
            "shots",
            "--equipo",
            "home-team",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
        ],
    )
    expected = flag_root.resolve()
    for payload in (status, shots):
        assert payload["data_root"]["origin"] == "explicit"
        assert Path(payload["data_root"]["path"]) == expected


def test_cli_env_beats_default_for_scrape_and_analyze(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_root = _seed(tmp_path / "env-data", fixture_data_root)
    monkeypatch.setenv(_ENV_VAR, str(env_root))

    status = _json_from_main(capsys, ["--json", "scrape", "status"])
    shots = _json_from_main(
        capsys,
        [
            "--json",
            "analyze",
            "shots",
            "--equipo",
            "home-team",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
        ],
    )
    expected = env_root.resolve()
    for payload in (status, shots):
        assert payload["data_root"]["origin"] == "environment"
        assert Path(payload["data_root"]["path"]) == expected


def test_cli_default_is_cwd_data_for_scrape_and_analyze(
    tmp_path: Path,
    fixture_data_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    default_root = _seed(tmp_path / "data", fixture_data_root)

    status = _json_from_main(capsys, ["--json", "scrape", "status"])
    shots = _json_from_main(
        capsys,
        [
            "--json",
            "analyze",
            "shots",
            "--equipo",
            "home-team",
            "--anio",
            "2026",
            "--torneo",
            "apertura",
        ],
    )
    expected = default_root.resolve()
    for payload in (status, shots):
        assert payload["data_root"]["origin"] == "default"
        assert Path(payload["data_root"]["path"]) == expected
