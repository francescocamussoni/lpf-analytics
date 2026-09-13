"""Unit tests for ``lpf analyze`` visualization and xg-fit commands (T039–T040)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from lpf.cli.app import main

_ANALYTICS_CLI = Path(__file__).resolve().parents[2] / "src" / "lpf" / "cli" / "analytics.py"


def test_analytics_cli_does_not_import_domain_at_module_level() -> None:
    tree = ast.parse(_ANALYTICS_CLI.read_text(encoding="utf-8"))
    violations: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "lpf.analytics" or alias.name.startswith(
                    "lpf.analytics."
                ):
                    violations.append(f"{node.lineno}: import {alias.name}")
        elif (
            isinstance(node, ast.ImportFrom)
            and node.module
            and (
                node.module == "lpf.analytics" or node.module.startswith("lpf.analytics.")
            )
        ):
            violations.append(f"{node.lineno}: from {node.module} import …")
    assert not violations, "lpf.analytics imported at module level:\n" + "\n".join(
        violations
    )


def test_analyze_shots_json_on_fixtures(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "shots",
                "--equipo",
                "home-team",
                "--torneo",
                "test-torneo",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze shots"
    assert payload["status"] == "ok"
    assert payload["selectors"]["equipo"] == "home-team"
    assert payload["selectors"]["torneo"] == "test-torneo"
    assert payload["result"]["scope"] == "tournament"
    assert "total_shots" in payload["result"]
    assert "coverage" not in payload["result"]
    assert payload["coverage"] == {
        "complete": 2,
        "partial": 0,
        "missing": 0,
        "unknown": 0,
        "total": 2,
    }
    assert payload["coverage"]["total"] == (
        payload["coverage"]["complete"]
        + payload["coverage"]["partial"]
        + payload["coverage"]["missing"]
        + payload["coverage"]["unknown"]
    )
    assert "output_path" not in payload


def test_analyze_passes_json_on_fixtures(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "passes",
                "--equipo",
                "home-team",
                "--partido",
                "test_match_001",
                "--torneo",
                "test-torneo",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze passes"
    assert payload["result"]["total_passes"] == 2
    assert payload["coverage"]["total"] == 1
    assert payload["coverage"]["complete"] == 1


def test_analyze_passes_without_partido_exits_nonzero() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "passes", "--equipo", "home-team"])
    assert excinfo.value.code not in (0, 4)


def test_analyze_network_json_on_fixtures(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "network",
                "--equipo",
                "home-team",
                "--partido",
                "test_match_001",
                "--torneo",
                "test-torneo",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze network"
    assert payload["result"]["matches_aggregated"] == 1
    assert payload["result"]["nodes"]
    assert payload["coverage"]["total"] == 1
    assert payload["coverage"]["complete"] == 1


def test_analyze_heatmap_json_on_fixtures(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "heatmap",
                "--equipo",
                "home-team",
                "--torneo",
                "test-torneo",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze heatmap"
    assert payload["result"]["scope"] == "tournament"
    assert payload["result"]["total_passes"] == 4
    assert payload["coverage"]["total"] == 2
    assert payload["coverage"]["complete"] == 2


def test_analyze_heatmap_without_scope_exits_2(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "heatmap",
                "--equipo",
                "home-team",
            ]
        )
    assert excinfo.value.code == 2
    err = capsys.readouterr().err.lower()
    assert "torneo" in err or "partido" in err


def test_analyze_radar_json_on_fixtures(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "radar",
                "--torneo",
                "test-torneo",
                "--equipo",
                "home-team",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze radar"
    assert payload["selectors"]["torneo"] == "test-torneo"
    assert payload["result"]["torneo"] == "test-torneo"
    assert "home-team" in payload["result"]["metrics"]
    assert "coverage" not in payload["result"]
    assert payload["coverage"]["total"] == 2
    assert payload["coverage"]["complete"] == 2
    assert "output_path" not in payload


def test_analyze_radar_without_torneo_exits_nonzero() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "radar", "--equipo", "home-team"])
    assert excinfo.value.code not in (0, 4)


def test_analyze_xg_fit_persists_model_in_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from smoke.test_fit_xg_model import _write_xg_fixture

    _write_xg_fixture(tmp_path)
    model_path = tmp_path / "models" / "xg_model.joblib"
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path),
                "analyze",
                "xg-fit",
                "--random-state",
                "42",
                "--output",
                str(model_path),
            ]
        )
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["command"] == "analyze xg-fit"
    assert payload["output_path"] == str(model_path)
    assert "auc_roc" in payload["result"]
    assert "brier_score" in payload["result"]
    assert "coverage" not in payload["result"]
    assert payload["coverage"]["complete"] == 5
    assert payload["coverage"]["total"] == 5
    assert model_path.is_file()

    import joblib
    from sklearn.linear_model import LogisticRegression

    loaded = joblib.load(model_path)
    assert isinstance(loaded, LogisticRegression)


def test_analyze_xg_fit_without_output_does_not_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from smoke.test_fit_xg_model import _write_xg_fixture

    _write_xg_fixture(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path),
                "analyze",
                "xg-fit",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze xg-fit"
    assert "output_path" not in payload
    assert "auc_roc" in payload["result"]
    assert list(tmp_path.rglob("*.joblib")) == []


@pytest.mark.parametrize(
    ("command", "extra_args", "filename"),
    [
        ("shots", ["--equipo", "home-team", "--torneo", "test-torneo"], "shots.png"),
        (
            "passes",
            [
                "--equipo",
                "home-team",
                "--partido",
                "test_match_001",
                "--torneo",
                "test-torneo",
            ],
            "passes.png",
        ),
        (
            "network",
            [
                "--equipo",
                "home-team",
                "--partido",
                "test_match_001",
                "--torneo",
                "test-torneo",
            ],
            "network.png",
        ),
        ("heatmap", ["--equipo", "home-team", "--torneo", "test-torneo"], "heatmap.png"),
        ("radar", ["--torneo", "test-torneo", "--equipo", "home-team"], "radar.png"),
    ],
)
def test_analyze_output_writes_figure(
    fixture_data_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    command: str,
    extra_args: list[str],
    filename: str,
) -> None:
    dest = tmp_path / "figures" / filename
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                command,
                *extra_args,
                "--output",
                str(dest),
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == f"analyze {command}"
    assert payload["output_path"] == str(dest)
    assert dest.is_file()
    assert dest.stat().st_size > 0


def test_analyze_shots_json_mixed_coverage_on_fixtures(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "shots",
                "--equipo",
                "alpha-fc",
                "--torneo",
                "coverage-mix-torneo",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["coverage"] == {
        "complete": 1,
        "partial": 1,
        "missing": 1,
        "unknown": 2,
        "total": 5,
    }
    assert "coverage" not in payload["result"]
