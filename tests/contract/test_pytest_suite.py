"""Single pytest suite for core, scraping and analytics (T054 / research.md R9).

``python -m pytest tests`` from the repo root MUST collect all three origins
under one ``[tool.pytest.ini_options]`` block.  A second pytest config MUST NOT remain.
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ROOT_PYPROJECT = _REPO_ROOT / "pyproject.toml"
_SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "htmlcov",
        "dist",
        "build",
        ".eggs",
    }
)

_CORE_MARKERS = ("tests/unit/test_core_config.py", "tests/unit/test_core_paths.py")
_SCRAPING_MARKERS = (
    "tests/unit/test_process_one_match.py",
    "tests/unit/test_catalog_skip.py",
)
_ANALYTICS_MARKERS = (
    "tests/unit/test_loader.py",
    "tests/smoke/test_plot_shots.py",
)


def _pyproject_files() -> list[Path]:
    files: list[Path] = []
    for path in _REPO_ROOT.rglob("pyproject.toml"):
        if any(part in _SKIP_DIR_NAMES for part in path.relative_to(_REPO_ROOT).parts):
            continue
        files.append(path)
    return files


def test_root_pytest_points_at_tests_with_src_on_path() -> None:
    with _ROOT_PYPROJECT.open("rb") as fh:
        meta = tomllib.load(fh)
    pytest_opts = meta.get("tool", {}).get("pytest", {}).get("ini_options", {})
    assert pytest_opts.get("testpaths") == ["tests"]
    assert "src" in pytest_opts.get("pythonpath", [])


def test_no_divergent_pytest_ini_files() -> None:
    found: list[str] = []
    for path in _REPO_ROOT.rglob("pytest.ini"):
        parts = path.relative_to(_REPO_ROOT).parts
        if any(part in _SKIP_DIR_NAMES for part in parts):
            continue
        found.append(path.relative_to(_REPO_ROOT).as_posix())
    assert found == [], f"extra pytest.ini files: {found}"


def test_only_root_pyproject_declares_pytest_ini_options() -> None:
    offenders: list[str] = []
    for path in _pyproject_files():
        with path.open("rb") as fh:
            meta = tomllib.load(fh)
        ini = meta.get("tool", {}).get("pytest", {}).get("ini_options")
        if not ini:
            continue
        rel = path.relative_to(_REPO_ROOT).as_posix()
        if path.resolve() != _ROOT_PYPROJECT.resolve():
            offenders.append(rel)
    assert offenders == [], (
        "divergent pytest config in: " + ", ".join(offenders)
    )


def test_shared_conftest_sets_agg_and_resets_singletons() -> None:
    text = (_REPO_ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "matplotlib.use" in text
    assert "Agg" in text
    assert "DataLoader" in text
    assert "PlayerRegistry" in text
    assert "TeamRegistry" in text


def test_collect_only_covers_core_scraping_and_analytics() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "tests"],
        cwd=str(_REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    normalized = output.replace("\\", "/")
    assert "Modules/" not in normalized
    for marker in _CORE_MARKERS:
        assert marker in normalized, f"core tests not collected: {marker}"
    for marker in _SCRAPING_MARKERS:
        assert marker in normalized, f"scraping tests not collected: {marker}"
    for marker in _ANALYTICS_MARKERS:
        assert marker in normalized, f"analytics tests not collected: {marker}"
