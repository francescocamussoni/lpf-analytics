"""Dual human/JSON renderer for the unified CLI (T036, FR-008b, R8).

With ``--json``, stdout is exclusively one JSON document using the contract
envelope.  Progress, warnings and errors always go to stderr.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from dataclasses import asdict
from enum import Enum
from pathlib import Path
from typing import Any, TextIO

from lpf.core.config import DataRootOrigin, DataRootResolution, get_data_root
from lpf.core.coverage import CoverageSummary

_ALWAYS_KEYS = ("command", "status", "data_root", "selectors", "result")
_ORIGIN_VALUES = frozenset(origin.value for origin in DataRootOrigin)


def data_root_field(
    resolution: DataRootResolution | None = None,
) -> dict[str, str]:
    """Return the contract ``data_root`` object (T050 / contracts/cli.md).

    Every JSON envelope includes this object: an absolute ``path`` and the
    cascade ``origin`` (``explicit``, ``environment``, or ``default``).
    """
    resolved = resolution if resolution is not None else get_data_root()
    origin = (
        resolved.origin.value
        if isinstance(resolved.origin, Enum)
        else str(resolved.origin)
    )
    if origin not in _ORIGIN_VALUES:
        raise ValueError(
            f"data_root.origin must be one of {sorted(_ORIGIN_VALUES)}, got {origin!r}"
        )
    return {"path": str(resolved.path), "origin": origin}


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, CoverageSummary):
        return asdict(value)
    if isinstance(value, DataRootResolution):
        return data_root_field(value)
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)


def _coverage_dict(coverage: CoverageSummary | Mapping[str, Any]) -> dict[str, int]:
    raw = asdict(coverage) if isinstance(coverage, CoverageSummary) else dict(coverage)
    return {
        "complete": int(raw.get("complete", 0)),
        "partial": int(raw.get("partial", 0)),
        "missing": int(raw.get("missing", 0)),
        "unknown": int(raw.get("unknown", 0)),
        "total": int(raw.get("total", 0)),
    }


def _normalize_selectors(selectors: Mapping[str, Any]) -> dict[str, Any]:
    return {str(key): _json_safe(value) for key, value in selectors.items()}


def _split_result_coverage(
    result: Mapping[str, Any] | None,
) -> tuple[dict[str, Any], CoverageSummary | Mapping[str, Any] | None]:
    """Return ``(result without coverage, coverage)`` when the stats dict carries it."""
    payload = dict(result or {})
    extracted = payload.pop("coverage", None)
    return payload, extracted


def build_envelope(
    *,
    command: str,
    status: str = "ok",
    selectors: Mapping[str, Any] | None = None,
    result: Mapping[str, Any] | None = None,
    coverage: CoverageSummary | Mapping[str, Any] | None = None,
    output_path: str | Path | None = None,
    data_root: DataRootResolution | None = None,
) -> dict[str, Any]:
    """Build the contract envelope.

    Commands that aggregate matches declare ``coverage`` at the envelope
    level (FR-015a, contracts/cli.md).  If *coverage* is omitted but the
    ``result`` mapping still has a ``coverage`` key (the ``analyze_*``
    TypedDicts), that value is promoted and stripped from ``result``.
    ``output_path`` is omitted when no artefact was written.
    """
    if status not in {"ok", "error"}:
        raise ValueError(f"status must be 'ok' or 'error', got {status!r}")

    result_payload, result_coverage = _split_result_coverage(result)
    if coverage is None:
        coverage = result_coverage

    resolution = data_root if data_root is not None else get_data_root()
    payload: dict[str, Any] = {
        "command": command,
        "status": status,
        "data_root": data_root_field(resolution),
        "selectors": _normalize_selectors(selectors or {}),
        "result": _json_safe(result_payload),
    }
    if coverage is not None:
        payload["coverage"] = _coverage_dict(coverage)
    if output_path is not None:
        payload["output_path"] = str(output_path)
    return payload


def emit_stderr(message: str, *, stream: TextIO | None = None) -> None:
    """Write a progress, warning or error line to stderr."""
    print(message, file=stream or sys.stderr)


def render_human(payload: Mapping[str, Any], *, stream: TextIO | None = None) -> None:
    """Write a readable summary of *payload* to stdout."""
    out = stream or sys.stdout
    print(f"{payload.get('command', '')}", file=out)
    print(f"status: {payload.get('status', '')}", file=out)

    data_root = payload.get("data_root") or {}
    if isinstance(data_root, Mapping):
        print(
            f"data_root: {data_root.get('path', '')} ({data_root.get('origin', '')})",
            file=out,
        )

    selectors = payload.get("selectors") or {}
    if isinstance(selectors, Mapping) and selectors:
        parts = [
            f"{key}={value if value is not None else 'null'}"
            for key, value in selectors.items()
        ]
        print("selectors: " + " ".join(parts), file=out)

    coverage = payload.get("coverage")
    if isinstance(coverage, Mapping):
        print(
            "coverage: "
            f"complete={coverage.get('complete', 0)} "
            f"partial={coverage.get('partial', 0)} "
            f"missing={coverage.get('missing', 0)} "
            f"unknown={coverage.get('unknown', 0)} "
            f"total={coverage.get('total', 0)}",
            file=out,
        )

    if payload.get("output_path"):
        print(f"output: {payload['output_path']}", file=out)

    result = payload.get("result") or {}
    if isinstance(result, Mapping) and result:
        print("result:", file=out)
        for key, value in result.items():
            print(f"  {key}: {value}", file=out)


def render_json(payload: Mapping[str, Any], *, stream: TextIO | None = None) -> None:
    """Write *payload* as a single JSON document on stdout."""
    print(
        json.dumps(_json_safe(dict(payload)), ensure_ascii=False, indent=2),
        file=stream or sys.stdout,
    )


def render(
    payload: Mapping[str, Any],
    *,
    json_mode: bool,
    stdout: TextIO | None = None,
) -> None:
    """Render *payload* in human or JSON mode."""
    missing = [key for key in _ALWAYS_KEYS if key not in payload]
    if missing:
        raise ValueError(f"envelope missing required keys: {missing}")
    if json_mode:
        render_json(payload, stream=stdout)
        return
    render_human(payload, stream=stdout)
