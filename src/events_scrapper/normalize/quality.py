"""Compare match summary facts against the event series."""

from __future__ import annotations

from typing import Any

from events_scrapper.normalize.events import extract_raw_events

# Opta / Perform standard type ids (soccerdata matchevent).
GOAL_TYPE_ID = 16
CARD_TYPE_ID = 17
PLAYER_OFF_TYPE_ID = 18
PLAYER_ON_TYPE_ID = 19

# Qualifier ids for card colour (Opta).
YELLOW_CARD_QUALIFIER_IDS = {31}
RED_CARD_QUALIFIER_IDS = {32, 33, 34, 35}


def _qualifier_ids(event: dict[str, Any]) -> set[int]:
    ids: set[int] = set()
    for item in event.get("qualifier") or event.get("qualifiers") or []:
        if not isinstance(item, dict):
            continue
        qid = item.get("qualifierId")
        if qid is not None:
            try:
                ids.add(int(qid))
            except (TypeError, ValueError):
                pass
    return ids


def count_goals_in_series(raw_events: list[dict[str, Any]]) -> int:
    return sum(1 for e in raw_events if e.get("typeId") == GOAL_TYPE_ID)


def count_cards_in_series(raw_events: list[dict[str, Any]]) -> tuple[int, int]:
    yellow = 0
    red = 0
    for event in raw_events:
        if event.get("typeId") != CARD_TYPE_ID:
            continue
        qids = _qualifier_ids(event)
        if qids & RED_CARD_QUALIFIER_IDS:
            red += 1
        elif qids & YELLOW_CARD_QUALIFIER_IDS:
            yellow += 1
        else:
            yellow += 1
    return yellow, red


def count_substitutions_in_series(raw_events: list[dict[str, Any]]) -> int:
    offs = sum(1 for e in raw_events if e.get("typeId") == PLAYER_OFF_TYPE_ID)
    ons = sum(1 for e in raw_events if e.get("typeId") == PLAYER_ON_TYPE_ID)
    if offs or ons:
        return max(offs, ons)
    return 0


def _summary_lists(payload: dict[str, Any]) -> tuple[int, int, int, int, int]:
    """Return (goals, yellow_cards, red_cards, subs, total_score_goals)."""
    live_data = payload.get("liveData") or {}
    goals = live_data.get("goal") or []
    cards = live_data.get("card") or []
    subs = live_data.get("substitute") or live_data.get("substitution") or []

    goal_count = len(goals) if isinstance(goals, list) else 0
    yellow = 0
    red = 0
    if isinstance(cards, list):
        for card in cards:
            if not isinstance(card, dict):
                continue
            card_type = str(card.get("type") or card.get("cardType") or "").lower()
            if "red" in card_type or card.get("typeId") in RED_CARD_QUALIFIER_IDS:
                red += 1
            else:
                yellow += 1

    sub_count = len(subs) if isinstance(subs, list) else 0

    details = live_data.get("matchDetails") or {}
    scores = details.get("scores") or {}
    total = scores.get("total") or scores.get("ft") or {}
    home = total.get("home")
    away = total.get("away")
    score_goals = 0
    if home is not None and away is not None:
        try:
            score_goals = int(home) + int(away)
        except (TypeError, ValueError):
            score_goals = 0

    if goal_count == 0 and score_goals > 0:
        goal_count = score_goals

    return goal_count, yellow, red, sub_count, score_goals


def compute_quality_flags(
    payload: dict[str, Any],
    *,
    score_home: int | None = None,
    score_away: int | None = None,
) -> list[str]:
    """
    Compare summary goals, cards, and substitutions against the event series.
    Returns human-readable Spanish flag strings for any mismatch.
    """
    raw_events = extract_raw_events(payload)
    summary_goals, summary_yellow, summary_red, summary_subs, score_goals = _summary_lists(
        payload
    )

    if score_home is not None and score_away is not None:
        catalog_goals = score_home + score_away
        if catalog_goals > summary_goals:
            summary_goals = catalog_goals
        if catalog_goals > score_goals:
            score_goals = catalog_goals

    series_goals = count_goals_in_series(raw_events)
    series_yellow, series_red = count_cards_in_series(raw_events)
    series_subs = count_substitutions_in_series(raw_events)

    flags: list[str] = []
    expected_goals = max(summary_goals, score_goals)
    if expected_goals and series_goals != expected_goals:
        flags.append(
            f"goles: resumen={expected_goals}, serie={series_goals}"
        )
    if summary_yellow and series_yellow != summary_yellow:
        flags.append(
            f"tarjetas_amarillas: resumen={summary_yellow}, serie={series_yellow}"
        )
    if summary_red and series_red != summary_red:
        flags.append(
            f"tarjetas_rojas: resumen={summary_red}, serie={series_red}"
        )
    if summary_subs and series_subs != summary_subs:
        flags.append(
            f"cambios: resumen={summary_subs}, serie={series_subs}"
        )
    return flags
