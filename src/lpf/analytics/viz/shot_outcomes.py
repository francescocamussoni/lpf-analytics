"""Classify genuine attempts into Spanish shot-map legend categories."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from lpf.analytics.analysis.shots import ShotAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent

ShotOutcomeCategory = Literal[
    "goles",
    "al_arco",
    "palos",
    "bloqueados",
    "desviados",
]


class ShotOutcomeClassifier:
    """Map ``CanonicalEvent`` shot outcomes to legend categories.

    Operates on events already filtered by ``ShotAnalyzer._select_shots``.
    Goals are never counted as "Al arco".
    """

    def select_shots(self, events: Iterable[CanonicalEvent]) -> list[CanonicalEvent]:
        """Return genuine attempts (own goals excluded)."""
        return ShotAnalyzer._select_shots(list(events))

    def classify(self, event: CanonicalEvent) -> ShotOutcomeCategory:
        """Return the legend category for one genuine attempt."""
        outcome = event.outcome or "miss"
        if outcome == "goal":
            return "goles"
        if outcome == "post":
            return "palos"
        if outcome == "blocked" or event.blocked:
            return "bloqueados"
        if outcome == "saved" or (event.on_target and outcome != "goal"):
            return "al_arco"
        return "desviados"
