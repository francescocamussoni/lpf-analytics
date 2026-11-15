"""Persist club crest images under ``crests/{slug}.{ext}``."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from lpf.core.media import (
    is_low_res_crest,
    is_low_res_crest_file,
    is_placeholder_crest,
    is_placeholder_crest_file,
)
from lpf.core.paths import crest_file, crests_dir
from lpf.scraping.domain.names import TeamSlugRegistry

PersistStatus = Literal["written", "skipped", "failed"]

_CONTENT_TYPE_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
    "image/svg+xml": "svg",
}


def extension_from_content_type(
    content_type: str | None,
    url: str | None = None,
) -> str:
    """Map a response Content-Type (or URL suffix) to a file extension.

    PNG is the default when the type is missing or unrecognised.
    """
    if content_type:
        mime = content_type.split(";", 1)[0].strip().lower()
        mapped = _CONTENT_TYPE_EXT.get(mime)
        if mapped:
            return mapped
    if url:
        suffix = Path(url.split("?", 1)[0]).suffix.lstrip(".").lower()
        if suffix in {"png", "jpg", "jpeg", "webp", "gif", "svg"}:
            return "jpg" if suffix == "jpeg" else suffix
    return "png"


def existing_crest_path(data_root: Path, slug: str, *, year: int | str) -> Path | None:
    """Return an on-disk crest for *slug* in ``{year}/crests``, if any."""
    folder = crests_dir(data_root, year)
    if not folder.is_dir():
        return None
    matches = [path for path in folder.iterdir() if path.is_file() and path.stem == slug]
    if not matches:
        return None
    return sorted(matches)[0]


def promote_prefixed_crest(data_root: Path, slug: str, *, year: int | str) -> Path | None:
    """Rename ``{year}/crests/*-{slug}.ext`` to ``{year}/crests/{slug}.ext``."""
    if not slug:
        return None
    existing = existing_crest_path(data_root, slug, year=year)
    if existing is not None:
        return existing
    folder = crests_dir(data_root, year)
    if not folder.is_dir():
        return None
    suffix = f"-{slug}"
    matches = [
        path
        for path in folder.iterdir()
        if path.is_file() and path.stem.endswith(suffix)
    ]
    if len(matches) != 1:
        return None
    source = matches[0]
    ext = source.suffix.lstrip(".") or "png"
    target = crest_file(data_root, slug, ext=ext, year=year)
    source.replace(target)
    return target


def _atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(payload)
    tmp.replace(path)


def persist_crest(
    data_root: Path,
    *,
    year: int | str,
    display_name: str,
    image_bytes: bytes,
    content_type: str | None = None,
    contestant_id: str | None = None,
    refresh: bool = False,
    registry: TeamSlugRegistry | None = None,
    image_url: str | None = None,
) -> PersistStatus:
    """Write ``{year}/crests/{slug}.{ext}`` or skip / fail without clobbering.

    *registry* must be shared across a run so slug collisions disambiguate.
    A crest already stored in the flat ``crests/`` folder does not count as
    present: each year gets its own file.
    """
    slug_registry = registry or TeamSlugRegistry()
    slug = slug_registry.slug_for(display_name, contestant_id)
    promote_prefixed_crest(data_root, slug, year=year)
    existing = existing_crest_path(data_root, slug, year=year)
    if (
        existing is not None
        and not refresh
        and not is_placeholder_crest_file(existing)
        and not is_low_res_crest_file(existing)
    ):
        return "skipped"
    if not image_bytes or is_placeholder_crest(image_bytes):
        return "failed"
    if is_low_res_crest(image_bytes):
        if (
            existing is not None
            and not is_placeholder_crest_file(existing)
            and not is_low_res_crest_file(existing)
        ):
            return "skipped"
        return "failed"

    ext = extension_from_content_type(content_type, image_url)
    target = crest_file(data_root, slug, ext=ext, year=year)
    if existing is not None and existing != target:
        existing.unlink()
    _atomic_write_bytes(target, image_bytes)
    return "written"
