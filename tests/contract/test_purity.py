"""Contract test: purity of the ``lpf.analytics`` public API (SC-009, principle VII).

The public ``analyze_*`` / ``fit_xg_model`` / ``fit_plus_minus`` /
``analyze_plus_minus_player`` / ``analyze_plus_minus_ranking`` functions
and their implementations MUST:

1. Never reference raw Opta ``type_id`` or ``qualifierId`` (SC-009).
   Those codes belong in ``lpf.analytics.data.opta`` only.
2. Never write files, open network connections, or import ``lpf.scraping``
   (principle VII, FR-019, contracts/python-api.md). Persistence of xG models
   lives in ``lpf.cli``.

Strategy
--------
* Static source scans (regex + AST) cover the whole ``lpf.analytics``
  package, work without the ``analytics`` extra, and catch unreachable code.
* Runtime spies (T072) exercise the stats functions against fixtures
  and fail if they write into the data root / analysis artefacts or open
  a network connection.  Those cases skip when the extra is absent.
"""

from __future__ import annotations

import ast
import builtins
import re
import textwrap
from pathlib import Path
from typing import Any

import pytest

# Public API + analyzers: Opta field names are forbidden here.
# The translator under data/opta is allowed to mention raw codes.
_ANALYTICS_ROOT = Path(__file__).resolve().parents[2] / "src" / "lpf" / "analytics"
_OPTA_DIR = _ANALYTICS_ROOT / "data" / "opta"

_FORBIDDEN_OPTA = re.compile(r"\btype_id\b|\bqualifierId\b")
_WRITE_ATTRS = frozenset(
    {
        "write_text",
        "write_bytes",
        "savefig",
        "to_csv",
        "to_json",
        "to_pickle",
        "to_excel",
        "to_parquet",
        "to_hdf",
        "dump",
    }
)
_WRITE_OPEN_MODES = frozenset(
    {
        "w",
        "a",
        "x",
        "w+",
        "a+",
        "x+",
        "wb",
        "ab",
        "xb",
        "r+",
        "rb+",
        "r+b",
    }
)
_NETWORK_PREFIXES = (
    "requests",
    "httpx",
    "urllib",
    "aiohttp",
    "playwright",
    "socket",
    "http.client",
    "ftplib",
)
_NETWORK_CALLS = frozenset({"urlopen", "urlretrieve", "create_connection"})
_ARTIFACT_SUFFIXES = frozenset(
    {".png", ".svg", ".pdf", ".jpg", ".jpeg", ".joblib", ".pkl", ".csv"}
)


def _opta_scan_files() -> list[Path]:
    """Public API and analyzers — Opta codes are forbidden here."""
    files = [_ANALYTICS_ROOT / "__init__.py"]
    analysis_dir = _ANALYTICS_ROOT / "analysis"
    if analysis_dir.is_dir():
        files.extend(sorted(analysis_dir.rglob("*.py")))
    return [path for path in files if path.is_file()]


def _side_effect_scan_files() -> list[Path]:
    """Entire analytics package (FR-019), including loader and models."""
    if not _ANALYTICS_ROOT.is_dir():
        return []
    return sorted(path for path in _ANALYTICS_ROOT.rglob("*.py") if path.is_file())


def _rel(path: Path) -> Path:
    try:
        return path.relative_to(_ANALYTICS_ROOT.parents[1])
    except ValueError:
        return path


def _opta_violations(path: Path) -> list[str]:
    hits: list[str] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if _FORBIDDEN_OPTA.search(line):
            hits.append(f"{_rel(path)}:{line_no}: {line.strip()}")
    return hits


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _open_mode(call: ast.Call) -> str | None:
    if _call_name(call.func) != "open":
        return None
    if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant):
        value = call.args[1].value
        return value if isinstance(value, str) else None
    for keyword in call.keywords:
        if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
            value = keyword.value.value
            return value if isinstance(value, str) else None
    return None


def _imported_modules(tree: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.lineno, node.module))
    return found


