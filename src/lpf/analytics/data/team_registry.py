"""Team slug to Opta ``contestantId`` resolution from per-season squad files.

Match event files identify teams only by opaque Opta ``team_id`` values, while
the on-disk layout and the public API use directory slugs such as
``rosario-central``. The per-season squad files are the only artefact that ties
the two together, so they act as the source of truth here.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import ClassVar

from lpf.analytics.data.player_registry import parse_squad_jsonp, squad_path

logger = logging.getLogger(__name__)


def slugify_team_name(name: str) -> str:
    """
    Normalise a team display name to the directory slug convention.

    Accents are stripped first so that ``San Martín`` and ``San Martin`` both
    slugify to ``san-martin``.
    """
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_name = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower().strip()).strip("-")

_NAME_FIELDS = (
    "contestantClubName",
    "contestantName",
    "contestantShortName",
    "contestantOptaOfficialName",
    "contestantOptaShortName",
    "contestantNickname",
)


class TeamRegistry:
    """Singleton mapping directory team slugs to Opta ``contestantId`` values."""

    _instance: ClassVar[TeamRegistry | None] = None

    def __init__(self) -> None:
        # (data_root, year) -> slug -> team_id
        self._cache: dict[tuple[str, int], dict[str, str]] = {}
        # (data_root, year) -> slug -> preferred display name
        self._names: dict[tuple[str, int], dict[str, str]] = {}

    @classmethod
    def get_instance(cls) -> TeamRegistry:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def clear_cache(self) -> None:
        """Drop cached squad lookups (useful in tests)."""
        self._cache.clear()
        self._names.clear()

    def load(self, year: int) -> dict[str, str]:
        """
        Return the slug to ``team_id`` map for a season year.

        A missing or malformed squad file yields an empty map rather than an
        error: callers fall back to match-file heuristics in that case. Results
        are cached per data root so that switching roots cannot serve a stale
        map.
        """
        try:
            path = squad_path(year)
        except OSError:
            return {}

        cache_key = (str(path.parent), year)
        if cache_key in self._cache:
            return self._cache[cache_key]

        lookup: dict[str, str] = {}
        names: dict[str, str] = {}
        if path.is_file():
            try:
                payload = parse_squad_jsonp(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                logger.warning("Could not read squad file %s", path, exc_info=True)
                payload = {}
            for squad in payload.get("squad", []):
                team_id = str(squad.get("contestantId", "")).strip()
                if not team_id:
                    continue
                preferred = ""
                for field in ("contestantClubName", "contestantName"):
                    raw = squad.get(field)
                    if isinstance(raw, str) and raw.strip():
                        preferred = raw.strip()
                        break
                for field in _NAME_FIELDS:
                    name = squad.get(field)
                    if name:
                        slug = slugify_team_name(str(name))
                        lookup.setdefault(slug, team_id)
                        if preferred:
                            names.setdefault(slug, preferred)

        self._cache[cache_key] = lookup
        self._names[cache_key] = names
        return lookup

    def team_id_for_slug(self, slug: str, year: int) -> str | None:
        """Resolve a directory team slug to its Opta ``team_id``, if known."""
        return self.load(year).get(slug)

    def display_name_for_slug(self, slug: str, year: int | None) -> str:
        """Return the squad club name for *slug*, or a title-cased slug fallback."""
        from lpf.analytics.viz.labels import display_name_from_slug

        if year is not None:
            self.load(year)
            try:
                path = squad_path(year)
                cache_key = (str(path.parent), year)
            except OSError:
                cache_key = None
            if cache_key is not None:
                name = self._names.get(cache_key, {}).get(slug)
                if name:
                    return name
        return display_name_from_slug(slug)
