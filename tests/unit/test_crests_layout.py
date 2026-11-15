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
    promote_prefixed_crest,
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
        year=2026,
        display_name="CA Gimnasia y Esgrima de Mendoza",
        image_bytes=_PNG,
        content_type="image/png",
    )
    assert status == "written"
    slug = slugify_team("CA Gimnasia y Esgrima de Mendoza")
    path = crest_file(tmp_path, slug, ext="png", year=2026)
    assert path.is_file()
    assert path.read_bytes() == _PNG
    assert path.parent == crests_dir(tmp_path, 2026)


def test_persist_uses_jpeg_extension(tmp_path: Path) -> None:
    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=_JPEG,
        content_type="image/jpeg",
    )
    assert status == "written"
    path = crest_file(tmp_path, "banfield", ext="jpg", year=2026)
    assert path.is_file()
    assert not crest_file(tmp_path, "banfield", ext="png", year=2026).exists()


def test_persist_skips_when_file_exists_without_refresh(tmp_path: Path) -> None:
    persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=_PNG,
        content_type="image/png",
    )
    path = crest_file(tmp_path, "banfield", ext="png", year=2026)
    before = path.read_bytes()
    status = persist_crest(
        tmp_path,
        year=2026,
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
        year=2026,
        display_name="Banfield",
        image_bytes=_PNG,
        content_type="image/png",
    )
    updated = _PNG + b"NEW"
    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=updated,
        content_type="image/png",
        refresh=True,
    )
    assert status == "written"
    assert crest_file(tmp_path, "banfield", ext="png", year=2026).read_bytes() == updated


def test_persist_skips_when_other_extension_already_written(tmp_path: Path) -> None:
    existing = crest_file(tmp_path, "banfield", ext="webp", year=2026)
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_bytes(_WEBP)
    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=_PNG,
        content_type="image/png",
        refresh=False,
    )
    assert status == "skipped"
    assert existing.read_bytes() == _WEBP
    assert not crest_file(tmp_path, "banfield", ext="png", year=2026).exists()


def test_persist_disambiguates_slug_collision(tmp_path: Path) -> None:
    registry = TeamSlugRegistry()
    first = persist_crest(
        tmp_path,
        year=2026,
        display_name="San Martín",
        image_bytes=_PNG,
        content_type="image/png",
        contestant_id="id-a",
        registry=registry,
    )
    second = persist_crest(
        tmp_path,
        year=2026,
        display_name="San Martin",
        image_bytes=_JPEG,
        content_type="image/jpeg",
        contestant_id="id-b",
        registry=registry,
    )
    assert first == "written"
    assert second == "written"
    assert crest_file(tmp_path, "san-martin", ext="png", year=2026).is_file()
    assert crest_file(tmp_path, "san-martin-id-b", ext="jpg", year=2026).is_file()


def test_persist_failed_empty_bytes_creates_nothing(tmp_path: Path) -> None:
    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=b"",
        content_type="image/png",
    )
    assert status == "failed"
    assert not crests_dir(tmp_path, 2026).exists() or not any(crests_dir(tmp_path, 2026).iterdir())


def test_promote_prefixed_crest_renames_official_name_file(tmp_path: Path) -> None:
    legacy = crest_file(tmp_path, "ca-rosario-central", ext="png", year=2026)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_bytes(_PNG)
    promoted = promote_prefixed_crest(tmp_path, "rosario-central", year=2026)
    canonical = crest_file(tmp_path, "rosario-central", ext="png", year=2026)
    assert promoted == canonical
    assert canonical.is_file()
    assert canonical.read_bytes() == _PNG
    assert not legacy.exists()


def test_persist_promotes_prefixed_then_skips_without_refresh(tmp_path: Path) -> None:
    legacy = crest_file(tmp_path, "ca-aldosivi", ext="png", year=2026)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_bytes(_PNG)
    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Aldosivi",
        image_bytes=_PNG + b"NEW",
        content_type="image/png",
        refresh=False,
    )
    assert status == "skipped"
    assert crest_file(tmp_path, "aldosivi", ext="png", year=2026).read_bytes() == _PNG
    assert not legacy.exists()


def test_persist_rejects_placeholder_bytes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "lpf.scraping.store.crests_layout.is_placeholder_crest",
        lambda data: bool(data),
    )
    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=_PNG,
        content_type="image/png",
    )
    assert status == "failed"
    assert not crests_dir(tmp_path, 2026).exists() or not any(crests_dir(tmp_path, 2026).iterdir())


def test_persist_overwrites_existing_placeholder(tmp_path: Path, monkeypatch) -> None:
    path = crest_file(tmp_path, "banfield", ext="png", year=2026)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"PLACEHOLDER")
    monkeypatch.setattr(
        "lpf.scraping.store.crests_layout.is_placeholder_crest_file",
        lambda existing: existing == path,
    )
    monkeypatch.setattr(
        "lpf.scraping.store.crests_layout.is_placeholder_crest",
        lambda data: False,
    )
    updated = _PNG + b"REAL"
    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=updated,
        content_type="image/png",
        refresh=False,
    )
    assert status == "written"
    assert path.read_bytes() == updated


def test_persist_rejects_low_res_png(tmp_path: Path) -> None:
    import struct
    import zlib

    def png(width: int, height: int) -> bytes:
        def chunk(tag: bytes, data: bytes) -> bytes:
            crc = zlib.crc32(tag + data) & 0xFFFFFFFF
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

        ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        raw = b"".join(b"\x00" + (b"\xff\x00\x00" * width) for _ in range(height))
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )

    status = persist_crest(
        tmp_path,
        year=2026,
        display_name="Banfield",
        image_bytes=png(20, 20),
        content_type="image/png",
    )
    assert status == "failed"
    assert not crests_dir(tmp_path, 2026).exists() or not any(crests_dir(tmp_path, 2026).iterdir())

