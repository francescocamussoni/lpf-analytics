"""Tests for lazy-import behaviour of the ``lpf`` top-level package.

Implements T018 / FR-004 and T035 (matplotlib / mplsoccer stay off ``import lpf``
and ``import lpf.analytics``).

The constitution (§VI) and research.md R7 require that importing ``lpf``
(or ``lpf.core``) must NOT pull in the heavy domain dependencies:
- ``pandas``, ``numpy``  — analytics extras
- ``matplotlib``          — analytics extras
- ``sklearn``             — analytics extras (via scikit-learn)
- ``playwright``          — scraping extras

If any of these appear in ``sys.modules`` immediately after ``import lpf``,
the package has a lazy-import violation and the optional-extras model breaks.

Isolation strategy
------------------
Each check spawns a fresh Python subprocess to ensure a completely clean
``sys.modules``.  A regular test that calls ``import lpf`` would be
contaminated by whatever other tests (or conftest) have already imported in
the same process.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

_PYTHON = sys.executable
_REPO_ROOT = str(Path(__file__).parents[2])

# Heavy deps that must NOT be loaded by a bare `import lpf`
_FORBIDDEN_PREFIXES = (
    "pandas",
    "numpy",
    "matplotlib",
    "sklearn",
    "scikit_learn",
    "mplsoccer",
    "scipy",
    "networkx",
    "playwright",
)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _run_check(code: str) -> tuple[int, str, str]:
    """Run *code* in an isolated subprocess and return (returncode, stdout, stderr)."""
    result = subprocess.run(
        [_PYTHON, "-c", code],
        capture_output=True,
        text=True,
        env=None,           # inherit environment (picks up PYTHONPATH / editable install)
        cwd=_REPO_ROOT,
        check=False,
    )
    return result.returncode, result.stdout, result.stderr


def _check_no_forbidden_modules(after_import: str) -> None:
    """Assert that none of the forbidden module prefixes appear in sys.modules."""
    check_code = dedent(f"""\
        import sys
        {after_import}
        loaded = list(sys.modules)
        forbidden = {list(_FORBIDDEN_PREFIXES)!r}
        violations = [m for m in loaded if any(m == f or m.startswith(f + '.') for f in forbidden)]
        if violations:
            print('VIOLATIONS:', violations)
            sys.exit(1)
        print('OK')
    """)
    rc, stdout, stderr = _run_check(check_code)
    assert rc == 0, (
        f"Heavy dependencies loaded after '{after_import}':\n"
        f"stdout: {stdout}\nstderr: {stderr}"
    )
    assert "OK" in stdout, f"Unexpected output: {stdout}\n{stderr}"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestLazyDomainImports:
    def test_import_lpf_does_not_load_pandas(self) -> None:
        _check_no_forbidden_modules("import lpf")

    def test_import_lpf_does_not_load_matplotlib_or_mplsoccer(self) -> None:
        _check_no_forbidden_modules("import lpf")

    def test_import_analytics_package_does_not_load_matplotlib_or_mplsoccer(self) -> None:
        _check_no_forbidden_modules("import lpf.analytics")

    def test_plot_shot_map_bindings_do_not_load_matplotlib(self) -> None:
        """Public shot-map functions exist without importing the viz stack."""
        _check_no_forbidden_modules(
            "from lpf.analytics import plot_shot_map_vs_rival, plot_shot_map_player"
        )

    def test_import_lpf_core_does_not_load_heavy_deps(self) -> None:
        _check_no_forbidden_modules("import lpf.core")

    def test_import_lpf_core_config_is_lightweight(self) -> None:
        _check_no_forbidden_modules("from lpf.core.config import get_data_root")

    def test_import_lpf_core_paths_is_lightweight(self) -> None:
        _check_no_forbidden_modules("from lpf.core.paths import events_dir")

    def test_import_lpf_core_coverage_is_lightweight(self) -> None:
        _check_no_forbidden_modules("from lpf.core.coverage import Coverage")

    def test_import_lpf_version_is_lightweight(self) -> None:
        _check_no_forbidden_modules("from lpf import __version__")

    def test_import_lpf_configure_is_lightweight(self) -> None:
        _check_no_forbidden_modules("from lpf import configure")

    @pytest.mark.parametrize("forbidden", _FORBIDDEN_PREFIXES)
    def test_forbidden_module_not_imported_individually(self, forbidden: str) -> None:
        """Parametrised: each heavy dep is absent after `import lpf`."""
        check_code = dedent(f"""\
            import sys
            import lpf
            loaded = [m for m in sys.modules if m == {forbidden!r} or m.startswith({forbidden!r} + '.')]
            if loaded:
                print('VIOLATION:', loaded)
                sys.exit(1)
            print('OK')
        """)
        rc, stdout, stderr = _run_check(check_code)
        assert rc == 0, (
            f"'{forbidden}' was loaded by 'import lpf':\n"
            f"stdout: {stdout}\nstderr: {stderr}"
        )


class TestLazyImportStubPackages:
    """The domain stub packages themselves must also be lightweight."""

    def test_import_lpf_scraping_stub_does_not_load_playwright(self) -> None:
        """Importing the scraping stub must not trigger Playwright."""
        _check_no_forbidden_modules("import lpf.scraping")

    def test_import_analytics_package_stub_does_not_load_pandas(self) -> None:
        """Importing the analytics stub must not trigger pandas."""
        _check_no_forbidden_modules("import lpf.analytics")
