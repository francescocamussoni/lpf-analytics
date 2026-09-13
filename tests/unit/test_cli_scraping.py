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
