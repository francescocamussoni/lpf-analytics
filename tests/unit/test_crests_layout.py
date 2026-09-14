"""T016 — Crest persist: skip / --refresh, extension, and slug collision.

Imports ``lpf.scraping.store.crests_layout`` (implemented in T018).
"""

from __future__ import annotations

from pathlib import Path

from lpf.core.paths import crest_file, crests_dir
from lpf.scraping.domain.names import TeamSlugRegistry, slugify_team
from lpf.scraping.store.crests_layout import (
    extension_from_content_type,
    persist_crest,
)

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
_JPEG = b"\xff\xd8\xff" + b"\x00" * 8
_WEBP = b"RIFF" + b"\x00" * 4 + b"WEBP"


def test_extension_from_content_type_prefers_png() -> None:
    assert extension_from_content_type("image/png") == "png"
    assert extension_from_content_type("image/jpeg") == "jpg"
    assert extension_from_content_type("image/jpg") == "jpg"
    assert extension_from_content_type("image/webp") == "webp"
    assert extension_from_content_type(None) == "png"
    assert extension_from_content_type("application/octet-stream") == "png"


def test_persist_writes_png_named_with_slugify_team(tmp_path: Path) -> None:
    status = persist_crest(
        tmp_path,
        display_name="CA Gimnasia y Esgrima de Mendoza",
        image_bytes=_PNG,
        content_type="image/png",
    )
    assert status == "written"
    slug = slugify_team("CA Gimnasia y Esgrima de Mendoza")
    path = crest_file(tmp_path, slug, ext="png")
    assert path.is_file()
    assert path.read_bytes() == _PNG
    assert path.parent == crests_dir(tmp_path)


def test_persist_uses_jpeg_extension(tmp_path: Path) -> None:
    status = persist_crest(
        tmp_path,
        display_name="Banfield",
        image_bytes=_JPEG,
        content_type="image/jpeg",
    )
    assert status == "written"
    path = crest_file(tmp_path, "banfield", ext="jpg")
    assert path.is_file()
    assert not crest_file(tmp_path, "banfield", ext="png").exists()


def test_persist_skips_when_file_exists_without_refresh(tmp_path: Path) -> None:
    persist_crest(
        tmp_path,
        display_name="Banfield",
        image_bytes=_PNG,
        content_type="image/png",
    )
    path = crest_file(tmp_path, "banfield", ext="png")
    before = path.read_bytes()
    status = persist_crest(
        tmp_path,
        display_name="Banfield",
        image_bytes=_PNG + b"CHANGED",
        content_type="image/png",
        refresh=False,
    )
    assert status == "skipped"
    assert path.read_bytes() == before


def test_persist_overwrites_on_refresh(tmp_path: Path) -> None:
    persist_crest(
        tmp_path,
        display_name="Banfield",
        image_bytes=_PNG,
        content_type="image/png",
    )
    updated = _PNG + b"NEW"
    status = persist_crest(
        tmp_path,
        display_name="Banfield",
        image_bytes=updated,
        content_type="image/png",
        refresh=True,
    )
    assert status == "written"
    assert crest_file(tmp_path, "banfield", ext="png").read_bytes() == updated


def test_persist_skips_when_other_extension_already_written(tmp_path: Path) -> None:
    existing = crest_file(tmp_path, "banfield", ext="webp")
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_bytes(_WEBP)
    status = persist_crest(
        tmp_path,
        display_name="Banfield",
        image_bytes=_PNG,
        content_type="image/png",
        refresh=False,
    )
    assert status == "skipped"
    assert existing.read_bytes() == _WEBP
    assert not crest_file(tmp_path, "banfield", ext="png").exists()


def test_persist_disambiguates_slug_collision(tmp_path: Path) -> None:
    registry = TeamSlugRegistry()
    first = persist_crest(
        tmp_path,
        display_name="San Martín",
        image_bytes=_PNG,
        content_type="image/png",
        contestant_id="id-a",
        registry=registry,
    )
    second = persist_crest(
        tmp_path,
        display_name="San Martin",
        image_bytes=_JPEG,
        content_type="image/jpeg",
        contestant_id="id-b",
        registry=registry,
    )
    assert first == "written"
    assert second == "written"
    assert crest_file(tmp_path, "san-martin", ext="png").is_file()
    assert crest_file(tmp_path, "san-martin-id-b", ext="jpg").is_file()


def test_persist_failed_empty_bytes_creates_nothing(tmp_path: Path) -> None:
    status = persist_crest(
        tmp_path,
        display_name="Banfield",
        image_bytes=b"",
        content_type="image/png",
    )
    assert status == "failed"
    assert not crests_dir(tmp_path).exists() or not any(crests_dir(tmp_path).iterdir())
