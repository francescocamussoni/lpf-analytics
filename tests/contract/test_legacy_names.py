"""SC-009 / T077: previous distribution names must not linger in the tree.

Allowed mentions: anything under ``specs/``, plus ``docs/migracion.md``.
Needles are assembled at runtime so this file itself stays clean for ``rg``.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_NEEDLES = (
    "events" + "_scrapper",
    "lpf" + "_analytics",
    "events" + "-scrapper",
)
_PATTERN = re.compile("|".join(re.escape(n) for n in _NEEDLES), re.IGNORECASE)

_SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".eggs",
    "dist",
    "build",
    ".idea",
    ".vscode",
    "data",
}

_TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".toml",
    ".yml",
    ".yaml",
    ".txt",
    ".json",
    ".ps1",
    ".cfg",
    ".ini",
    ".rst",
}


def _is_allowed(relative: Path) -> bool:
    parts = relative.parts
    if parts and parts[0] == "specs":
        return True
    return relative.as_posix() == "docs/migracion.md"


def _iter_text_files() -> list[Path]:
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(_REPO_ROOT):
        dirnames[:] = [
            name
            for name in dirnames
            if name not in _SKIP_DIRS and not name.endswith(".egg-info")
        ]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix.lower() not in _TEXT_SUFFIXES:
                continue
            found.append(path)
    return found


def test_legacy_distribution_names_only_in_allowed_docs() -> None:
    hits: list[str] = []
    for path in _iter_text_files():
        relative = path.relative_to(_REPO_ROOT)
        if _is_allowed(relative):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _PATTERN.search(line):
                hits.append(f"{relative.as_posix()}:{lineno}: {line.strip()}")
    leftover = _REPO_ROOT / "src" / ("events" + "_scrapper")
    if leftover.exists():
        hits.append(f"{leftover.relative_to(_REPO_ROOT).as_posix()}/ still exists")
    assert not hits, (
        "Previous distribution names still present outside specs/ and "
        "docs/migracion.md:\n" + "\n".join(f"  {hit}" for hit in hits)
    )
