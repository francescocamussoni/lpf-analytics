"""Copy committed year-layout event fixtures into a temp data root.

Shared fixtures stay in ``fecha-01``. A cruce that needs one match copies
that file alone so ``resolve_fixture`` does not see the other matchdays
that share the same rival.
"""

from __future__ import annotations

import shutil
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
EVENTS = FIXTURES / "events"

_MIRROR_OWNERS = {"away-fc", "away-team"}


def isolated_data_root(tmp_path: Path, *event_relatives: str) -> Path:
    """Return ``tmp_path / "data"`` with the given event files plus players and crests."""
    root = tmp_path / "data"
    events = root / "events"
    if events.exists():
        shutil.rmtree(events)
    if not event_relatives:
        raise ValueError("isolated_data_root needs at least one event file")
    for relative in event_relatives:
        source = EVENTS / relative
        if not source.is_file():
            raise FileNotFoundError(source)
        destination = root / "events" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
    for folder in ("players", "crests", "models"):
        src_dir = FIXTURES / folder
        if not src_dir.is_dir():
            continue
        for path in src_dir.rglob("*"):
            if not path.is_file():
                continue
            dest = root / folder / path.relative_to(src_dir)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(path.read_bytes())
    return root


def home_files(*stems: str) -> tuple[str, ...]:
    """Canonical paths for these match ids, without the inverted-club copy."""
    wanted = set(stems)
    found: list[str] = []
    for path in sorted(EVENTS.rglob("*.events.json")):
        stem = path.name.removesuffix(".events.json")
        if stem not in wanted:
            continue
        parts = path.relative_to(EVENTS).parts
        if len(parts) != 6 or parts[2] in _MIRROR_OWNERS:
            continue
        found.append(path.relative_to(EVENTS).as_posix())
    present = {Path(item).name.removesuffix(".events.json") for item in found}
    missing = wanted - present
    if missing:
        raise FileNotFoundError(sorted(missing))
    return tuple(found)


def configure_matches(tmp_path: Path, *stems: str) -> Path:
    """Point analytics at one temp root that contains only these matches."""
    import lpf.analytics
    from lpf.analytics.data.loader import DataLoader

    root = isolated_data_root(tmp_path, *home_files(*stems))
    lpf.analytics.configure(data_root=root)
    DataLoader.get_instance().clear_cache()
    return root
