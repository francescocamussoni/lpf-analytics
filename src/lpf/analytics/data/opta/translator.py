"""Opta F24 to CanonicalEvent translation."""

from __future__ import annotations

import logging
from typing import Any

from lpf.analytics.data.opta.event_types import SHOT_TYPE_IDS, EventTypeRegistry
from lpf.analytics.data.opta.qualifiers import (
    QualifierMap,
    to_statsbomb_x,
    to_statsbomb_y,
)
from lpf.analytics.models.canonical_event import CanonicalEvent

# Opta occasionally reports coordinates marginally outside the 0-100 grid for
# events resolved at the touchline. Anything within this margin is clamped
# silently; larger excursions are logged as data-quality warnings.
_COORD_TOLERANCE = 5.0
_CARD_RANK = {"yellow": 1, "second_yellow": 2, "red": 3}
logger = logging.getLogger(__name__)


class OptaTranslator:
    """
    Translate raw Opta F24 event dicts into ``CanonicalEvent`` instances.

    Adaptation Notes
    ----------------
    Reference data providers: StatsBomb (named JSON fields) and WyScout (string
    type codes). Opta uses numeric event and qualifier codes.
    Coordinates are converted from 0–100 percentage space to StatsBomb
    120 × 80 yards. The y axis is flipped during conversion because Opta's
    origin is the bottom-left corner and StatsBomb's is the top-left.

    Opta reports coordinates in the acting team's attacking frame: ``x=100`` is
    always the goal that team is attacking, in either half. No period-based
    flipping is required.
    """

    def translate(self, raw: dict[str, Any]) -> CanonicalEvent:
        """
        Translate one raw Opta event dict to a ``CanonicalEvent``.

        Parameters
        ----------
        raw : dict
            A single event object from ``*.events.json``.

        Returns
        -------
        CanonicalEvent
            Normalised event in StatsBomb coordinate space.

        """
        type_id = int(raw["type_id"])
        type_name, default_outcome = EventTypeRegistry.lookup(type_id)

        raw_x_val = raw.get("x")
        raw_y_val = raw.get("y")
        located = raw_x_val is not None and raw_y_val is not None
        raw_x = float(raw_x_val) if raw_x_val is not None else 0.0
        raw_y = float(raw_y_val) if raw_y_val is not None else 0.0
        x, y = self._normalise_coords(raw_x, raw_y, raw.get("event_id"))

        decoded: dict[str, Any] = {}
        card: str | None = None
        for qualifier in raw.get("qualifiers", []):
            qid = qualifier.get("qualifierId")
            if qid is None:
                continue
            result = QualifierMap.decode(int(qid), qualifier.get("value"))
            if result is None:
                continue
            attr_name, value = result
            if attr_name == "card":
                label = str(value)
                if card is None or _CARD_RANK[label] > _CARD_RANK[card]:
                    card = label
            else:
                decoded[attr_name] = value

        own_goal = bool(decoded.get("own_goal", False))
        blocked = bool(decoded.get("blocked", False))

        return CanonicalEvent(
            event_id=str(raw["event_id"]),
            seq=int(raw.get("seq", 0)),
            period=int(raw.get("period", 0)),
            minute=int(raw.get("minute", 0)),
            second=int(raw.get("second", 0)),
            type_name=type_name,
            raw_type_id=type_id,
            outcome=self._resolve_outcome(raw, type_id, default_outcome, own_goal, blocked),
            team_id=str(raw.get("team_id", "")),
            player_id=raw.get("player_id"),
            x=x,
            y=y,
            end_x=decoded.get("end_x"),
            end_y=decoded.get("end_y"),
            body_part=self._resolve_body_part(decoded),
            fast_break=bool(decoded.get("fast_break", False)),
            on_target=self._resolve_on_target(type_id, own_goal, blocked),
            head_pass=bool(decoded.get("head_pass", False)),
            from_set_piece=bool(
                decoded.get("free_kick_taken", False)
                or decoded.get("corner_taken", False)
                or decoded.get("set_piece", False)
                or decoded.get("from_corner", False)
                or decoded.get("throw_in", False)
                or decoded.get("direct_free_kick", False)
            ),
            own_goal=own_goal,
            blocked=blocked,
            is_penalty=bool(decoded.get("penalty", False)),
            located=located,
            involved_player_ids=self._involved_player_ids(type_name, decoded),
            assist=bool(decoded.get("assist", False)),
            intentional_assist=bool(decoded.get("intentional_assist", False)),
            cross=bool(decoded.get("cross", False)),
            long_ball=bool(decoded.get("long_ball", False)),
            through_ball=bool(decoded.get("through_ball", False)),
            related_event_id=(
                str(decoded["related_event_id"])
                if decoded.get("related_event_id")
                else None
            ),
            card=card,
            shot_situation=self._resolve_shot_situation(type_id, decoded),
            foot=self._resolve_foot(decoded),
        )

    def _normalise_coords(
        self, raw_x: float, raw_y: float, event_id: Any
    ) -> tuple[float, float]:
        clamped_x = max(0.0, min(100.0, raw_x))
        clamped_y = max(0.0, min(100.0, raw_y))
        drift = max(abs(clamped_x - raw_x), abs(clamped_y - raw_y))
        if drift > _COORD_TOLERANCE:
            logger.warning(
                "Clamped out-of-range coordinates for event_id=%s: (%.2f, %.2f)",
                event_id,
                raw_x,
                raw_y,
            )
        return to_statsbomb_x(clamped_x), to_statsbomb_y(clamped_y)

    @staticmethod
    def _resolve_outcome(
        raw: dict[str, Any],
        type_id: int,
        default_outcome: str | None,
        own_goal: bool,
        blocked: bool,
    ) -> str | None:
        """Derive a canonical outcome label for one event."""
        if type_id in SHOT_TYPE_IDS:
            if type_id == 16:
                return "own_goal" if own_goal else "goal"
            if type_id == 15:
                return "blocked" if blocked else "saved"
            return default_outcome

        raw_block = raw.get("raw") or {}
        outcome_val = raw.get("outcome", raw_block.get("outcome"))
        if outcome_val is not None:
            return "success" if int(outcome_val) == 1 else "fail"

        return default_outcome

    @staticmethod
    def _resolve_on_target(type_id: int, own_goal: bool, blocked: bool) -> bool | None:
        """Return whether an attempt was on target, or ``None`` for non-shots."""
        if type_id == 16:
            return not own_goal
        if type_id == 15:
            return not blocked
        if type_id in SHOT_TYPE_IDS:
            return False
        return None

    @staticmethod
    def _resolve_shot_situation(type_id: int, decoded: dict[str, Any]) -> str | None:
        """Map Opta pattern qualifiers to one shot situation.

        Priority when more than one flag is present: penalty, direct free
        kick, corner, set piece, fast break, then open play. Non-shots stay
        unset. A shot with no pattern qualifier is open play.
        """
        if type_id not in SHOT_TYPE_IDS:
            return None
        if decoded.get("penalty"):
            return "penalty"
        if decoded.get("direct_free_kick"):
            return "direct_free_kick"
        if decoded.get("from_corner"):
            return "from_corner"
        if decoded.get("set_piece"):
            return "set_piece"
        if decoded.get("fast_break"):
            return "fast_break"
        return "open_play"

    @staticmethod
    def _resolve_foot(decoded: dict[str, Any]) -> str | None:
        if decoded.get("left_foot"):
            return "left"
        if decoded.get("right_foot"):
            return "right"
        return None

    @staticmethod
    def _resolve_body_part(decoded: dict[str, Any]) -> str | None:
        if decoded.get("head"):
            return "head"
        if decoded.get("right_foot") or decoded.get("left_foot"):
            return "foot"
        if decoded.get("other_body_part"):
            return "other"
        return None

    @staticmethod
    def _involved_player_ids(type_name: str, decoded: dict[str, Any]) -> tuple[str, ...]:
        """Starting XI on ``team_setup`` only; other types stay empty.

        Qualifier 30 is the listed squad (often 18–23). Qualifier 131 marks
        formation slots: 1–11 starters, 0 bench. Without 131, keep 30 as-is
        (test fixtures with exactly eleven ids).
        """
        if type_name != "team_setup":
            return ()
        ids = decoded.get("involved_player_ids") or ()
        if not ids:
            return ()
        slots = decoded.get("formation_slots") or ()
        if slots:
            return tuple(
                player_id
                for player_id, slot in zip(ids, slots, strict=False)
                if slot > 0
            )
        return tuple(ids)
