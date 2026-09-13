"""Single portable ``.env.example`` at the repo root (T062 / FR-013)."""

from __future__ import annotations

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_EXAMPLE = _REPO_ROOT / ".env.example"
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
        ".eggs",
    }
)


def _env_example_files() -> list[Path]:
    found: list[Path] = []
    for path in _REPO_ROOT.rglob(".env.example"):
        rel = path.relative_to(_REPO_ROOT)
        if any(part in _SKIP_DIR_NAMES for part in rel.parts):
            continue
        found.append(path)
    return found


def test_single_env_example_lives_at_repo_root() -> None:
    found = _env_example_files()
    assert found == [_EXAMPLE], (
        "expected exactly one .env.example at the repo root; found: "
        + ", ".join(p.relative_to(_REPO_ROOT).as_posix() for p in found)
    )


def test_env_example_sets_portable_lpf_data_root() -> None:
    text = _EXAMPLE.read_text(encoding="utf-8")
    assignments = [
        line.split("=", 1)[1].strip()
        for line in text.splitlines()
        if line.startswith("LPF_DATA_ROOT=")
    ]
    assert assignments, ".env.example must assign LPF_DATA_ROOT"
    value = assignments[-1]
    assert value == "./data"
