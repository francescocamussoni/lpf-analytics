"""Expected-threat chain: 16×12 bins, published rounding, JSON artefact.

Adaptation Notes
----------------
Singh's equal grid (192 cells), not Rudd's seven zones. ``g`` is the mean
of each real shot's xG, not the xG of the cell centre. Display uses
``ROUND_HALF_UP`` to three decimals; stored ``xt`` stays unrounded.
See ``docs/expected_threat.md``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from lpf.core.coverage import CoverageSummary

BINS_X = 16
BINS_Y = 12
N_ZONES = BINS_X * BINS_Y
PITCH_X = 120.0
PITCH_Y = 80.0
CELL_X = PITCH_X / BINS_X
CELL_Y = PITCH_Y / BINS_Y
_XG_SOURCES = frozenset({"passed", "saved", "fallback"})
_PUBLISHED = Decimal("0.0001")


def bin_index(x: float, y: float) -> int:
    """Zone index ``ix * 12 + iy`` in the acting team's attacking frame.

    ``x < 0`` and ``y < 0`` clamp to bin 0. ``x >= 120`` and ``y >= 80``
    clamp to the last bin. Origin and end of a pass use the same edges.
    """
    ix = math.floor(x / CELL_X)
    iy = math.floor(y / CELL_Y)
    ix = min(max(ix, 0), BINS_X - 1)
    iy = min(max(iy, 0), BINS_Y - 1)
    return ix * BINS_Y + iy


def round_published(value: float) -> float:
    """Three-decimal half-up rounding (0.0005 → 0.001, −0.0005 → −0.001)."""
    quantized = Decimal(str(value)).quantize(_PUBLISHED, rounding=ROUND_HALF_UP)
    return float(quantized)


def format_published(value: float) -> str:
    """Published text for a contribution, label, footer, or bar."""
    return f"{round_published(value):.4f}"


def _coverage_from_payload(raw: Any) -> CoverageSummary:
    if isinstance(raw, CoverageSummary):
        return raw
    payload = dict(raw or {})
    complete = int(payload.get("complete", 0))
    partial = int(payload.get("partial", 0))
    missing = int(payload.get("missing", 0))
    unknown = int(payload.get("unknown", 0))
    total = int(payload.get("total", complete + partial + missing + unknown))
    return CoverageSummary(
        complete=complete,
        partial=partial,
        missing=missing,
        unknown=unknown,
        total=total,
    )


def _vector(raw: Sequence[Any], size: int, *, kind: str) -> tuple[float, ...]:
    values = tuple(float(item) for item in raw)
    if len(values) != size:
        raise ValueError(f"{kind} must have length {size}, got {len(values)}")
    return values


def _int_vector(raw: Sequence[Any], size: int) -> tuple[int, ...]:
    values = tuple(int(item) for item in raw)
    if len(values) != size:
        raise ValueError(f"n_actions must have length {size}, got {len(values)}")
    return values


@dataclass(frozen=True)
class ThreatChain:
    """Fitted zone values. Loading this object does not solve the system again."""

    xt: tuple[float, ...]
    g: tuple[float, ...]
    n_actions: tuple[int, ...]
    A: tuple[tuple[float, ...], ...]
    xg_source: str
    xg_fingerprint: str
    n_matches: int
    match_ids: tuple[str, ...]
    n_excluded: int
    coverage: CoverageSummary
    bins_x: int = BINS_X
    bins_y: int = BINS_Y
    version: int = 1

    def __post_init__(self) -> None:
        if self.version != 1:
            raise ValueError(f"unsupported expected-threat chain version {self.version}")
        if self.bins_x != BINS_X or self.bins_y != BINS_Y:
            raise ValueError(f"grid must be {BINS_X}×{BINS_Y}, got {self.bins_x}×{self.bins_y}")
        if self.xg_source not in _XG_SOURCES:
            raise ValueError(
                f"xg_source must be one of {sorted(_XG_SOURCES)}, got {self.xg_source!r}"
            )
        object.__setattr__(self, "xt", _vector(self.xt, N_ZONES, kind="xt"))
        object.__setattr__(self, "g", _vector(self.g, N_ZONES, kind="g"))
        object.__setattr__(self, "n_actions", _int_vector(self.n_actions, N_ZONES))
        rows = tuple(tuple(float(value) for value in row) for row in self.A)
        if len(rows) != N_ZONES or any(len(row) != N_ZONES for row in rows):
            raise ValueError(f"A must be {N_ZONES}×{N_ZONES}")
        object.__setattr__(self, "A", rows)
        object.__setattr__(self, "match_ids", tuple(str(item) for item in self.match_ids))
        object.__setattr__(self, "xg_fingerprint", str(self.xg_fingerprint))

    def to_dict(self) -> dict[str, Any]:
        """JSON version 1. ``xt`` is unrounded. ``A`` is included for audit."""
        return {
            "version": self.version,
            "bins_x": self.bins_x,
            "bins_y": self.bins_y,
            "xt": list(self.xt),
            "g": list(self.g),
            "n_actions": list(self.n_actions),
            "A": [list(row) for row in self.A],
            "xg_source": self.xg_source,
            "xg_fingerprint": self.xg_fingerprint,
            "n_matches": self.n_matches,
            "match_ids": list(self.match_ids),
            "n_excluded": self.n_excluded,
            "coverage": {
                "complete": self.coverage.complete,
                "partial": self.coverage.partial,
                "missing": self.coverage.missing,
                "unknown": self.coverage.unknown,
                "total": self.coverage.total,
            },
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> ThreatChain:
        """Rebuild a chain from JSON. Does not solve ``(I - A) xt = g`` again."""
        return cls(
            version=int(payload.get("version", 1)),
            bins_x=int(payload.get("bins_x", BINS_X)),
            bins_y=int(payload.get("bins_y", BINS_Y)),
            xt=payload["xt"],
            g=payload["g"],
            n_actions=payload["n_actions"],
            A=payload["A"],
            xg_source=str(payload["xg_source"]),
            xg_fingerprint=str(payload.get("xg_fingerprint") or ""),
            n_matches=int(payload["n_matches"]),
            match_ids=tuple(payload.get("match_ids") or ()),
            n_excluded=int(payload.get("n_excluded", 0)),
            coverage=_coverage_from_payload(payload.get("coverage")),
        )
