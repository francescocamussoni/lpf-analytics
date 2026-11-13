"""JSON envelope ``data_root`` on every runnable CLI subcommand (T050).

``discover`` / ``run`` / ``xg-fit`` share the same ``build_envelope`` helper
and are covered by ``tests/unit/test_cli_output.py``.  This file hits the
commands that can run against versioned fixtures without a browser or a
full shot corpus.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.cli.app import main


def _json_from_main(capsys: pytest.CaptureFixture[str], argv: list[str]) -> dict:
    with pytest.raises(SystemExit) as excinfo:
        main(argv)
    captured = capsys.readouterr()
    assert excinfo.value.code == 0, captured
    return json.loads(captured.out)


@pytest.mark.parametrize(
    "argv,command",
    [
        (["scrape", "status"], "scrape status"),
        (
            [
                "analyze",
                "shots",
                "--equipo",
                "home-team",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ],
            "analyze shots",
        ),
        (
            ["analyze", "passes", "--equipo", "home-team", "--partido", "test_match_001"],
            "analyze passes",
        ),
        (
            ["analyze", "network", "--equipo", "home-team", "--partido", "test_match_001"],
            "analyze network",
        ),
        (
            [
                "analyze",
                "heatmap",
                "--equipo",
                "home-team",
                "--anio",
                "2026",
                "--torneo",
                "apertura",
            ],
            "analyze heatmap",
        ),
        (
            ["analyze", "radar", "--anio", "2026", "--torneo", "apertura"],
            "analyze radar",
        ),
        (
            [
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
            ],
            "analyze player-radar",
        ),
    ],
)
def test_json_envelope_includes_data_root_path_and_origin(
    argv: list[str],
    command: str,
    fixture_data_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = _json_from_main(
        capsys,
        ["--json", "--data-dir", str(fixture_data_root), *argv],
    )
    assert payload["command"] == command
    assert set(payload["data_root"]) == {"path", "origin"}
    assert payload["data_root"]["origin"] == "explicit"
    assert Path(payload["data_root"]["path"]) == fixture_data_root.resolve()
