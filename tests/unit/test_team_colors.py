"""Crest palettes used to colour shot-map markers."""

from __future__ import annotations

import re

from lpf.analytics.data.team_colors import (
    FALLBACK_PALETTE,
    TEAM_COLORS,
    player_colors,
    team_color,
    team_palette,
    vs_rival_colors,
)

_HEX = re.compile(r"^#[0-9a-f]{6}$")

_EXPECTED_SLUGS = (
    "aldosivi",
    "argentinos-juniors",
    "atletico-tucuman",
    "banfield",
    "barracas-central",
    "belgrano",
    "boca-juniors",
    "central-cordoba-sde",
    "defensa-y-justicia",
    "deportivo-riestra",
    "estudiantes",
    "estudiantes-rio-cuarto",
    "gimnasia-la-plata",
    "gimnasia-mendoza",
    "godoy-cruz",
    "huracan",
    "independiente",
    "independiente-rivadavia",
    "instituto",
    "lanus",
    "newell-s-old-boys",
    "platense",
    "racing-club",
    "river-plate",
    "rosario-central",
    "san-lorenzo",
    "san-martin-san-juan",
    "sarmiento",
    "talleres-de-cordoba",
    "tigre",
    "union",
    "velez-sarsfield",
)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _hue(hex_color: str) -> float:
    r, g, b = (channel / 255.0 for channel in _rgb(hex_color))
    mx, mn = max(r, g, b), min(r, g, b)
    delta = mx - mn
    if delta == 0:
        return 0.0
    if mx == r:
        hue = (60 * ((g - b) / delta) + 360) % 360
    elif mx == g:
        hue = (60 * ((b - r) / delta) + 120) % 360
    else:
        hue = (60 * ((r - g) / delta) + 240) % 360
    return hue


def test_covers_every_known_crest_slug() -> None:
    assert set(TEAM_COLORS) == set(_EXPECTED_SLUGS)


def test_hex_pairs_are_distinct() -> None:
    for slug, palette in TEAM_COLORS.items():
        assert _HEX.match(palette["primary"]), slug
        assert _HEX.match(palette["secondary"]), slug
        assert palette["primary"] != palette["secondary"], slug


def test_lookup_helpers() -> None:
    palette = team_palette("rosario-central")
    assert palette["primary"] == "#01438c"
    assert palette["secondary"] == "#f8bd01"
    assert team_color("rosario-central") == palette["primary"]
    assert team_color("rosario-central", "secondary") == palette["secondary"]


def test_unknown_slug_uses_fallback() -> None:
    assert team_palette("club-inventado") == FALLBACK_PALETTE
    assert team_color("club-inventado") == FALLBACK_PALETTE["primary"]


def test_identity_hues_match_crests() -> None:
    assert 200 <= _hue(team_color("boca-juniors")) <= 220
    assert 40 <= _hue(team_color("boca-juniors", "secondary")) <= 55
    assert _hue(team_color("river-plate")) < 20 or _hue(team_color("river-plate")) > 340
    assert 190 <= _hue(team_color("rosario-central")) <= 215
    assert 45 <= _hue(team_color("rosario-central", "secondary")) <= 55
    assert 120 <= _hue(team_color("banfield")) <= 145
    assert 345 <= _hue(team_color("independiente")) or _hue(team_color("independiente")) <= 10
    assert 200 <= _hue(team_color("san-lorenzo", "secondary")) <= 215
    red = _hue(team_color("tigre"))
    assert red < 20 or red > 340


def test_vs_rival_keeps_both_primaries_when_distinct() -> None:
    home, away = vs_rival_colors("boca-juniors", "river-plate")
    assert home == team_color("boca-juniors")
    assert away == team_color("river-plate")
    assert home != away


def test_vs_rival_collision_home_keeps_primary_away_uses_secondary() -> None:
    home, away = vs_rival_colors("boca-juniors", "rosario-central")
    assert home == team_color("boca-juniors")
    assert away == team_color("rosario-central", "secondary")
    assert home != away


def test_vs_rival_unknown_slugs_collide_on_fallback() -> None:
    home, away = vs_rival_colors("home-fc", "away-fc")
    assert home == FALLBACK_PALETTE["primary"]
    assert away == FALLBACK_PALETTE["secondary"]


def test_player_colors_are_primary_home_and_secondary_away() -> None:
    colors = player_colors("rosario-central")
    assert colors == {
        "home": team_color("rosario-central"),
        "away": team_color("rosario-central", "secondary"),
    }
    assert player_colors("club-inventado") == {
        "home": FALLBACK_PALETTE["primary"],
        "away": FALLBACK_PALETTE["secondary"],
    }
