"""Unit tests for the CLI exit-code map (T042)."""

from __future__ import annotations

from lpf.cli.app import exit_code_for


def test_scope_value_error_exits_2() -> None:
    assert (
        exit_code_for(
            ValueError(
                "partido is required for analyze_passes — pass statistics are "
                "restricted to a single match"
            )
        )
        == 2
    )
    assert exit_code_for(ValueError("partidos must be a non-empty list of match IDs")) == 2
    assert (
        exit_code_for(
            ValueError("analyze_pass_heatmap requires either torneo or partido")
        )
        == 2
    )


def test_data_value_error_exits_1() -> None:
    assert exit_code_for(ValueError("Unknown equipo 'x'. Available teams: ")) == 1
    assert (
        exit_code_for(ValueError("Unknown torneo 'x'. Available tournaments: ")) == 1
    )
    assert (
        exit_code_for(ValueError("partido 'abc' not found for equipo 'home-team'")) == 1
    )


def test_missing_root_and_runtime_exit_1() -> None:
    assert exit_code_for(FileNotFoundError("Data root does not exist: /tmp/x")) == 1
    assert exit_code_for(RuntimeError("Insufficient shot data")) == 1


def test_source_errors_exit_3() -> None:
    assert exit_code_for(ConnectionError("browser timeout")) == 3
    assert exit_code_for(TimeoutError("playwright")) == 3

    class DiscoveryBrowserError(Exception):
        pass

    assert exit_code_for(DiscoveryBrowserError("chromium crashed")) == 3

    class SupportCaptureError(Exception):
        pass

    class SquadsCaptureError(Exception):
        pass

    class CrestsCaptureError(Exception):
        pass

    assert exit_code_for(SupportCaptureError("player-stats unreachable")) == 3
    assert exit_code_for(SquadsCaptureError("soccerdata/squads missing")) == 3
    assert exit_code_for(CrestsCaptureError("crest download failed")) == 3


def test_unknown_exception_defaults_to_1() -> None:
    assert exit_code_for(RuntimeError("boom")) == 1
    assert exit_code_for(Exception("unexpected")) == 1
