"""Position expected threat: 16×12 bins, published rounding, JSON artefact.

Adaptation Notes
----------------
16×12 on the product's 105×68 metre frame. JSON version 3. Display uses
``ROUND_HALF_UP`` to three decimals; stored ``xt`` stays unrounded. Versions 1
and 2 are rejected and do not fill cells. ``goal_probability`` is the mean
packaged xG of the shots in the zone. See ``docs/expected_threat.md``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.core.coverage import CoverageSummary

BINS_X = 16
BINS_Y = 12
N_ZONES = BINS_X * BINS_Y
PITCH_X = PITCH_LENGTH
PITCH_Y = PITCH_WIDTH
CELL_X = PITCH_X / BINS_X
CELL_Y = PITCH_Y / BINS_Y
_PUBLISHED = Decimal("0.001")


def zone_index(x: float, y: float) -> int | None:
    """Return ``ix * 12 + iy``, or ``None`` when the point is off the pitch.

    ``x == 105`` and ``y == 68`` belong to the last bin. A coordinate below 0
    or past the far edge is rejected and is not clamped into a cell.
    """
    if not math.isfinite(x) or not math.isfinite(y):
        return None
    if x < 0 or y < 0 or x > PITCH_X or y > PITCH_Y:
        return None
    ix = BINS_X - 1 if x == PITCH_X else math.floor(x / CELL_X)
    iy = BINS_Y - 1 if y == PITCH_Y else math.floor(y / CELL_Y)
    if ix < 0 or iy < 0 or ix >= BINS_X or iy >= BINS_Y:
        return None
    return int(ix * BINS_Y + iy)


def round_published(value: float) -> float:
    """Three-decimal half-up rounding (0.0005 → 0.001, −0.0005 → −0.001)."""
    quantized = Decimal(str(value)).quantize(_PUBLISHED, rounding=ROUND_HALF_UP)
    return float(quantized)


def format_published(value: float) -> str:
    """Published text at three decimals, half-up."""
    return f"{round_published(value):.3f}"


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


def _int_vector(raw: Sequence[Any], size: int, *, kind: str) -> tuple[int, ...]:
    values = tuple(int(item) for item in raw)
    if len(values) != size:
        raise ValueError(f"{kind} must have length {size}, got {len(values)}")
    return values


def _matrix(raw: Sequence[Any]) -> tuple[tuple[float, ...], ...]:
    rows = tuple(tuple(float(value) for value in row) for row in raw)
    if len(rows) != N_ZONES or any(len(row) != N_ZONES for row in rows):
        raise ValueError(f"matrix must be {N_ZONES}×{N_ZONES}")
    return rows


def _coverage_dict(coverage: CoverageSummary) -> dict[str, int]:
    return {
        "complete": coverage.complete,
        "partial": coverage.partial,
        "missing": coverage.missing,
        "unknown": coverage.unknown,
        "total": coverage.total,
    }


@dataclass(frozen=True)
class ThreatSurface:
    """Position expected threat after five updates. Loading does not iterate again."""

    xt: tuple[float, ...]
    move_probability: tuple[float, ...]
    shot_probability: tuple[float, ...]
    goal_probability: tuple[float, ...]
    transition: tuple[tuple[float, ...], ...]
    move_count: tuple[int, ...]
    shot_count: tuple[int, ...]
    goal_count: tuple[int, ...]
    n_matches: int
    match_ids: tuple[str, ...]
    n_excluded: int
    coverage: CoverageSummary
    bins_x: int = BINS_X
    bins_y: int = BINS_Y
    iterations: int = 5
    version: int = 3

    def __post_init__(self) -> None:
        if self.version != 3:
            raise ValueError(f"unsupported expected-threat surface version {self.version}")
        if self.iterations != 5:
            raise ValueError(f"iterations must be 5, got {self.iterations}")
        if self.bins_x != BINS_X or self.bins_y != BINS_Y:
            raise ValueError(f"grid must be {BINS_X}×{BINS_Y}, got {self.bins_x}×{self.bins_y}")
        object.__setattr__(self, "xt", _vector(self.xt, N_ZONES, kind="xt"))
        object.__setattr__(self, "move_probability", _vector(self.move_probability, N_ZONES, kind="move_probability"))
        object.__setattr__(self, "shot_probability", _vector(self.shot_probability, N_ZONES, kind="shot_probability"))
        object.__setattr__(self, "goal_probability", _vector(self.goal_probability, N_ZONES, kind="goal_probability"))
        object.__setattr__(self, "transition", _matrix(self.transition))
        object.__setattr__(self, "move_count", _int_vector(self.move_count, N_ZONES, kind="move_count"))
        object.__setattr__(self, "shot_count", _int_vector(self.shot_count, N_ZONES, kind="shot_count"))
        object.__setattr__(self, "goal_count", _int_vector(self.goal_count, N_ZONES, kind="goal_count"))
        object.__setattr__(self, "match_ids", tuple(str(item) for item in self.match_ids))

    def to_dict(self) -> dict[str, Any]:
        """JSON version 3. Probabilities and ``xt`` stay unrounded."""
        return {
            "version": self.version,
            "bins_x": self.bins_x,
            "bins_y": self.bins_y,
            "iterations": self.iterations,
            "xt": list(self.xt),
            "move_probability": list(self.move_probability),
            "shot_probability": list(self.shot_probability),
            "goal_probability": list(self.goal_probability),
            "transition": [list(row) for row in self.transition],
            "move_count": list(self.move_count),
            "shot_count": list(self.shot_count),
            "goal_count": list(self.goal_count),
            "n_matches": self.n_matches,
            "match_ids": list(self.match_ids),
            "n_excluded": self.n_excluded,
            "coverage": _coverage_dict(self.coverage),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> ThreatSurface:
        """Rebuild a surface from JSON. Versions other than 3 are rejected."""
        version = int(payload.get("version", 0))
        if version != 3:
            raise ValueError(
                f"unsupported expected-threat surface version {version}; expected 3"
            )
        if "transition" not in payload:
            raise ValueError("expected-threat surface version 3 requires transition")
        return cls(
            version=version,
            bins_x=int(payload.get("bins_x", BINS_X)),
            bins_y=int(payload.get("bins_y", BINS_Y)),
            iterations=int(payload.get("iterations", 5)),
            xt=payload["xt"],
            move_probability=payload["move_probability"],
            shot_probability=payload["shot_probability"],
            goal_probability=payload["goal_probability"],
            transition=payload["transition"],
            move_count=payload["move_count"],
            shot_count=payload["shot_count"],
            goal_count=payload["goal_count"],
            n_matches=int(payload["n_matches"]),
            match_ids=tuple(payload.get("match_ids") or ()),
            n_excluded=int(payload.get("n_excluded", 0)),
            coverage=_coverage_from_payload(payload.get("coverage")),
        )
