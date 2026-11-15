"""Immutable plus-minus artefact (coefficients, not a sklearn estimator).

Adaptation Notes
----------------
Gelade and Hvattum (2020) analyse the Pantuso and Hvattum (2019) plus-minus.
``ratings`` stores ``f_AUX(p, T, 1)`` (base coefficient plus age at the last
kickoff). ``betas`` stores the base coefficients. Competition adjustment is
omitted. See ``docs/plus_minus.md``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from lpf.core.coverage import CoverageSummary

_SEARCH_MODES = frozenset({"match_logit", "paper_default"})


def _four_tuple(raw: Any) -> tuple[float, float, float, float]:
    values = [float(item) for item in list(raw)]
    if len(values) != 4:
        raise ValueError(f"red-card coefficients must have length 4, got {len(values)}")
    return (values[0], values[1], values[2], values[3])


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


@dataclass(frozen=True)
class PlusMinusModel:
    """Fitted plus-minus coefficients and the coverage of the fit scope."""

    scope: str
    lambda_: float
    lambda_search: str
    lambda_domain: tuple[float, float]
    home_advantage: float
    ratings: Mapping[str, float]
    minutes: Mapping[str, float]
    random_state: int
    coverage: CoverageSummary
    n_matches: int
    n_segments: int
    n_players: int
    betas: Mapping[str, float] = field(default_factory=dict)
    age_curve: Mapping[str, float] = field(default_factory=dict)
    red_home: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    red_away: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    evaluated_at: str = ""
    paper_lambda_loss: float | None = None

    def __post_init__(self) -> None:
        if self.lambda_search not in _SEARCH_MODES:
            raise ValueError(
                f"lambda_search must be one of {sorted(_SEARCH_MODES)}, "
                f"got {self.lambda_search!r}"
            )
        object.__setattr__(self, "ratings", dict(self.ratings))
        object.__setattr__(self, "minutes", dict(self.minutes))
        object.__setattr__(self, "betas", {str(key): float(value) for key, value in dict(self.betas).items()})
        object.__setattr__(
            self,
            "age_curve",
            {str(key): float(value) for key, value in dict(self.age_curve).items()},
        )
        object.__setattr__(self, "red_home", _four_tuple(self.red_home))
        object.__setattr__(self, "red_away", _four_tuple(self.red_away))

    def is_publicable(self, player_id: str) -> bool:
        return float(self.minutes.get(player_id, 0.0)) >= 540.0

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly payload (ids and floats, never a pickled estimator)."""
        return {
            "version": 1,
            "scope": self.scope,
            "lambda_": self.lambda_,
            "lambda_search": self.lambda_search,
            "lambda_domain": list(self.lambda_domain),
            "home_advantage": self.home_advantage,
            "ratings": dict(self.ratings),
            "minutes": dict(self.minutes),
            "random_state": self.random_state,
            "coverage": {
                "complete": self.coverage.complete,
                "partial": self.coverage.partial,
                "missing": self.coverage.missing,
                "unknown": self.coverage.unknown,
                "total": self.coverage.total,
            },
            "n_matches": self.n_matches,
            "n_segments": self.n_segments,
            "n_players": self.n_players,
            "betas": dict(self.betas),
            "age_curve": dict(self.age_curve),
            "red_home": list(self.red_home),
            "red_away": list(self.red_away),
            "evaluated_at": self.evaluated_at,
            "paper_lambda_loss": self.paper_lambda_loss,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> PlusMinusModel:
        version = int(payload.get("version", -1))
        if version != 1:
            raise ValueError(
                f"unsupported plus-minus model version {version}; expected 1"
            )
        domain = payload["lambda_domain"]
        return cls(
            scope=str(payload["scope"]),
            lambda_=float(payload["lambda_"]),
            lambda_search=str(payload["lambda_search"]),
            lambda_domain=(float(domain[0]), float(domain[1])),
            home_advantage=float(payload["home_advantage"]),
            ratings={str(key): float(value) for key, value in dict(payload["ratings"]).items()},
            minutes={str(key): float(value) for key, value in dict(payload["minutes"]).items()},
            random_state=int(payload["random_state"]),
            coverage=_coverage_from_payload(payload.get("coverage")),
            n_matches=int(payload["n_matches"]),
            n_segments=int(payload["n_segments"]),
            n_players=int(payload["n_players"]),
            betas={str(key): float(value) for key, value in dict(payload["betas"]).items()},
            age_curve={
                str(key): float(value) for key, value in dict(payload["age_curve"]).items()
            },
            red_home=_four_tuple(payload["red_home"]),
            red_away=_four_tuple(payload["red_away"]),
            evaluated_at=str(payload["evaluated_at"]),
            paper_lambda_loss=(
                None
                if payload["paper_lambda_loss"] is None
                else float(payload["paper_lambda_loss"])
            ),
        )
