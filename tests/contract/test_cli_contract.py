"""Contract test: unified ``lpf`` CLI (FR-008, contracts/cli.md).

T033.  The Typer application is implemented in T035–T044; this file is the
black-box contract those tasks must satisfy.

Coverage
--------
1. Root help lists the ``scrape`` and ``analyze`` groups (instalación mínima).
2. Selector flags are ``--torneo`` / ``--equipo`` / ``--partido`` in both
   groups; legacy ``--season`` / ``--team`` MUST NOT appear.
3. Process exit codes 0–4 match the contract table.
4. ``scrape --help`` lists ``squads`` and ``crests``; ``crests --help`` has
   ``--refresh`` and no ``--season`` (004-squads-and-crests T022).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    """Invoke ``python -m lpf`` the same way a user would."""
    return subprocess.run(
        [sys.executable, "-m", "lpf", *args],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        check=False,
    )


def _help_text(*args: str) -> str:
    result = _run(*args)
    assert result.returncode == 0, (
        f"`lpf {' '.join(args)}` exited {result.returncode}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    return f"{result.stdout}\n{result.stderr}"


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------


class TestCliGroups:
    def test_root_help_lists_scrape_and_analyze(self) -> None:
        text = _help_text("--help")
        assert "scrape" in text
        assert "analyze" in text

    def test_root_help_lists_global_options(self) -> None:
        text = _help_text("--help")
        for flag in ("--data-dir", "--json", "--verbose", "--quiet", "--version"):
            assert flag in text, f"global option {flag} missing from root help"

    def test_scrape_help_lists_subcommands(self) -> None:
        text = _help_text("scrape", "--help")
        for command in ("discover", "events", "status", "squads", "crests", "birthdays", "full"):
            assert command in text, f"scrape subcommand {command} missing from help"

    def test_scrape_run_is_gone(self) -> None:
        result = _run("scrape", "run", "--help")
        assert result.returncode != 0

    def test_scrape_events_help_has_match_url(self) -> None:
        text = _help_text("scrape", "events", "--help")
        assert "--torneo" in text
        assert "--equipo" in text
        assert "--match-url" in text
        assert "--workers" in text
        assert "--delay" in text
        assert "--season" not in text

    def test_scrape_full_help_has_union_flags_not_match_url(self) -> None:
        text = _help_text("scrape", "full", "--help")
        assert "--torneo" in text
        assert "--equipo" in text
        assert "--workers" in text
        assert "--delay" in text
        assert "--refresh" in text
        assert "--match-url" not in text
        assert "--season" not in text

    def test_scrape_birthdays_help_has_flags_and_not_season(self) -> None:
        text = _help_text("scrape", "birthdays", "--help")
        assert "--torneo" in text
        assert "--equipo" in text
        assert "--workers" in text
        assert "--delay" in text
        assert "--season" not in text

    def test_scrape_crests_help_has_refresh_and_not_season(self) -> None:
        text = _help_text("scrape", "crests", "--help")
        assert "--refresh" in text
        assert "--torneo" in text
        assert "--delay" in text
        assert "--season" not in text

    def test_analyze_help_lists_subcommands(self) -> None:
        text = _help_text("analyze", "--help")
        for command in (
            "shots",
            "shot-map",
            "passes",
            "network",
            "heatmap",
            "radar",
            "player-radar",
            "xg-fit",
            "plus-minus-fit",
            "plus-minus-player",
            "plus-minus-ranking",
            "xt-fit",
            "action-xt-fit",
            "action-xt-chains",
            "action-xt-chain-plot",
            "action-xt-rating",
            "action-xt-bars",
        ):
            assert command in text, f"analyze subcommand {command} missing from help"


# ---------------------------------------------------------------------------
# Selector vocabulary
# ---------------------------------------------------------------------------


class TestSelectorNames:
    def test_scrape_uses_unified_selector_flags(self) -> None:
        text = _help_text("scrape", "discover", "--help")
        assert "--torneo" in text
        assert "--equipo" in text

    def test_analyze_uses_unified_selector_flags(self) -> None:
        text = _help_text("analyze", "shots", "--help")
        assert "--torneo" in text
        assert "--equipo" in text
        assert "--partido" in text

    def test_legacy_season_and_team_flags_are_gone(self) -> None:
        for args in (
            ("--help",),
            ("scrape", "--help"),
            ("scrape", "events", "--help"),
            ("scrape", "full", "--help"),
            ("scrape", "squads", "--help"),
            ("scrape", "crests", "--help"),
            ("scrape", "birthdays", "--help"),
            ("analyze", "--help"),
            ("analyze", "shots", "--help"),
        ):
            text = _help_text(*args)
            assert "--season" not in text, f"--season leaked in `lpf {' '.join(args)}`"
            assert "--team" not in text, f"--team leaked in `lpf {' '.join(args)}`"


# ---------------------------------------------------------------------------
# Exit codes 0–4
# ---------------------------------------------------------------------------


class TestExitCodes:
    def test_help_exits_0(self) -> None:
        assert _run("--help").returncode == 0

    def test_version_exits_0(self) -> None:
        result = _run("--version")
        assert result.returncode == 0
        assert "0.2.0" in (result.stdout + result.stderr)

    def test_data_or_config_error_exits_1(self, tmp_path: Path) -> None:
        missing = tmp_path / "does-not-exist"
        result = _run(
            "--data-dir",
            str(missing),
            "analyze",
            "shots",
            "--equipo",
            "home-team",
        )
        assert result.returncode == 1, (
            f"expected exit 1 for missing data root, got {result.returncode}\n"
            f"stderr:\n{result.stderr}"
        )
        combined = result.stdout + result.stderr
        assert str(missing) in combined or missing.name in combined

    def test_scope_violation_exits_2(self) -> None:
        result = _run("analyze", "passes", "--equipo", "rosario-central")
        assert result.returncode == 2, (
            f"expected exit 2 for missing --partido, got {result.returncode}\n"
            f"stderr:\n{result.stderr}"
        )
        combined = (result.stdout + result.stderr).lower()
        assert "partido" in combined

    def test_source_error_maps_to_3(self) -> None:
        """Browser/network failures during scrape MUST map to exit code 3."""
        from lpf.cli.app import exit_code_for

        assert exit_code_for(ConnectionError("browser timeout")) == 3
        assert exit_code_for(TimeoutError("playwright")) == 3
        from lpf.scraping.capture.player_stats import BirthdaysCaptureError

        assert exit_code_for(BirthdaysCaptureError("teams")) == 3

    def test_missing_extra_exits_4(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from lpf.cli.app import main

        monkeypatch.setattr("lpf.cli.app.extra_is_installed", lambda extra: False)
        with pytest.raises(SystemExit) as excinfo:
            main(["scrape", "status"])
        assert excinfo.value.code == 4


class TestExpectedThreatSelectors:
    def test_xt_fit_rejects_equipo(self) -> None:
        result = _run("analyze", "xt-fit", "--equipo", "boca-juniors")
        assert result.returncode != 0
        assert "scope" in (result.stdout + result.stderr).lower()

    def test_xt_fit_rejects_xg_model(self) -> None:
        result = _run("analyze", "xt-fit", "--xg-model", "model.joblib")
        assert result.returncode != 0
        assert "xg-model" in (result.stdout + result.stderr).lower()

    def test_xt_surface_rejects_partido(self) -> None:
        result = _run("analyze", "xt-surface", "--model", "surface.json", "--partido", "1")
        assert result.returncode != 0
        assert "scope" in (result.stdout + result.stderr).lower()

    def test_xt_rating_requires_torneo(self) -> None:
        result = _run("analyze", "xt-rating", "--model", "surface.json")
        assert result.returncode != 0
        assert "torneo" in (result.stdout + result.stderr).lower()

    def test_xt_bars_requires_torneo(self) -> None:
        result = _run("analyze", "xt-bars", "--model", "surface.json")
        assert result.returncode != 0
        assert "torneo" in (result.stdout + result.stderr).lower()

    @pytest.mark.parametrize("command", ["xt-player", "xt-ranking", "xt-actions"])
    def test_retired_commands_are_unknown(self, command: str) -> None:
        result = _run("analyze", command)
        assert result.returncode != 0
        text = (result.stdout + result.stderr).lower()
        assert "no such command" in text or "unknown" in text
