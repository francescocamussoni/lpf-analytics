"""Unit tests for ``lpf scrape`` command wiring (T037)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from typer.testing import CliRunner

from lpf.cli.app import get_app, main
from lpf.cli.scraping import StepOutcome

runner = CliRunner()

_SCRAPING_CLI = Path(__file__).resolve().parents[2] / "src" / "lpf" / "cli" / "scraping.py"


def test_scraping_cli_does_not_import_domain_at_module_level() -> None:
    tree = ast.parse(_SCRAPING_CLI.read_text(encoding="utf-8"))
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "lpf.scraping" or alias.name.startswith("lpf.scraping."):
                    violations.append(f"{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0 and (
            node.module == "lpf.scraping" or node.module.startswith("lpf.scraping.")
        ):
            # Allowed only inside functions (deferred).  Top-level
            # ImportFrom has col_offset matching module body; we check
            # that the node is not nested in a FunctionDef by walking
            # parents via a second pass below.
            pass
    # Collect top-level import statements only.
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "lpf.scraping" or alias.name.startswith("lpf.scraping."):
                    violations.append(f"{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom) and node.module and (
            node.module == "lpf.scraping" or node.module.startswith("lpf.scraping.")
        ):
            violations.append(f"{node.lineno}: from {node.module} import …")
    assert not violations, "lpf.scraping imported at module level:\n" + "\n".join(
        violations
    )


def test_status_on_empty_catalog_exits_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data_dir = tmp_path / "data"
    with pytest.raises(SystemExit) as excinfo:
        main(["--data-dir", str(data_dir), "scrape", "status"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "scrape status" in out
    assert "status: ok" in out


def test_scrape_events_does_not_call_squads_or_crests_capture() -> None:
    """``scrape events`` stays matchevent-only (US3 / FR-010)."""
    tree = ast.parse(_SCRAPING_CLI.read_text(encoding="utf-8"))
    forbidden_modules = {
        "lpf.scraping.capture.squads",
        "lpf.scraping.capture.crests",
        "lpf.scraping.capture.birthdays",
        "lpf.scraping.store.players_layout",
        "lpf.scraping.store.crests_layout",
    }
    forbidden_names = {
        "run_squads_ingest",
        "run_crests_ingest",
        "run_birthdays_ingest",
        "capture_squads_from_page",
        "capture_crests_from_page",
        "capture_birthdays_from_page",
        "persist_squads_year",
        "persist_crest",
        "run_squads_step",
        "run_crests_step",
        "run_birthdays_step",
    }
    inspected = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or node.name not in {
            "events",
            "run_events_step",
            "_run_events_pipeline",
        }:
            continue
        inspected += 1
        hits: list[str] = []
        for child in ast.walk(node):
            if isinstance(child, ast.ImportFrom) and child.module:
                if child.module in forbidden_modules:
                    hits.append(f"from {child.module}")
                for alias in child.names:
                    if alias.name in forbidden_names:
                        hits.append(f"import {alias.name}")
            elif isinstance(child, ast.Call):
                func = child.func
                name = getattr(func, "id", None) or getattr(func, "attr", None)
                if name in forbidden_names:
                    hits.append(f"call {name}")
        assert not hits, (
            f"scrape {node.name} must not invoke squads/crests/birthdays capture:\n"
            + "\n".join(hits)
        )
    assert inspected >= 3, "expected to inspect events, run_events_step, pipeline"


def test_scrape_events_squads_crests_do_not_call_birthdays_capture() -> None:
    tree = ast.parse(_SCRAPING_CLI.read_text(encoding="utf-8"))
    forbidden_modules = {"lpf.scraping.capture.birthdays"}
    forbidden_names = {
        "run_birthdays_ingest",
        "capture_birthdays_from_page",
        "process_birthdays_year",
        "run_birthdays_step",
    }
    inspected = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or node.name not in {
            "events",
            "run_events_step",
            "_run_events_pipeline",
            "squads",
            "run_squads_step",
            "crests",
            "run_crests_step",
        }:
            continue
        inspected += 1
        hits: list[str] = []
        for child in ast.walk(node):
            if isinstance(child, ast.ImportFrom) and child.module:
                if child.module in forbidden_modules:
                    hits.append(f"from {child.module}")
                for alias in child.names:
                    if alias.name in forbidden_names:
                        hits.append(f"import {alias.name}")
            elif isinstance(child, ast.Call):
                func = child.func
                name = getattr(func, "id", None) or getattr(func, "attr", None)
                if name in forbidden_names:
                    hits.append(f"call {name}")
        assert not hits, (
            f"scrape {node.name} must not invoke birthdays capture:\n" + "\n".join(hits)
        )
    assert inspected >= 7, "expected to inspect events, squads, crests and their steps"


def test_status_json_is_parseable(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import json

    data_dir = tmp_path / "data"
    with pytest.raises(SystemExit) as excinfo:
        main(["--json", "--data-dir", str(data_dir), "scrape", "status"])
    assert excinfo.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "scrape status"
    assert payload["status"] == "ok"
    assert "coverage" in payload
    assert payload["selectors"]["torneo"] is None


def test_torneo_without_anio_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    def _run(*_args: object, **_kwargs: object) -> StepOutcome:
        calls.append(_kwargs)
        return StepOutcome(exit_code=0)

    monkeypatch.setattr("lpf.cli.scraping.run_events_step", _run)
    result = runner.invoke(get_app(), ["scrape", "events", "--torneo", "apertura"])
    assert result.exit_code != 0
    assert "torneo requiere anio" in result.stderr + result.stdout
    assert calls == []


def test_torneo_must_be_apertura_or_clausura(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    def _run(*_args: object, **_kwargs: object) -> StepOutcome:
        calls.append(_kwargs)
        return StepOutcome(exit_code=0)

    monkeypatch.setattr("lpf.cli.scraping.run_events_step", _run)
    result = runner.invoke(
        get_app(),
        ["scrape", "events", "--anio", "2025", "--torneo", "liga-profesional-argentina-2025"],
    )
    assert result.exit_code != 0
    assert "torneo debe ser apertura o clausura" in result.stderr + result.stdout
    assert calls == []


def test_anio_sets_calendar_slug_and_torneo_filters_phase(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from lpf.scraping.capture.process import BatchProcessResult
    from lpf.scraping.discover.fixtures import DiscoveryResult

    discovery_kwargs: list[dict] = []
    pending_kwargs: list[dict] = []

    def _discovery(*_args: object, **kwargs: object) -> DiscoveryResult:
        discovery_kwargs.append(dict(kwargs))
        return DiscoveryResult(
            tournaments=[
                SimpleNamespace(
                    slug="liga-profesional-argentina-2025",
                    display_name="Liga 2025",
                )
            ],
            matches=[],
        )

    def _pending(*_args: object, **kwargs: object) -> BatchProcessResult:
        pending_kwargs.append(dict(kwargs))
        return BatchProcessResult()

    monkeypatch.setattr("lpf.scraping.discover.fixtures.run_discovery", _discovery)
    monkeypatch.setattr(
        "lpf.scraping.capture.process.process_pending_matches", _pending
    )
    result = runner.invoke(
        get_app(),
        [
            "--data-dir",
            str(tmp_path),
            "scrape",
            "events",
            "--anio",
            "2025",
            "--torneo",
            "apertura",
        ],
    )
    assert result.exit_code == 0
    assert discovery_kwargs[0]["season_filter"] == "liga-profesional-argentina-2025"
    assert pending_kwargs[0]["season_filter"] == "liga-profesional-argentina-2025"
    assert pending_kwargs[0]["torneo_filter"] == "apertura"


def test_anio_without_torneo_does_not_filter_phase(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from lpf.scraping.capture.process import BatchProcessResult
    from lpf.scraping.discover.fixtures import DiscoveryResult

    pending_kwargs: list[dict] = []

    def _discovery(*_args: object, **_kwargs: object) -> DiscoveryResult:
        return DiscoveryResult(
            tournaments=[
                SimpleNamespace(
                    slug="liga-profesional-argentina-2025",
                    display_name="Liga 2025",
                )
            ],
            matches=[],
        )

    def _pending(*_args: object, **kwargs: object) -> BatchProcessResult:
        pending_kwargs.append(dict(kwargs))
        return BatchProcessResult()

    monkeypatch.setattr("lpf.scraping.discover.fixtures.run_discovery", _discovery)
    monkeypatch.setattr(
        "lpf.scraping.capture.process.process_pending_matches", _pending
    )
    result = runner.invoke(
        get_app(),
        ["--data-dir", str(tmp_path), "scrape", "events", "--anio", "2025"],
    )
    assert result.exit_code == 0
    assert pending_kwargs[0]["season_filter"] == "liga-profesional-argentina-2025"
    assert pending_kwargs[0]["torneo_filter"] is None


def test_match_url_still_runs_when_phase_does_not_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lpf.scraping.capture.process import ProcessOutcome, ProcessResult
    from lpf.scraping.catalog.models import Coverage

    seen: dict[str, object] = {}

    def _one(*_args: object, **kwargs: object) -> ProcessResult:
        seen.update(kwargs)
        return ProcessResult(
            outcome=ProcessOutcome.SKIP,
            source_match_id="match-1",
            coverage=Coverage.COMPLETE,
            message="Partido fuera del filtro de torneo",
        )

    monkeypatch.setattr("lpf.scraping.capture.process.process_one_match", _one)
    monkeypatch.setattr(
        "lpf.scraping.capture.process.is_match_fully_skippable",
        lambda *_a, **_k: False,
    )
    monkeypatch.setattr(
        "lpf.scraping.capture.process.match_capture_needs_fetch",
        lambda *_a, **_k: True,
    )
    result = runner.invoke(
        get_app(),
        [
            "--data-dir",
            str(tmp_path),
            "scrape",
            "events",
            "--anio",
            "2025",
            "--torneo",
            "clausura",
            "--match-url",
            "https://example.test/match/abc123",
        ],
    )
    assert result.exit_code == 0
    assert seen["match_url"] == "https://example.test/match/abc123"
    assert seen["season_slug"] == "liga-profesional-argentina-2025"
    assert seen["torneo_filter"] == "clausura"


def test_discover_and_full_reject_torneo_without_anio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    discover_calls: list[object] = []
    event_calls: list[object] = []

    def _discover(*_args: object, **_kwargs: object) -> object:
        discover_calls.append(_kwargs)
        raise AssertionError("discover should not start")

    def _events(*_args: object, **_kwargs: object) -> StepOutcome:
        event_calls.append(_kwargs)
        return StepOutcome(exit_code=0)

    monkeypatch.setattr("lpf.scraping.discover.fixtures.run_discovery", _discover)
    monkeypatch.setattr("lpf.cli.scraping.run_events_step", _events)
    monkeypatch.setattr(
        "lpf.cli.scraping.run_squads_step",
        lambda *_a, **_k: StepOutcome(exit_code=0),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_birthdays_step",
        lambda *_a, **_k: StepOutcome(exit_code=0),
    )
    monkeypatch.setattr(
        "lpf.cli.scraping.run_crests_step",
        lambda *_a, **_k: StepOutcome(exit_code=0),
    )

    discover = runner.invoke(get_app(), ["scrape", "discover", "--torneo", "apertura"])
    full = runner.invoke(get_app(), ["scrape", "full", "--torneo", "clausura"])
    assert discover.exit_code != 0
    assert full.exit_code != 0
    assert "torneo requiere anio" in discover.stderr + discover.stdout
    assert "torneo requiere anio" in full.stderr + full.stdout
    assert discover_calls == []
    assert event_calls == []
