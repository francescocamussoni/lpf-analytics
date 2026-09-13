"""``lpf`` console script and ``python -m lpf`` share one ``main`` (T043)."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_MAIN = _REPO_ROOT / "src" / "lpf" / "__main__.py"
_PYPROJECT = _REPO_ROOT / "pyproject.toml"


def test_dunder_main_imports_cli_main() -> None:
    tree = ast.parse(_MAIN.read_text(encoding="utf-8"))
    found = False
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "lpf.cli.app":
            names = {alias.name for alias in node.names}
            if "main" in names:
                found = True
    assert found, f"{_MAIN} must import main from lpf.cli.app"


def test_console_script_targets_same_main() -> None:
    try:
        import tomllib
    except ImportError:  # pragma: no cover
        import tomli as tomllib  # type: ignore[no-redef]

    meta = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))
    assert meta["project"]["scripts"]["lpf"] == "lpf.cli.app:main"


def test_python_module_help_matches_console_contract() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "lpf", "--help"],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    text = result.stdout + result.stderr
    assert "scrape" in text
    assert "analyze" in text


def test_python_module_version_is_package_version() -> None:
    from lpf import __version__

    result = subprocess.run(
        [sys.executable, "-m", "lpf", "--version"],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert __version__ in (result.stdout + result.stderr)


def test_module_and_console_script_share_main() -> None:
    """``python -m lpf`` and the ``lpf`` console script are the same callable."""
    from lpf.__main__ import main as module_main
    from lpf.cli.app import main as script_main

    assert module_main is script_main
