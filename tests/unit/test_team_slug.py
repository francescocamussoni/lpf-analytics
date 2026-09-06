"""Unit tests for team slug generation (FR-006)."""

from __future__ import annotations

from events_scrapper.domain.names import (
    TeamSlugRegistry,
    disambiguate_team_slug,
    slugify_team,
)


def test_slugify_team_normalizes_accents_and_spaces() -> None:
    assert slugify_team("Rosario Central") == "rosario-central"
    assert slugify_team("Club Atlético Banfield") == "club-atletico-banfield"


def test_slugify_team_empty_fallback() -> None:
    assert slugify_team("---") == "equipo"


def test_disambiguate_team_slug_appends_source_id() -> None:
    slug = disambiguate_team_slug("san-martin", "abc123")
    assert slug == "san-martin-abc123"


def test_registry_returns_base_slug_when_unique() -> None:
    registry = TeamSlugRegistry()
    assert registry.slug_for("Banfield", "team-1") == "banfield"
    assert registry.slug_for("Banfield", "team-1") == "banfield"


def test_registry_disambiguates_collision() -> None:
    registry = TeamSlugRegistry()
    first = registry.slug_for("San Martín", "id-a")
    second = registry.slug_for("San Martin", "id-b")
    assert first == "san-martin"
    assert second == "san-martin-id-b"
    assert "san-martin-id-b" in registry.disambiguated_slugs
