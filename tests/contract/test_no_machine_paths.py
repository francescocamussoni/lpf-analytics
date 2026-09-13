"""FR-013 / SC-007: no machine-specific absolute paths in versioned files.

Placeholders such as ``./data``, ``/path/to/data`` or a drive-letter example
path are allowed.  Per-user home profiles are not.
"""

from __future__ import annotations

import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]

_SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "htmlcov",
        "dist",
        "build",
        "data",
        "node_modules",
        ".eggs",
        ".idea",
        ".vscode",
    }
)
_TEXT_SUFFIXES = frozenset(
    {
        ".py",
        ".md",
        ".toml",
        ".yml",
        ".yaml",
        ".txt",
        ".rst",
        ".cfg",
        ".ini",
        ".example",
        ".json",
    }
)
_PLACEHOLDER_LOGINS = frozenset(
    {
        "you",
        "user",
        "username",
        "name",
        "ruta",
        "path",
        "example",
        "shared",
        "public",
        "login",
    }
)

_WINDOWS_USERS = re.compile(
    r"(?i)[a-z]:[/\\]+Users[/\\]+([^/\\\s\"'`]+)"
)
_POSIX_USERS = re.compile(
    r"(?:^|[\s\"'`=(])(?P<path>/(?:Users|home)/(?P<login>[^/\\\s\"'`]+))"
)
_ONEDRIVE_DOCS = re.compile(r"(?i)OneDrive[/\\]Documentos")


def _iter_versioned_files() -> list[Path]:
    files: list[Path] = []
    for path in _REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(_REPO_ROOT).parts
        if any(part in _SKIP_DIR_NAMES or part.startswith(".") for part in rel_parts[:-1]):
            continue
        if path.suffix.lower() not in _TEXT_SUFFIXES and path.name not in {
            "README",
            ".env.example",
        }:
            continue
        files.append(path)
    return files


def _is_placeholder_login(login: str) -> bool:
    return login.lower().strip("<>{}") in _PLACEHOLDER_LOGINS


def _hits_in_text(text: str) -> list[str]:
    hits: list[str] = []
    for match in _WINDOWS_USERS.finditer(text):
        if not _is_placeholder_login(match.group(1)):
            hits.append(match.group(0))
    for match in _POSIX_USERS.finditer(text):
        if not _is_placeholder_login(match.group("login")):
            hits.append(match.group("path"))
    for match in _ONEDRIVE_DOCS.finditer(text):
        hits.append(match.group(0))
    return hits


def test_versioned_files_have_no_machine_absolute_paths() -> None:
    offenders: list[str] = []
    for path in _iter_versioned_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found = _hits_in_text(text)
        if found:
            rel = path.relative_to(_REPO_ROOT).as_posix()
            offenders.append(f"{rel}: {found}")
    assert not offenders, (
        "FR-013 / SC-007: machine-specific absolute paths in versioned files:\n"
        + "\n".join(offenders)
    )
