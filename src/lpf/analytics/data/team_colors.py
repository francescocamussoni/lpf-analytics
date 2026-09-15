"""Club palettes sampled from ``data/crests/{slug}.png``.

Each entry is the two identity colours of the badge, not decorative gold
stars or anti-aliased outline pixels. ``primary`` is the chromatic colour
that should paint markers; ``secondary`` is the other kit/crest colour
(often white or black).
"""

from __future__ import annotations

from typing import Final, Literal, TypedDict

__all__ = [
    "FALLBACK_PALETTE",
    "TEAM_COLORS",
    "TeamPalette",
    "player_colors",
    "team_color",
    "team_palette",
    "vs_rival_colors",
]


class TeamPalette(TypedDict):
    """Hex pair used to colour a club's markers."""

    primary: str
    secondary: str


FALLBACK_PALETTE: Final[TeamPalette] = {"primary": "#4a4a4a", "secondary": "#d0d0d0"}

TEAM_COLORS: Final[dict[str, TeamPalette]] = {
    "aldosivi": {"primary": "#f8bd01", "secondary": "#39b44a"},
    "argentinos-juniors": {"primary": "#ed1d25", "secondary": "#ffffff"},
    "atletico-tucuman": {"primary": "#019cde", "secondary": "#ffffff"},
    "banfield": {"primary": "#148e30", "secondary": "#ffffff"},
    "barracas-central": {"primary": "#ed1d25", "secondary": "#ffffff"},
    "belgrano": {"primary": "#019cde", "secondary": "#000000"},
    "boca-juniors": {"primary": "#01438c", "secondary": "#f8bd01"},
    "central-cordoba-sde": {"primary": "#000000", "secondary": "#ffffff"},
    "defensa-y-justicia": {"primary": "#39b44a", "secondary": "#f8bd01"},
    "deportivo-riestra": {"primary": "#000000", "secondary": "#ffffff"},
    "estudiantes": {"primary": "#ed1d25", "secondary": "#000000"},
    "estudiantes-rio-cuarto": {"primary": "#019cde", "secondary": "#000000"},
    "gimnasia-la-plata": {"primary": "#01438c", "secondary": "#ffffff"},
    "gimnasia-mendoza": {"primary": "#000000", "secondary": "#ffffff"},
    "godoy-cruz": {"primary": "#019cde", "secondary": "#ffffff"},
    "huracan": {"primary": "#ed1d25", "secondary": "#ffffff"},
    "independiente": {"primary": "#ed1d25", "secondary": "#ffffff"},
    "independiente-rivadavia": {"primary": "#2d195f", "secondary": "#ffffff"},
    "instituto": {"primary": "#ed1d25", "secondary": "#000000"},
    "lanus": {"primary": "#7b202c", "secondary": "#000000"},
    "newell-s-old-boys": {"primary": "#ed1d25", "secondary": "#ffffff"},
    "platense": {"primary": "#4b2e11", "secondary": "#000000"},
    "racing-club": {"primary": "#019cde", "secondary": "#000000"},
    "river-plate": {"primary": "#ed1d25", "secondary": "#000000"},
    "rosario-central": {"primary": "#01438c", "secondary": "#f8bd01"},
    "san-lorenzo": {"primary": "#ed1d25", "secondary": "#01438c"},
    "san-martin-san-juan": {"primary": "#39b44a", "secondary": "#000000"},
    "sarmiento": {"primary": "#39b44a", "secondary": "#000000"},
    "talleres-de-cordoba": {"primary": "#01438c", "secondary": "#000000"},
    "tigre": {"primary": "#ed1d25", "secondary": "#01438c"},
    "union": {"primary": "#ed1d25", "secondary": "#000000"},
    "velez-sarsfield": {"primary": "#01438c", "secondary": "#000000"},
}


def team_palette(slug: str) -> TeamPalette:
    """Return the crest palette for *slug*, or :data:`FALLBACK_PALETTE`."""
    return TEAM_COLORS.get(slug, FALLBACK_PALETTE)


def team_color(slug: str, role: Literal["primary", "secondary"] = "primary") -> str:
    """Return one hex colour from the club palette."""
    return team_palette(slug)[role]


def player_colors(slug: str) -> dict[str, str]:
    """Marker colours for a player map: home = primary, away = secondary."""
    palette = team_palette(slug)
    return {"home": palette["primary"], "away": palette["secondary"]}


def vs_rival_colors(home_slug: str, away_slug: str) -> tuple[str, str]:
    """Pick marker colours for a vs-rival map.

    Both clubs start on ``primary``. If those hex codes collide, home keeps
    primary and away falls back to ``secondary``.
    """
    home = team_color(home_slug, "primary")
    away = team_color(away_slug, "primary")
    if home.lower() == away.lower():
        away = team_color(away_slug, "secondary")
    return home, away