def _side_effect_violations(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return []

    rel = _rel(path)
    hits: list[str] = []

    for lineno, module in _imported_modules(tree):
        if module == "lpf.scraping" or module.startswith("lpf.scraping."):
            hits.append(f"{rel}:{lineno}: import of {module}")
        if any(
            module == prefix or module.startswith(prefix + ".")
            for prefix in _NETWORK_PREFIXES
        ):
            hits.append(f"{rel}:{lineno}: network import {module}")

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node.func)
        if name in _WRITE_ATTRS:
            hits.append(f"{rel}:{node.lineno}: write call {name}()")
            continue
        if name in _NETWORK_CALLS:
            hits.append(f"{rel}:{node.lineno}: network call {name}()")
            continue
        mode = _open_mode(node)
        if mode is not None and mode in _WRITE_OPEN_MODES:
            hits.append(f"{rel}:{node.lineno}: open(..., {mode!r})")

    return hits


class TestOptaPurity:
    def test_analysis_api_does_not_reference_raw_opta_fields(self) -> None:
        """SC-009: public API and analyzers never mention ``type_id`` / ``qualifierId``."""
        violations: list[str] = []
        for path in _opta_scan_files():
            violations.extend(_opta_violations(path))
        assert not violations, "SC-009 violations found:\n" + "\n".join(violations)

    def test_opta_translator_is_out_of_scope_for_field_ban(self) -> None:
        """Raw Opta codes are allowed only under ``data/opta``."""
        assert _OPTA_DIR.is_dir()
        translator = _OPTA_DIR / "translator.py"
        assert translator.is_file()
        assert _opta_violations(translator), (
            "expected type_id/qualifierId in the Opta translator"
        )


class TestSideEffectPurity:
    def test_analysis_api_has_no_file_network_or_scrape_effects(self) -> None:
        """Principle VII / FR-019 on the public API and analyzers."""
        violations: list[str] = []
        for path in _opta_scan_files():
            violations.extend(_side_effect_violations(path))
        assert not violations, "Purity side-effect violations found:\n" + "\n".join(
            violations
        )

    def test_entire_analytics_package_has_no_writes_or_network(self) -> None:
        """FR-019: loader and models also stay offline and non-persisting."""
        violations: list[str] = []
        for path in _side_effect_scan_files():
            violations.extend(_side_effect_violations(path))
        assert not violations, "FR-019 violations found:\n" + "\n".join(violations)


def test_opta_checker_flags_a_deliberate_violation(tmp_path: Path) -> None:
    dirty = tmp_path / "dirty.py"
    dirty.write_text("if event.type_id == 16:\n    pass\n", encoding="utf-8")
    assert _opta_violations(dirty), "Opta checker missed a type_id reference"


def test_side_effect_checker_flags_savefig(tmp_path: Path) -> None:
    dirty = tmp_path / "dirty.py"
    dirty.write_text(
        textwrap.dedent(
            """\
            def persist(fig, path):
                fig.savefig(path)
            """
        ),
        encoding="utf-8",
    )
    assert _side_effect_violations(dirty), "Side-effect checker missed savefig"


def test_side_effect_checker_flags_network_import_and_urlopen(tmp_path: Path) -> None:
    dirty = tmp_path / "dirty.py"
    dirty.write_text(
        textwrap.dedent(
            """\
            import requests
            from urllib.request import urlopen

            def fetch(url):
                return urlopen(url)
            """
        ),
        encoding="utf-8",
    )
    hits = _side_effect_violations(dirty)
    assert any("network import" in hit for hit in hits), hits
    assert any("urlopen" in hit for hit in hits), hits


def test_side_effect_checker_flags_write_text(tmp_path: Path) -> None:
    dirty = tmp_path / "dirty.py"
    dirty.write_text("path.write_text('x')\n", encoding="utf-8")
    assert _side_effect_violations(dirty), "Side-effect checker missed write_text"


def test_clean_analysis_source_is_accepted(tmp_path: Path) -> None:
    clean = tmp_path / "clean.py"
    clean.write_text(
        textwrap.dedent(
            """\
            from lpf.analytics.models.canonical_event import CanonicalEvent

            def run(events: list[CanonicalEvent]) -> dict[str, int]:
                return {"n": len(events)}
            """
        ),
        encoding="utf-8",
    )
    assert not _opta_violations(clean)
    assert not _side_effect_violations(clean)


