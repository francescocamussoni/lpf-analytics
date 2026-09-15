"""Shared media helpers (stdlib only)."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

# Opta public CDN "OFFICIAL LOGO SOON" badge (150x150 PNG).
PLACEHOLDER_CREST_SHA256 = (
    "78e6132b4b2566fbab177137480d0f883aee9c2370bd9a668787263c1a2d9138"
)

# Below this, a PNG is a thumbnail — not the Scoresway Teams badge.
MIN_CREST_SIDE_PX = 96


def is_placeholder_crest(data: bytes) -> bool:
    """Return True for the generic Opta placeholder badge."""
    if not data:
        return False
    return hashlib.sha256(data).hexdigest() == PLACEHOLDER_CREST_SHA256


def is_placeholder_crest_file(path: Path) -> bool:
    """Return True when *path* is the Opta placeholder PNG."""
    try:
        return is_placeholder_crest(path.read_bytes())
    except OSError:
        return False


def png_dimensions(data: bytes) -> tuple[int, int] | None:
    """Return ``(width, height)`` for a PNG, or ``None`` if the header is missing."""
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    if data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def is_low_res_crest(data: bytes, *, min_side: int = MIN_CREST_SIDE_PX) -> bool:
    """True when a PNG's longest side is below the Teams-badge threshold."""
    size = png_dimensions(data)
    if size is None:
        return False
    return max(size) < min_side


def is_low_res_crest_file(path: Path, *, min_side: int = MIN_CREST_SIDE_PX) -> bool:
    try:
        return is_low_res_crest(path.read_bytes(), min_side=min_side)
    except OSError:
        return False
