"""Per-domain data-root policy (T048 / research.md R6).

Scraping creates a missing root. Analytics requires the root to exist and
contain at least one ``*.events.json`` file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader
from lpf.cli.app import main
from lpf.scraping.settings import build_settings


def test_build_settings_creates_missing_data_root(tmp_path: Path) -> None:
    root = tmp_path / "new-data"
    assert not root.exists()

    settings = build_settings(data_dir=root)

    assert settings.data_dir == root.resolve()
    assert root.is_dir()
    assert not settings.events_dir.exists()
    assert not settings.raw_dir.exists()
    assert settings.logs_dir.is_dir()
    assert settings.reports_dir.is_dir()


def test_loader_requires_existing_data_root(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    lpf.analytics.configure(data_root=missing)

    with pytest.raises(FileNotFoundError, match="does not exist") as excinfo:
        DataLoader.get_instance().find_matches()

    message = str(excinfo.value)
    assert str(missing.resolve()) in message
    assert "origin:" in message


def test_loader_requires_event_files(tmp_path: Path) -> None:
    empty = tmp_path / "empty-data"
    empty.mkdir()
    (empty / "events").mkdir()
    lpf.analytics.configure(data_root=empty)

    with pytest.raises(FileNotFoundError, match="No event data") as excinfo:
        DataLoader.get_instance().find_matches()

    message = str(excinfo.value)
    assert str(empty.resolve()) in message
    assert "origin:" in message


def test_loader_rejects_root_without_events_directory(tmp_path: Path) -> None:
    bare = tmp_path / "bare-root"
    bare.mkdir()
    lpf.analytics.configure(data_root=bare)

    with pytest.raises(FileNotFoundError, match="No events directory") as excinfo:
        DataLoader.get_instance().list_torneos()

    assert str(bare.resolve()) in str(excinfo.value)


def test_analyze_empty_root_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty-data"
    empty.mkdir()
    (empty / "events").mkdir()

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--data-dir",
                str(empty),
                "analyze",
                "shots",
                "--equipo",
                "home-team",
            ]
        )

    captured = capsys.readouterr()
    assert excinfo.value.code == 1
    combined = captured.out + captured.err
    assert str(empty) in combined or empty.name in combined
    assert "origin: explicit" in combined
    assert "event" in combined.lower() or "data root" in combined.lower()
