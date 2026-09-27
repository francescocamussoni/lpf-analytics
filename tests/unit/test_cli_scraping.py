"""Unit tests for ``lpf scrape`` command wiring (T037)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from lpf.cli.app import main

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