def _is_forbidden_write_target(target: object, data_root: Path) -> bool:
    path = Path(str(target))
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path
    try:
        resolved.relative_to(data_root.resolve())
        return True
    except ValueError:
        return path.suffix.lower() in _ARTIFACT_SUFFIXES


def _install_runtime_spies(
    monkeypatch: pytest.MonkeyPatch, data_root: Path
) -> list[str]:
    """Record forbidden writes and block network calls (FR-019)."""
    hits: list[str] = []

    original_write_text = Path.write_text
    original_write_bytes = Path.write_bytes
    original_open = builtins.open

    def write_text(self: Path, *args: Any, **kwargs: Any) -> Any:
        if _is_forbidden_write_target(self, data_root):
            hits.append(f"write_text({self})")
        return original_write_text(self, *args, **kwargs)

    def write_bytes(self: Path, *args: Any, **kwargs: Any) -> Any:
        if _is_forbidden_write_target(self, data_root):
            hits.append(f"write_bytes({self})")
        return original_write_bytes(self, *args, **kwargs)

    def tracking_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        mode_s = mode if isinstance(mode, str) else "r"
        if any(flag in mode_s for flag in "wax+") and _is_forbidden_write_target(
            file, data_root
        ):
            hits.append(f"open({file!r}, {mode_s!r})")
        return original_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", write_text)
    monkeypatch.setattr(Path, "write_bytes", write_bytes)
    monkeypatch.setattr(builtins, "open", tracking_open)

    def blocked_network(*args: object, **kwargs: object) -> None:
        hits.append("network")
        raise AssertionError("FR-019: analysis opened a network connection")

    import http.client
    import socket
    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", blocked_network)
    monkeypatch.setattr(socket, "create_connection", blocked_network)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", blocked_network)
    monkeypatch.setattr(http.client.HTTPSConnection, "connect", blocked_network)
    return hits


