"""Action-based expected threat artefact.

Adaptation Notes
----------------
Two-step Soccermatics-style values (P(shot_end) * E[xG|features]) with the
product's packaged xG as the shot label. Pass type is a single exclusive
label. Version 1 bundles. Wrong versions raise and do not load estimators.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib

from lpf.core.coverage import CoverageSummary

ACTION_XT_VERSION = 1
PASS_TYPE_PRIORITY = ("cross", "through_ball", "long_ball", "simple")


@dataclass
class ActionThreatModel:
    """Fitted two-step action-threat model. Loading does not refit."""

    version: int
    winner: str
    feature_names: tuple[str, ...]
    shot_classifier: Any
    xg_regressor: Any
    importance: tuple[dict[str, float | str], ...]
    metrics: dict[str, float]
    n_matches: int
    n_excluded: int
    n_chains: int
    n_actions: int
    xg_source: str
    coverage: CoverageSummary
    random_state: int = 42
    pass_type_priority: tuple[str, ...] = PASS_TYPE_PRIORITY
    _extra: dict[str, Any] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if self.version != ACTION_XT_VERSION:
            raise ValueError(
                f"unsupported action-threat model version {self.version}; "
                f"expected {ACTION_XT_VERSION}"
            )
        if not self.feature_names:
            raise ValueError("action-threat model requires feature_names")
        if self.shot_classifier is None or self.xg_regressor is None:
            raise ValueError("action-threat model requires fitted estimators")

    def bundle_parts(self, estimators_name: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """JSON payload and the two estimators. Does not touch disk."""
        meta = {
            "version": self.version,
            "winner": self.winner,
            "feature_names": list(self.feature_names),
            "importance": [dict(item) for item in self.importance],
            "metrics": dict(self.metrics),
            "n_matches": self.n_matches,
            "n_excluded": self.n_excluded,
            "n_chains": self.n_chains,
            "n_actions": self.n_actions,
            "xg_source": self.xg_source,
            "coverage": {
                "complete": self.coverage.complete,
                "partial": self.coverage.partial,
                "missing": self.coverage.missing,
                "unknown": self.coverage.unknown,
                "total": self.coverage.total,
            },
            "random_state": self.random_state,
            "pass_type_priority": list(self.pass_type_priority),
            "estimators": estimators_name,
        }
        estimators = {
            "shot_classifier": self.shot_classifier,
            "xg_regressor": self.xg_regressor,
        }
        return meta, estimators

    def to_bundle(self, path: Path | str) -> Path:
        """Write JSON sidecar + joblib estimators next to ``path`` stem."""
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.name == "action_xt.json":
            meta_path = destination
            est_path = destination.with_name("action_xt.joblib")
        else:
            stem = destination.with_suffix("")
            meta_path = Path(str(stem) + ".action_xt.json")
            est_path = Path(str(stem) + ".action_xt.joblib")
        meta, estimators = self.bundle_parts(est_path.name)
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        joblib.dump(estimators, est_path)
        if destination.suffix and destination != meta_path:
            destination.write_text(json.dumps({"meta": meta_path.name}), encoding="utf-8")
        return meta_path

    @classmethod
    def from_bundle(cls, path: Path | str) -> ActionThreatModel:
        """Load from a ``.action_xt.json`` path or a pointer JSON."""
        source = Path(path)
        if not source.is_file():
            raise ValueError(f"action-threat model not found: {source}")
        payload = json.loads(source.read_text(encoding="utf-8"))
        if "meta" in payload and "version" not in payload:
            meta_path = source.parent / payload["meta"]
            payload = json.loads(meta_path.read_text(encoding="utf-8"))
            source = meta_path
        version = int(payload.get("version", -1))
        if version != ACTION_XT_VERSION:
            raise ValueError(
                f"unsupported action-threat model version {version}; "
                f"expected {ACTION_XT_VERSION}"
            )
        est_name = payload.get("estimators")
        if not est_name:
            raise ValueError("action-threat model JSON missing estimators")
        est_path = source.parent / est_name
        estimators = joblib.load(est_path)
        cov = payload.get("coverage") or {}
        complete = int(cov.get("complete", 0))
        partial = int(cov.get("partial", 0))
        missing = int(cov.get("missing", 0))
        unknown = int(cov.get("unknown", 0))
        total = int(cov.get("total", complete + partial + missing + unknown))
        coverage = CoverageSummary(
            complete=complete,
            partial=partial,
            missing=missing,
            unknown=unknown,
            total=total,
        )
        return cls(
            version=version,
            winner=str(payload["winner"]),
            feature_names=tuple(payload["feature_names"]),
            shot_classifier=estimators["shot_classifier"],
            xg_regressor=estimators["xg_regressor"],
            importance=tuple(payload.get("importance") or ()),
            metrics=dict(payload.get("metrics") or {}),
            n_matches=int(payload["n_matches"]),
            n_excluded=int(payload["n_excluded"]),
            n_chains=int(payload["n_chains"]),
            n_actions=int(payload["n_actions"]),
            xg_source=str(payload["xg_source"]),
            coverage=coverage,
            random_state=int(payload.get("random_state", 42)),
            pass_type_priority=tuple(
                payload.get("pass_type_priority") or PASS_TYPE_PRIORITY
            ),
        )
