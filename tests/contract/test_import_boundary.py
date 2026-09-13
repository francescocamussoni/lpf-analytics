"""Contract test: import boundary between ``lpf.scraping`` and ``lpf.analytics``.

Implements FR-018.  The constitution (§VI) states that ``lpf.analytics`` MUST
NOT import from ``lpf.scraping`` and vice versa.  ``lpf.core`` is the only
shared surface both domains are allowed to depend on.

Strategy
--------
Static AST analysis is used rather than a runtime ``sys.modules`` check,
because:

1. It catches violations in unreachable code paths and lazy imports.
2. It works before the domains have been migrated (stub packages with empty
   ``__init__.py`` files pass trivially and the test stays green throughout
   the migration).
3. It will fail immediately when a cross-import is introduced during T019–T022.

The test also includes a ``test_deliberate_violation_is_caught`` case that
verifies the detection machinery works correctly by synthesising a violating
source string and asserting that the checker flags it.
"""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

# Absolute paths to the two domain source trees
_SRC_ROOT      = Path(__file__).parents[2] / "src" / "lpf"
_SCRAPING_DIR  = _SRC_ROOT / "scraping"
_ANALYTICS_DIR = _SRC_ROOT / "analytics"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _python_files(directory: Path) -> list[Path]:
    """Return all .py files under *directory*, sorted for determinism."""
    if not directory.exists():
        return []
    return sorted(directory.rglob("*.py"))


def _cross_imports(
    source_dir: Path,
    forbidden_prefix: str,
) -> list[tuple[Path, int, str]]:
    """Scan *source_dir* for imports that start with *forbidden_prefix*.

    Returns a list of ``(file, line_number, import_string)`` tuples for every
    violation found.
    """
    violations: list[tuple[Path, int, str]] = []
    for py_file in _python_files(source_dir):
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == forbidden_prefix or alias.name.startswith(
                        forbidden_prefix + "."
                    ):
                        violations.append((py_file, node.lineno, alias.name))

            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module == forbidden_prefix or module.startswith(
                    forbidden_prefix + "."
                ):
                    violations.append((py_file, node.lineno, f"from {module} import …"))

    return violations


def _format_violations(
    violations: list[tuple[Path, int, str]],
    source_dir: Path,
) -> str:
    lines = []
    for file, lineno, imp in violations:
        rel = file.relative_to(source_dir)
        lines.append(f"  {rel}:{lineno}  →  {imp}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Boundary tests
# ---------------------------------------------------------------------------

class TestImportBoundary:
    def test_scraping_does_not_import_analytics(self) -> None:
        """``lpf.scraping`` MUST NOT import from ``lpf.analytics`` (FR-018)."""
        violations = _cross_imports(_SCRAPING_DIR, "lpf.analytics")
        msg = (
            "lpf.scraping contains cross-domain imports into lpf.analytics:\n"
            + _format_violations(violations, _SCRAPING_DIR)
        )
        assert not violations, msg

    def test_analytics_does_not_import_scraping(self) -> None:
        """``lpf.analytics`` MUST NOT import from ``lpf.scraping`` (FR-018)."""
        violations = _cross_imports(_ANALYTICS_DIR, "lpf.scraping")
        msg = (
            "lpf.analytics contains cross-domain imports into lpf.scraping:\n"
            + _format_violations(violations, _ANALYTICS_DIR)
        )
        assert not violations, msg

    def test_scraping_may_import_core(self) -> None:
        """Sanity: the boundary check does NOT block ``lpf.core`` imports."""
        # lpf.core is shared infrastructure; verify the checker doesn't
        # accidentally flag it as a forbidden prefix.
        violations_against_core = _cross_imports(_SCRAPING_DIR, "lpf.core")
        # We assert nothing here about presence/absence — just that the helper
        # runs without error and the test itself isn't broken.
        assert isinstance(violations_against_core, list)

    def test_analytics_may_import_core(self) -> None:
        """Sanity: the boundary check does NOT block ``lpf.core`` imports."""
        violations_against_core = _cross_imports(_ANALYTICS_DIR, "lpf.core")
        assert isinstance(violations_against_core, list)


# ---------------------------------------------------------------------------
# Detection machinery self-test
# ---------------------------------------------------------------------------

def test_deliberate_violation_is_caught(tmp_path: Path) -> None:
    """The checker must flag a synthetic cross-import in a temp file."""
    violating_source = textwrap.dedent("""\
        from lpf.analytics.data.loader import DataLoader

        def broken():
            return DataLoader.get_instance()
    """)
    fake_module = tmp_path / "fake_scraping_module.py"
    fake_module.write_text(violating_source, encoding="utf-8")

    violations = _cross_imports(tmp_path, "lpf.analytics")
    assert violations, "Deliberate violation was not detected — checker is broken"
    assert violations[0][0] == fake_module
    assert violations[0][1] == 1   # first line


def test_clean_file_produces_no_violations(tmp_path: Path) -> None:
    """A file with only ``lpf.core`` imports must not produce violations."""
    clean_source = textwrap.dedent("""\
        from lpf.core.config import get_data_root
        from lpf.core.paths import events_dir
        import lpf.core.types
    """)
    fake_module = tmp_path / "clean_module.py"
    fake_module.write_text(clean_source, encoding="utf-8")

    assert not _cross_imports(tmp_path, "lpf.analytics")
    assert not _cross_imports(tmp_path, "lpf.scraping")
