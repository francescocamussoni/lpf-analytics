"""Unit tests for ``lpf analyze`` commands (T039–T040)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from lpf.cli.app import get_app, main

runner = CliRunner()


def _write_year_xg_fixture(data_root: Path) -> None:
    """Place the xG smoke matches on the year layout the loader reads."""
    from smoke.test_fit_xg_model import _write_xg_fixture

    _write_xg_fixture(data_root)

_ANALYTICS_CLI = Path(__file__).resolve().parents[2] / "src" / "lpf" / "cli" / "analytics.py"


def test_analyze_torneo_requires_anio() -> None:
    app = get_app()
    result = runner.invoke(
        app,
        ["analyze", "pass-map", "--torneo", "apertura", "--equipo", "aa", "--rival", "bb", "--jugador", "x"],
    )
    assert result.exit_code != 0
    assert "torneo requiere anio" in result.stderr + result.stdout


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
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze shots"
    assert payload["status"] == "ok"
    assert payload["selectors"]["equipo"] == "home-team"
    assert payload["selectors"]["torneo"] == "apertura"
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
                "--anio",
                "2026",
                "--torneo",
                "apertura",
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
                "--anio",
                "2026",
                "--torneo",
                "apertura",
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
                "--anio",
                "2026",
                "--torneo",
                "apertura",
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
                "--anio",
                "2026",
                "--torneo",
                "apertura",
                "--equipo",
                "home-team",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze radar"
    assert payload["selectors"]["torneo"] == "apertura"
    assert payload["result"]["torneo"] == "apertura"
    assert "home-team" in payload["result"]["metrics"]
    assert "coverage" not in payload["result"]
    assert payload["coverage"] == {
        "complete": 21,
        "partial": 7,
        "missing": 1,
        "unknown": 1,
        "total": 30,
    }
    assert "output_path" not in payload


def test_analyze_player_radar_json_on_fixtures(
    fixture_data_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(fixture_data_root),
                "analyze",
                "player-radar",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
                "--equipo",
                "home-fc",
                "--jugador",
                "R. Striker",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "analyze player-radar"
    assert payload["result"]["figure_built"] is True
    assert payload["result"]["axes"]
    assert "figure" not in payload["result"]
    assert "Presion" not in str(payload["result"]["axes"])


def test_analyze_radar_without_torneo_exits_nonzero() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["analyze", "radar", "--equipo", "home-team"])
    assert excinfo.value.code not in (0, 4)


def test_analyze_xg_fit_writes_canonical_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_year_xg_fixture(tmp_path)
    model_path = tmp_path / "models" / "xg.joblib"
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
                "--n-trials",
                "2",
            ]
        )
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["command"] == "analyze xg-fit"
    assert payload["output_path"] == str(model_path)
    assert "auc_roc" in payload["result"]
    assert "brier_score" in payload["result"]
    assert payload["result"]["n_trials"] == 2
    assert "search_brier" in payload["result"]
    assert payload["result"]["params"]["learning_rate"] == 0.05
    assert payload["selectors"]["n_trials"] == 2
    assert "coverage" not in payload["result"]
    assert payload["coverage"]["complete"] == 5
    assert payload["coverage"]["total"] == 5
    assert model_path.is_file()
    assert list(tmp_path.rglob("*.tmp")) == []

    import joblib
    from sklearn.pipeline import Pipeline

    loaded = joblib.load(model_path)
    assert loaded["version"] == 1
    assert isinstance(loaded["model"], Pipeline)


def test_analyze_xg_fit_rejects_output(
    tmp_path: Path,
) -> None:
    _write_year_xg_fixture(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path),
                "analyze",
                "xg-fit",
                "--output",
                "otro.joblib",
            ]
        )
    assert excinfo.value.code not in (0, None)


def test_analyze_shots_without_xg_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_year_xg_fixture(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path),
                "analyze",
                "shots",
                "--equipo",
                "home-team",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ]
        )
    assert excinfo.value.code == 1
    captured = capsys.readouterr()
    assert "lpf analyze xg-fit" in captured.err + captured.out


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
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ]
        )
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["coverage"] == {
        "complete": 1,
        "partial": 1,
        "missing": 1,
        "unknown": 1,
        "total": 4,
    }
    assert "coverage" not in payload["result"]


def test_xt_surface_anio_is_not_rejected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from smoke.test_plot_xt_surface import _surface

    model_path = tmp_path / "models" / "xt.json"
    model_path.parent.mkdir()
    model_path.write_text(json.dumps(_surface().to_dict()), encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path),
                "analyze",
                "xt-surface",
                "--anio",
                "2026",
            ]
        )
    captured = capsys.readouterr()
    assert excinfo.value.code == 0, captured.err
    assert "does not accept anio" not in captured.err
    payload = json.loads(captured.out)
    assert payload["command"] == "analyze xt-surface"
    assert payload["status"] == "ok"


def test_plus_minus_fit_does_not_record_unused_anio(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _fit(*, torneo: str | None = None, random_state: int = 42) -> tuple[object, dict[str, int]]:
        assert torneo == "apertura"
        assert random_state == 42
        return object(), {"segments": 0}

    monkeypatch.setattr("lpf.analytics.fit_plus_minus", _fit)
    monkeypatch.setattr(
        "lpf.analytics.models.store.save_plus_minus",
        lambda _model: tmp_path / "models" / "plus_minus.json",
    )
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path),
                "analyze",
                "plus-minus-fit",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ]
        )
    captured = capsys.readouterr()
    assert excinfo.value.code == 0, captured.err
    payload = json.loads(captured.out)
    assert "anio" not in payload["selectors"]
    assert payload["selectors"]["torneo"] == "apertura"
