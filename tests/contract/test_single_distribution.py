"""Contract test: single ``lpf`` distribution (FR-002, constitution §VI).

The constitution states that MUST exist a single ``pyproject.toml`` in the
repository root and that parallel distributions MUST NOT coexist with it.

What this test checks
---------------------
1. The root ``pyproject.toml`` declares the distribution name ``lpf`` and
   version ``0.2.0``.
2. No ``pyproject.toml`` exists inside ``src/`` (a nested manifest would mean
   a parallel installable distribution living alongside ``lpf``).
3. The repository contains exactly one ``pyproject.toml`` (the root).
4. The legacy ``Modules/`` subtree is gone (FR-025 / T074).
5. The root ``config/`` directory is gone (FR-002 / T075); allowlists are
   packaged under ``lpf.scraping.resources``.
6. No residual ``setup.py`` / ``setup.cfg`` exists anywhere in the tree.
7. Spec Kit artifacts live only at the repo root (FR-026 / T076); no copies
   remain under ``Modules/``.

If a new parallel manifest is accidentally created during US1–US5 migration,
tests 2 and 3 will catch it immediately.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).parents[2]
_ROOT_PYPROJECT = _REPO_ROOT / "pyproject.toml"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _pyproject_files() -> list[Path]:
    """Return all pyproject.toml files in the repo, ignoring hidden/cache dirs."""
    return [
        p for p in _REPO_ROOT.rglob("pyproject.toml")
        if not any(
            part.startswith(".") or part == "__pycache__"
            for part in p.relative_to(_REPO_ROOT).parts
        )
    ]


def _is_ignored_walk_dir(path: Path) -> bool:
    """Skip VCS, caches, and virtualenvs when hunting leftover Spec Kit copies."""
    skip = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
    return any(part in skip for part in path.relative_to(_REPO_ROOT).parts)


def _load_root_metadata() -> dict:
    with _ROOT_PYPROJECT.open("rb") as fh:
        return tomllib.load(fh)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestSingleDistribution:
    def test_root_pyproject_exists(self) -> None:
        assert _ROOT_PYPROJECT.is_file(), (
            f"Root pyproject.toml not found at {_ROOT_PYPROJECT}"
        )

    def test_root_distribution_name_is_lpf(self) -> None:
        meta = _load_root_metadata()
        name = meta.get("project", {}).get("name")
        assert name == "lpf", (
            f"Expected distribution name 'lpf', got '{name}'.  "
            "The root pyproject.toml must declare the unified 'lpf' package."
        )

    def test_root_distribution_version(self) -> None:
        meta = _load_root_metadata()
        version = meta.get("project", {}).get("version")
        assert version == "0.2.0", (
            f"Expected version '0.2.0', got '{version}'."
        )

    def test_modules_directory_is_gone(self) -> None:
        """FR-025 / T074: the legacy ``Modules/`` subtree must not remain."""
        leftover = _REPO_ROOT / "Modules"
        assert not leftover.exists(), (
            f"Legacy subtree still present at {leftover}. "
            "Delete Modules/ completely (FR-025)."
        )

    def test_speckit_not_copied_under_modules(self) -> None:
        """FR-026 / T076: no divergent Spec Kit copies under ``Modules/``."""
        leftovers = [
            path
            for path in (
                _REPO_ROOT / "Modules" / ".specify",
                _REPO_ROOT / "Modules" / ".cursor",
                _REPO_ROOT / "Modules" / "specs",
            )
            if path.exists()
        ]
        assert not leftovers, (
            "Divergent Spec Kit copies still present under Modules/:\n"
            + "\n".join(f"  {path.relative_to(_REPO_ROOT)}" for path in leftovers)
        )

    def test_specify_directory_only_at_repo_root(self) -> None:
        """FR-026 / T076: a second ``.specify/`` would fork the constitution."""
        root_specify = _REPO_ROOT / ".specify"
        nested = [
            path
            for path in _REPO_ROOT.rglob(".specify")
            if path.is_dir()
            and path != root_specify
            and not _is_ignored_walk_dir(path)
        ]
        assert not nested, (
            "Extra .specify/ directories still present:\n"
            + "\n".join(f"  {path.relative_to(_REPO_ROOT)}" for path in nested)
        )

    def test_speckit_skills_only_at_repo_root(self) -> None:
        """FR-026 / T076: Cursor Spec Kit skills live under ``.cursor/skills/``."""
        root_skills = (_REPO_ROOT / ".cursor" / "skills").resolve()
        extras = [
            path.parent
            for path in _REPO_ROOT.rglob("SKILL.md")
            if path.parent.name.startswith("speckit-")
            and not _is_ignored_walk_dir(path)
            and root_skills not in path.resolve().parents
        ]
        assert not extras, (
            "Spec Kit skills still present outside .cursor/skills/:\n"
            + "\n".join(f"  {path.relative_to(_REPO_ROOT)}" for path in extras)
        )

    def test_root_constitution_is_unified_v3(self) -> None:
        """FR-026 / T076: the root constitution absorbed the Modules copy."""
        constitution = _REPO_ROOT / ".specify" / "memory" / "constitution.md"
        if not constitution.is_file():
            pytest.skip("root Spec Kit constitution is not present in this checkout")
        text = constitution.read_text(encoding="utf-8")
        assert "**Version**: 4.1.0" in text, (
            "Root constitution must be v4.1.0 (action expected-threat alcance)."
        )
        assert "Modules/.specify/memory/constitution.md" in text, (
            "Root constitution must record that it absorbed the Modules copy."
        )

    def test_root_config_directory_is_gone(self) -> None:
        """FR-002 / T075: ``competitions.yml`` is packaged; ``config/`` must not remain."""
        leftover = _REPO_ROOT / "config"
        assert not leftover.exists(), (
            f"Legacy config/ directory still present at {leftover}. "
            "Allowlists live in lpf.scraping.resources (research.md R5)."
        )

    def test_no_residual_setup_manifests(self) -> None:
        """FR-002 / T075: no leftover setup.py / setup.cfg besides the root pyproject."""
        leftovers: list[Path] = []
        for name in ("setup.py", "setup.cfg"):
            leftovers.extend(
                path
                for path in _REPO_ROOT.rglob(name)
                if not any(
                    part.startswith(".") or part == "__pycache__"
                    for part in path.relative_to(_REPO_ROOT).parts
                )
            )
        assert not leftovers, (
            "Residual project manifests still present:\n"
            + "\n".join(f"  {path.relative_to(_REPO_ROOT)}" for path in leftovers)
        )

    def test_exactly_one_pyproject_in_the_repository(self) -> None:
        """No parallel manifests anywhere in the working tree."""
        found = _pyproject_files()
        assert len(found) == 1, (
            f"Expected exactly 1 pyproject.toml, found {len(found)}:\n"
            + "\n".join(f"  {p.relative_to(_REPO_ROOT)}" for p in found)
        )
        assert found[0] == _ROOT_PYPROJECT

    def test_no_pyproject_inside_src(self) -> None:
        """``src/`` must not contain any nested pyproject.toml."""
        src_dir = _REPO_ROOT / "src"
        if not src_dir.exists():
            pytest.skip("src/ directory does not exist yet")
        nested = list(src_dir.rglob("pyproject.toml"))
        assert not nested, (
            "Found pyproject.toml inside src/ — this would create a parallel "
            "distribution conflicting with the root lpf package:\n"
            + "\n".join(f"  {p.relative_to(_REPO_ROOT)}" for p in nested)
        )

    def test_single_entry_point_lpf(self) -> None:
        """The root manifest must declare the ``lpf`` CLI entry point."""
        meta = _load_root_metadata()
        scripts = meta.get("project", {}).get("scripts", {})
        assert "lpf" in scripts, (
            f"Entry point 'lpf' not found in [project.scripts].  Got: {list(scripts)}"
        )
        assert scripts["lpf"] == "lpf.cli.app:main", (
            f"Expected 'lpf.cli.app:main', got '{scripts['lpf']}'"
        )

    def test_no_setup_py_at_root(self) -> None:
        """A legacy ``setup.py`` at root would define a second distribution."""
        assert not (_REPO_ROOT / "setup.py").exists(), (
            "setup.py found at repo root — remove it; "
            "pyproject.toml is the single source of truth."
        )

    def test_no_setup_cfg_at_root(self) -> None:
        """A ``setup.cfg`` at root would define a second distribution."""
        assert not (_REPO_ROOT / "setup.cfg").exists(), (
            "setup.cfg found at repo root — remove it."
        )

    def test_no_legacy_distribution_egg_info(self) -> None:
        """T031: leftover egg-info from the previous distributions must be gone."""
        scrap = "events" + "_scrapper"
        scrap_cmd = "events" + "-scrapper"
        analytics = "lpf" + "_analytics"
        legacy_names = {
            f"{scrap}.egg-info",
            f"{scrap_cmd}.egg-info",
            f"{analytics}.egg-info",
        }
        found = [
            path
            for path in _REPO_ROOT.rglob("*.egg-info")
            if path.name in legacy_names
            and not any(
                part.startswith(".") or part == "__pycache__"
                for part in path.relative_to(_REPO_ROOT).parts
            )
        ]
        assert not found, (
            "Legacy distribution build artifacts still present:\n"
            + "\n".join(f"  {path.relative_to(_REPO_ROOT)}" for path in found)
        )

    def test_build_backend_is_setuptools(self) -> None:
        meta = _load_root_metadata()
        backend = meta.get("build-system", {}).get("build-backend")
        assert backend == "setuptools.build_meta", (
            f"Expected 'setuptools.build_meta', got '{backend}'."
        )

    def test_requires_python_311(self) -> None:
        meta = _load_root_metadata()
        requires = meta.get("project", {}).get("requires-python", "")
        assert "3.11" in requires, (
            f"requires-python should pin to >=3.11, got '{requires}'."
        )


def _requirement_names(specs: list[str]) -> set[str]:
    """Return normalized distribution names from requirement specifiers."""
    names: set[str] = set()
    for spec in specs:
        name = re.split(r"[<>=!~\[]", spec, maxsplit=1)[0].strip().lower()
        if name:
            names.add(name)
    return names


def _extra_names(meta: dict, extra: str) -> set[str]:
    extras = meta.get("project", {}).get("optional-dependencies", {})
    return _requirement_names(list(extras.get(extra, [])))


class TestOptionalExtras:
    """T030 / constitution §VI: domain deps live in extras; the core stays empty."""

    def test_core_has_no_third_party_dependencies(self) -> None:
        meta = _load_root_metadata()
        deps = meta.get("project", {}).get("dependencies", [])
        assert deps == [], (
            "lpf.core must not drag third-party packages; "
            f"[project.dependencies] should be empty, got {deps!r}."
        )

    def test_scraping_extra_lists_ingest_stack(self) -> None:
        names = _extra_names(_load_root_metadata(), "scraping")
        assert names == {"typer", "playwright", "pydantic", "pyyaml", "rich"}

    def test_analytics_extra_lists_scientific_stack(self) -> None:
        names = _extra_names(_load_root_metadata(), "analytics")
        assert names == {
            "pandas",
            "numpy",
            "matplotlib",
            "mplsoccer",
            "scikit-learn",
            "scipy",
            "networkx",
            "xgboost",
        }

    def test_cli_extra_lists_typer(self) -> None:
        names = _extra_names(_load_root_metadata(), "cli")
        assert names == {"typer"}

    def test_all_extra_covers_both_domains_and_cli(self) -> None:
        meta = _load_root_metadata()
        extras = meta.get("project", {}).get("optional-dependencies", {})
        specs = list(extras.get("all", []))
        assert specs, "[project.optional-dependencies.all] must not be empty"
        joined = " ".join(specs).lower()
        names = _requirement_names(specs)
        covers_via_self = "lpf" in names and all(
            extra in joined for extra in ("scraping", "analytics", "cli")
        )
        covers_via_union = {"typer", "playwright", "pandas", "scikit-learn"}.issubset(names)
        assert covers_via_self or covers_via_union, (
            "extra 'all' must install scraping + analytics + cli; "
            f"got {specs!r}."
        )

    def test_dev_extra_lists_test_and_lint_tools(self) -> None:
        names = _extra_names(_load_root_metadata(), "dev")
        assert {"pytest", "ruff", "mypy"}.issubset(names)

    def test_core_source_imports_only_stdlib(self) -> None:
        """``src/lpf/core`` must not import third-party or domain packages."""
        core_dir = _REPO_ROOT / "src" / "lpf" / "core"
        allowed_internal = ("lpf.core",)
        stdlib = set(sys.stdlib_module_names)
        violations: list[str] = []
        for path in sorted(core_dir.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                modules: list[str] = []
                if isinstance(node, ast.Import):
                    modules.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        continue
                    if node.module:
                        modules.append(node.module)
                for module in modules:
                    root = module.split(".", 1)[0]
                    if module.startswith(allowed_internal):
                        continue
                    if root in stdlib:
                        continue
                    rel = path.relative_to(core_dir)
                    lineno = getattr(node, "lineno", "?")
                    violations.append(f"{rel}:{lineno} → {module}")
        assert not violations, (
            "lpf.core imported a non-stdlib module:\n" + "\n".join(violations)
        )