class TestRuntimePurity:
    """T072 / FR-019: stats functions neither persist nor fetch."""

    def test_five_analyses_do_not_write_or_network(
        self,
        fixture_data_root: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pytest.importorskip("pandas")

        import lpf.analytics
        from lpf.analytics.data.loader import DataLoader

        lpf.analytics.configure(data_root=fixture_data_root)
        DataLoader.get_instance().clear_cache()
        hits = _install_runtime_spies(monkeypatch, fixture_data_root)
        try:
            lpf.analytics.analyze_shots(equipo="home-team", torneo="test-torneo")
            lpf.analytics.analyze_passes(
                equipo="home-team",
                partido="test_match_001",
                torneo="test-torneo",
            )
            lpf.analytics.analyze_pass_network(
                equipo="home-team",
                partidos=["test_match_001"],
                torneo="test-torneo",
            )
            lpf.analytics.analyze_pass_heatmap(
                equipo="home-team", torneo="test-torneo"
            )
            lpf.analytics.analyze_radar(torneo="test-torneo")
            radar = lpf.analytics.plot_radar_player(
                "home-fc",
                torneo="player-radar-torneo",
                jugador="R. Striker",
            )
            radar["figure"].clf()
        finally:
            DataLoader.get_instance().clear_cache()

        assert hits == [], "FR-019 violations at runtime:\n" + "\n".join(hits)

    def test_analyze_pass_network_stays_stats_by_match_id(
        self,
        fixture_data_root: Path,
    ) -> None:
        pytest.importorskip("pandas")
        import inspect

        import lpf.analytics
        from lpf.analytics.data.loader import DataLoader

        lpf.analytics.configure(data_root=fixture_data_root)
        DataLoader.get_instance().clear_cache()
        try:
            params = inspect.signature(lpf.analytics.analyze_pass_network).parameters
            assert "partidos" in params
            assert "umbral" not in params
            stats = lpf.analytics.analyze_pass_network(
                equipo="home-team",
                partidos=["test_match_001", "test_match_002"],
                torneo="test-torneo",
            )
            assert stats["matches_aggregated"] == 2
            assert "figure" not in stats
            assert "umbral" not in stats
            assert "n_edges" not in stats
        finally:
            DataLoader.get_instance().clear_cache()

    def test_fit_xg_model_does_not_write_or_network(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pytest.importorskip("sklearn")
        from smoke.test_fit_xg_model import _write_xg_fixture

        import lpf.analytics
        from lpf.analytics.data.loader import DataLoader

        _write_xg_fixture(tmp_path)
        lpf.analytics.configure(data_root=tmp_path)
        DataLoader.get_instance().clear_cache()
        hits = _install_runtime_spies(monkeypatch, tmp_path)
        try:
            lpf.analytics.fit_xg_model(random_state=42)
        finally:
            DataLoader.get_instance().clear_cache()

        assert hits == [], "FR-019 violations at runtime:\n" + "\n".join(hits)

    def test_fit_plus_minus_does_not_write_or_network(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pytest.importorskip("sklearn")
        import shutil

        import lpf.analytics
        from lpf.analytics.data.loader import DataLoader

        src = (
            Path(__file__).resolve().parents[1]
            / "fixtures"
            / "events"
            / "plus-minus-torneo"
        )
        shutil.copytree(src, tmp_path / "events" / "plus-minus-torneo")
        lpf.analytics.configure(data_root=tmp_path)
        DataLoader.get_instance().clear_cache()
        hits = _install_runtime_spies(monkeypatch, tmp_path)
        try:
            lpf.analytics.fit_plus_minus(torneo="plus-minus-torneo", random_state=42)
        finally:
            DataLoader.get_instance().clear_cache()

        assert hits == [], "FR-019 violations at runtime:\n" + "\n".join(hits)

    def test_xt_functions_do_not_write_or_network(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pytest.importorskip("numpy")
        import shutil

        import lpf.analytics
        from lpf.analytics.data.loader import DataLoader
        from lpf.analytics.data.player_registry import PlayerRegistry
        from lpf.analytics.models.xt import N_ZONES, ThreatChain
        from lpf.core.coverage import CoverageSummary

        src = Path(__file__).resolve().parents[1] / "fixtures" / "events" / "xt-torneo"
        shutil.copytree(src, tmp_path / "events" / "xt-torneo")
        lpf.analytics.configure(data_root=tmp_path)
        DataLoader.get_instance().clear_cache()
        PlayerRegistry.get_instance()._cache.clear()
        zeros = tuple(0.0 for _ in range(N_ZONES))
        eye = tuple(
            tuple(1.0 if i == j else 0.0 for j in range(N_ZONES)) for i in range(N_ZONES)
        )
        chain = ThreatChain(
            xt=zeros,
            g=zeros,
            n_actions=tuple(0 for _ in range(N_ZONES)),
            A=eye,
            xg_source="fallback",
            xg_fingerprint="",
            n_matches=1,
            match_ids=("xt_match_001",),
            n_excluded=0,
            coverage=CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1),
        )
        hits = _install_runtime_spies(monkeypatch, tmp_path)
        try:
            lpf.analytics.fit_xt_chain()
            lpf.analytics.analyze_xt_player(
                chain, "home-fc", "xt-h01", torneo="xt-torneo", partido="xt_match_001"
            )
            lpf.analytics.analyze_xt_ranking(
                chain, "home-fc", torneo="xt-torneo", partido="xt_match_001"
            )
            surface = lpf.analytics.plot_xt_surface(chain)
            actions = lpf.analytics.plot_xt_actions(
                chain,
                "home-fc",
                torneo="xt-torneo",
                rival="away-fc",
                fecha="2026-05-01",
                jugador="xt-h01",
            )
            bars = lpf.analytics.plot_xt_ranking(
                chain,
                "home-fc",
                torneo="xt-torneo",
                rival="away-fc",
                fecha="2026-05-01",
            )
            import matplotlib.pyplot as plt

            plt.close(surface["figure"])
            plt.close(actions["figure"])
            plt.close(bars["figure"])
        finally:
            DataLoader.get_instance().clear_cache()

        assert hits == [], "FR-019 violations at runtime:\n" + "\n".join(hits)
