"""FETCH / SKIP / FAIL stay on stderr so stdout remains machine-readable (T038)."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from lpf.cli.app import main
from lpf.cli.scraping import emit_progress
from lpf.scraping.capture.process import ProcessOutcome, ProcessResult, _progress
from lpf.scraping.catalog.models import Coverage, RunCounters

_CLI = Path(__file__).resolve().parents[2] / "src" / "lpf" / "cli" / "scraping.py"
_PROCESS = (
    Path(__file__).resolve().parents[2] / "src" / "lpf" / "scraping" / "capture" / "process.py"
)
_MATCH_URL = (
    "https://www.scoresway.com/en_GB/soccer/argentina-liga-profesional/"
    "2025/rosario-central-v-platense/match-1/match-summary"
)


def test_emit_progress_does_not_touch_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    emit_progress("FETCH https://example/match")
    emit_progress("SKIP match-1: Partido ya extraído")
    emit_progress("FAIL match-1: timeout")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FETCH https://example/match" in captured.err
    assert "SKIP match-1" in captured.err
    assert "FAIL match-1" in captured.err


def test_process_progress_writes_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    _progress("FETCH https://example/match")
    _progress("SKIP match-1: Partido ya extraído")
    _progress("FAIL match-1: timeout")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FETCH" in captured.err
    assert "SKIP" in captured.err
    assert "FAIL" in captured.err


def test_scraping_cli_routes_progress_through_stderr_helper() -> None:
    source = _CLI.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = ""
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        if name not in {"echo", "print"}:
            continue
        for arg in node.args:
            text = ast.unparse(arg) if hasattr(ast, "unparse") else ""
            assert "FETCH" not in text
            assert "SKIP" not in text
            assert "FAIL" not in text
    for token in ("FETCH", "SKIP", "FAIL"):
        assert re.search(rf'emit_progress\(\s*f"{token}', source), token


def test_process_progress_echoes_use_stderr() -> None:
    source = _PROCESS.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "echo"):
            continue
        texts = [ast.unparse(arg) for arg in node.args] if hasattr(ast, "unparse") else []
        if not any(token in " ".join(texts) for token in ("FETCH", "SKIP", "FAIL")):
            continue
        err_kw = next((kw for kw in node.keywords if kw.arg == "err"), None)
        assert err_kw is not None, "typer.echo of FETCH/SKIP/FAIL must use err=True"
    assert "def _progress(" in source
    assert source.count("typer.echo(") == 1


def test_scrape_run_json_keeps_progress_off_stdout(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lpf.scraping.capture import process as process_mod

    skipped = ProcessResult(
        outcome=ProcessOutcome.SKIP,
        source_match_id="match-1",
        coverage=Coverage.COMPLETE,
        message="Partido ya extraído",
        perspective_stats=RunCounters(),
    )
    monkeypatch.setattr(process_mod, "process_one_match", lambda *a, **k: skipped)
    monkeypatch.setattr(process_mod, "is_match_fully_skippable", lambda *a, **k: False)
    monkeypatch.setattr(process_mod, "match_capture_needs_fetch", lambda *a, **k: True)

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path / "data"),
                "scrape",
                "events",
                "--match-url",
                _MATCH_URL,
            ]
        )
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["command"] == "scrape events"
    assert "FETCH" not in captured.out
    assert "SKIP" not in captured.out
    assert f"FETCH {_MATCH_URL}" in captured.err
    assert "SKIP match-1" in captured.err


def test_scrape_run_fail_goes_to_stderr(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lpf.scraping.capture import process as process_mod

    failed = ProcessResult(
        outcome=ProcessOutcome.FAIL,
        source_match_id="match-1",
        coverage=Coverage.MISSING,
        message="timeout",
        perspective_stats=RunCounters(),
    )
    monkeypatch.setattr(process_mod, "process_one_match", lambda *a, **k: failed)
    monkeypatch.setattr(process_mod, "is_match_fully_skippable", lambda *a, **k: True)
    monkeypatch.setattr(process_mod, "match_capture_needs_fetch", lambda *a, **k: False)

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--json",
                "--data-dir",
                str(tmp_path / "data"),
                "scrape",
                "events",
                "--match-url",
                _MATCH_URL,
            ]
        )
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    json.loads(captured.out)
    assert "FAIL" not in captured.out
    assert "FAIL match-1: timeout" in captured.err
