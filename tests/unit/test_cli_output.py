"""Unit tests for ``lpf.cli.output`` (T036 / FR-008b)."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

import pytest

from lpf.cli.output import build_envelope, data_root_field, emit_stderr, render
from lpf.core.config import DataRootOrigin, DataRootResolution
from lpf.core.coverage import CoverageSummary


def _resolution(tmp_path: Path) -> DataRootResolution:
    root = tmp_path / "data"
    root.mkdir()
    return DataRootResolution(path=root, origin=DataRootOrigin.explicit)


def test_envelope_always_has_contract_keys(tmp_path: Path) -> None:
    payload = build_envelope(
        command="analyze shots",
        selectors={"torneo": "liga-2026", "equipo": "boca-juniors", "partido": None},
        result={"total_shots": 3},
        data_root=_resolution(tmp_path),
    )
    assert payload["command"] == "analyze shots"
    assert payload["status"] == "ok"
    assert payload["data_root"]["origin"] == "explicit"
    assert Path(payload["data_root"]["path"]).is_absolute()
    assert set(payload["data_root"]) == {"path", "origin"}
    assert payload["selectors"]["partido"] is None
    assert payload["result"] == {"total_shots": 3}
    assert "coverage" not in payload
    assert "output_path" not in payload


def test_envelope_includes_optional_fields_when_set(tmp_path: Path) -> None:
    payload = build_envelope(
        command="analyze shots",
        status="ok",
        selectors={"equipo": "river-plate"},
        result={},
        coverage=CoverageSummary(complete=12, partial=1, missing=0, unknown=2, total=15),
        output_path="shots.png",
        data_root=_resolution(tmp_path),
    )
    assert payload["coverage"] == {
        "complete": 12,
        "partial": 1,
        "missing": 0,
        "unknown": 2,
        "total": 15,
    }
    assert payload["output_path"] == "shots.png"


def test_envelope_promotes_coverage_from_result_stats(tmp_path: Path) -> None:
    payload = build_envelope(
        command="analyze shots",
        result={
            "total_shots": 4,
            "coverage": CoverageSummary(
                complete=1, partial=1, missing=1, unknown=2, total=5
            ),
        },
        data_root=_resolution(tmp_path),
    )
    assert payload["coverage"] == {
        "complete": 1,
        "partial": 1,
        "missing": 1,
        "unknown": 2,
        "total": 5,
    }
    assert payload["coverage"]["total"] == (
        payload["coverage"]["complete"]
        + payload["coverage"]["partial"]
        + payload["coverage"]["missing"]
        + payload["coverage"]["unknown"]
    )
    assert "coverage" not in payload["result"]
    assert payload["result"] == {"total_shots": 4}


def test_envelope_explicit_coverage_wins_over_result_key(tmp_path: Path) -> None:
    payload = build_envelope(
        command="scrape status",
        result={
            "match_coverage": {"complete": 3},
            "coverage": CoverageSummary(
                complete=0, partial=0, missing=0, unknown=0, total=0
            ),
        },
        coverage=CoverageSummary(complete=3, partial=0, missing=0, unknown=0, total=3),
        data_root=_resolution(tmp_path),
    )
    assert payload["coverage"]["complete"] == 3
    assert payload["coverage"]["total"] == 3
    assert "coverage" not in payload["result"]
    assert payload["result"]["match_coverage"] == {"complete": 3}


def test_json_mode_stdout_is_exclusive_document(tmp_path: Path) -> None:
    payload = build_envelope(
        command="analyze radar",
        selectors={"torneo": "liga-2026", "equipo": None},
        result={"metric_names": ["shots"]},
        data_root=_resolution(tmp_path),
    )
    stdout = StringIO()
    render(payload, json_mode=True, stdout=stdout)
    parsed = json.loads(stdout.getvalue())
    assert parsed["command"] == "analyze radar"
    assert parsed["status"] == "ok"
    assert parsed["result"]["metric_names"] == ["shots"]
    assert parsed["data_root"]["origin"] == "explicit"
    assert Path(parsed["data_root"]["path"]).is_absolute()
    assert set(parsed["data_root"]) == {"path", "origin"}


def test_human_mode_reports_output_path_and_metrics(tmp_path: Path) -> None:
    payload = build_envelope(
        command="analyze shots",
        selectors={"equipo": "rosario-central"},
        result={"total_shots": 8, "xg_sum": 1.2},
        coverage=CoverageSummary(complete=12, partial=1, missing=0, unknown=2, total=15),
        output_path=Path("shots.png"),
        data_root=_resolution(tmp_path),
    )
    stdout = StringIO()
    render(payload, json_mode=False, stdout=stdout)
    text = stdout.getvalue()
    assert "analyze shots" in text
    assert "output: shots.png" in text
    assert "total_shots: 8" in text
    assert "xg_sum: 1.2" in text
    assert "coverage: complete=12 partial=1 missing=0 unknown=2 total=15" in text


def test_error_status_is_allowed(tmp_path: Path) -> None:
    payload = build_envelope(
        command="analyze passes",
        status="error",
        selectors={"equipo": "rosario-central", "partido": None},
        result={"message": "partido is required"},
        data_root=_resolution(tmp_path),
    )
    assert payload["status"] == "error"


def test_invalid_status_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="status"):
        build_envelope(
            command="analyze shots",
            status="maybe",
            data_root=_resolution(tmp_path),
        )


def test_emit_stderr_does_not_touch_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    emit_stderr("FETCH match-1")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FETCH match-1" in captured.err


def test_data_root_field_reports_path_and_cascade_origin(tmp_path: Path) -> None:
    resolution = DataRootResolution(tmp_path / "from-env", DataRootOrigin.environment)
    field = data_root_field(resolution)
    assert field == {
        "path": str((tmp_path / "from-env").resolve()),
        "origin": "environment",
    }


def test_envelope_fills_data_root_from_cascade_when_omitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path / "env-root"))
    payload = build_envelope(command="scrape status")
    assert payload["data_root"]["origin"] == "environment"
    assert Path(payload["data_root"]["path"]) == (tmp_path / "env-root").resolve()


_ENVELOPE_COMMANDS = (
    "scrape discover",
    "scrape events",
    "scrape full",
    "scrape status",
    "analyze shots",
    "analyze passes",
    "analyze network",
    "analyze heatmap",
    "analyze radar",
    "analyze player-radar",
    "analyze xg-fit",
)


@pytest.mark.parametrize("command", _ENVELOPE_COMMANDS)
def test_every_subcommand_envelope_exposes_data_root(
    command: str, tmp_path: Path
) -> None:
    payload = build_envelope(command=command, data_root=_resolution(tmp_path))
    assert payload["command"] == command
    assert payload["data_root"]["origin"] in {"explicit", "environment", "default"}
    assert Path(payload["data_root"]["path"]).is_absolute()
    stdout = StringIO()
    render(payload, json_mode=True, stdout=stdout)
    parsed = json.loads(stdout.getvalue())
    assert parsed["data_root"] == payload["data_root"]
