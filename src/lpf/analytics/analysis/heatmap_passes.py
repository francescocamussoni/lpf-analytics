"""Predicates for club pass-origin heatmaps (no figure)."""

from __future__ import annotations

from lpf.analytics.models.canonical_event import CanonicalEvent


def is_heatmap_origin(event: CanonicalEvent, club_id: str) -> bool:
    """Open-play pass of ``club_id`` with a usable origin (destination optional).

    Set-piece restarts use the same ``from_set_piece`` flag as
    ``PassAnalyzer.is_drawable_pass``. Rival passes and unlocated origins
    return False.
    """
    if event.type_name != "pass":
        return False
    if event.team_id != club_id:
        return False
    if event.from_set_piece:
        return False
    if not event.located:
        return False
    return True
