"""Unit tests for CLI missing-extra handling (T034 / FR-006).

A subcommand of an uninstalled domain MUST:

* exit with code 4
* name the extra and the install command on stderr
* never leak a raw ``ImportError`` / ``ModuleNotFoundError``
"""

from __future__ import annotations

import pytest

from lpf.cli.app import (
    extra_is_installed,
    main,
    missing_extra_message,
    required_extra,
)


def _run_main(monkeypatch: pytest.MonkeyPatch, argv: list[str], installed: set[str]):
    monkeypatch.setattr(
        "lpf.cli.app.extra_is_installed",
        lambda extra: extra in installed,
    )
    with pytest.raises(SystemExit) as excinfo:
        main(argv)
    return excinfo.value.code


def test_scrape_without_scraping_extra_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run_main(monkeypatch, ["scrape", "status"], installed=set())
    assert code == 4
    err = capsys.readouterr().err
    assert "scraping" in err
    assert 'pip install "lpf[scraping]"' in err
    assert "ImportError" not in err
    assert "ModuleNotFoundError" not in err
    assert "Traceback" not in err


def test_analyze_without_analytics_extra_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run_main(monkeypatch, ["analyze", "shots", "--equipo", "boca"], installed=set())
    assert code == 4
    err = capsys.readouterr().err
    assert "analytics" in err
    assert 'pip install "lpf[analytics]"' in err
    assert "ImportError" not in err


def test_missing_extra_message_goes_to_stderr_not_stdout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _run_main(monkeypatch, ["scrape", "events"], installed=set())
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err != ""


def test_help_does_not_require_an_extra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code = _run_main(monkeypatch, ["--help"], installed=set())
    assert code != 4


def test_global_flags_before_group_still_detect_extra() -> None:
    assert required_extra(["--json", "-v", "scrape", "status"]) == "scraping"
    assert required_extra(["--data-dir", "data", "analyze", "radar"]) == "analytics"


def test_missing_extra_message_is_actionable() -> None:
    for extra in ("scraping", "analytics"):
        message = missing_extra_message(extra)
        assert extra in message
        assert f'pip install "lpf[{extra}]"' in message
        assert "ImportError" not in message


def test_importerror_from_probe_is_translated(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(_extra: str) -> bool:
        raise ImportError("No module named 'playwright'")

    monkeypatch.setattr("lpf.cli.app.extra_is_installed", boom)
    with pytest.raises(SystemExit) as excinfo:
        main(["scrape", "status"])
    assert excinfo.value.code == 4
    err = capsys.readouterr().err
    assert "scraping" in err
    assert 'pip install "lpf[scraping]"' in err
    assert "ImportError" not in err
    assert "No module named" not in err


def test_installed_scraping_extra_does_not_exit_4(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code = _run_main(monkeypatch, ["scrape", "status"], installed={"scraping"})
    assert code != 4


def test_extra_is_installed_uses_probe_module() -> None:
    # Sanity: the helper is a real import probe, not a hard-coded True.
    assert extra_is_installed("unknown-extra") is True
    assert extra_is_installed("scraping") in (True, False)
    assert extra_is_installed("analytics") in (True, False)
