"""Quickstart scenarios 1 and 1b (T032 / US1)."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from lpf.cli.app import extra_is_installed, main, missing_extra_message, required_extra

_REPO_ROOT = Path(__file__).resolve().parents[2]
_LEGACY_DIST_NAMES = frozenset(
    {
        "events" + "-scrapper",
        "events" + "_scrapper",
        "lpf" + "-analytics",
        "lpf" + "_analytics",
    }
)


def _installed_distribution_names() -> set[str]:
    names: set[str] = set()
    for dist in importlib.metadata.distributions():
        raw = dist.metadata.get("Name")
        if not raw:
            continue
        names.add(raw.lower())
        names.add(raw.lower().replace("_", "-"))
    return names


def test_scenario_1_single_distribution_is_lpf() -> None:
    names = _installed_distribution_names()
    leftovers = sorted(names & _LEGACY_DIST_NAMES)
    assert not leftovers, (
        "Scenario 1 expects a single 'lpf' distribution; leftovers still installed: "
        + ", ".join(leftovers)
    )
    assert "lpf" in names
    dist = importlib.metadata.distribution("lpf")
    assert dist.version == "0.2.0"


def test_scenario_1_both_domains_importable() -> None:
    import lpf
    import lpf.analytics
    import lpf.scraping

    assert lpf.__version__ == "0.2.0"
    assert lpf.analytics.analyze_shots is not None
    assert lpf.scraping.__name__ == "lpf.scraping"


def test_scenario_1b_analyze_import_does_not_need_playwright() -> None:
    """``import lpf.analytics`` must succeed even when Playwright is hidden."""
    code = (
        "import sys\n"
        "sys.modules['playwright'] = None\n"
        "import lpf.analytics\n"
        "print('análisis OK')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "análisis OK" in result.stdout


def test_scenario_1b_scrape_without_scraping_extra_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("lpf.cli.app.extra_is_installed", lambda extra: extra != "scraping")
    with pytest.raises(SystemExit) as excinfo:
        main(["scrape", "status"])
    assert excinfo.value.code == 4
    err = capsys.readouterr().err
    assert "scraping" in err
    assert 'pip install "lpf[scraping]"' in err
    assert "ImportError" not in err


def test_required_extra_maps_groups() -> None:
    assert required_extra(["scrape", "status"]) == "scraping"
    assert required_extra(["analyze", "shots"]) == "analytics"
    assert required_extra(["--json"]) is None
    assert required_extra([]) is None


def test_missing_extra_message_names_install_command() -> None:
    message = missing_extra_message("scraping")
    assert "scraping" in message
    assert 'pip install "lpf[scraping]"' in message


def test_extra_probe_for_scraping_is_playwright() -> None:
    # The probe must stay Playwright: that is what scenario 1b withholds.
    assert extra_is_installed("scraping") is (importlib.util.find_spec("playwright") is not None)
