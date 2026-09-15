"""Opta placeholder crest detection."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from lpf.core.media import (
    is_low_res_crest,
    is_placeholder_crest,
    is_placeholder_crest_file,
    png_dimensions,
)


def _png(width: int, height: int) -> bytes:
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


def test_is_placeholder_crest_rejects_empty_and_normal_png() -> None:
    assert not is_placeholder_crest(b"")
    assert not is_placeholder_crest(b"\x89PNG\r\n\x1a\n")


def test_is_placeholder_crest_file_missing_path(tmp_path: Path) -> None:
    assert not is_placeholder_crest_file(tmp_path / "missing.png")


def test_png_dimensions_and_low_res() -> None:
    tiny = _png(20, 20)
    full = _png(150, 150)
    assert png_dimensions(tiny) == (20, 20)
    assert png_dimensions(full) == (150, 150)
    assert is_low_res_crest(tiny)
    assert not is_low_res_crest(full)
    assert not is_low_res_crest(b"not-a-png")
