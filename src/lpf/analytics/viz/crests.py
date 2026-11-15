"""Resolve club crest files without importing ``lpf.scraping``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lpf.analytics.config import get_data_root_path
from lpf.analytics.viz.style import CREST_HOLE_EDGE
from lpf.core.media import is_placeholder_crest_file
from lpf.core.paths import crests_dir

_CREST_EXTS = frozenset({"png", "jpg", "jpeg", "webp", "gif", "svg"})


def _crest_in_folder(folder: Path, slug: str) -> Path | None:
    if not folder.is_dir():
        return None

    exact: list[Path] = []
    suffixed: list[Path] = []
    suffix = f"-{slug}"
    for path in folder.iterdir():
        if not path.is_file() or path.suffix.lstrip(".").lower() not in _CREST_EXTS:
            continue
        stem = path.stem
        if stem == slug:
            exact.append(path)
        elif stem.endswith(suffix):
            suffixed.append(path)

    chosen: Path | None = None
    if exact:
        chosen = min(exact)
    elif suffixed:
        chosen = min(suffixed, key=lambda item: len(item.stem))
    if chosen is None or is_placeholder_crest_file(chosen):
        return None
    return chosen


def crest_path_for_slug(
    slug: str,
    data_root: Path | None = None,
    anio: int | str | None = None,
) -> Path | None:
    """Return the club crest for *anio*, falling back to flat ``crests/``.

    Event folders use short slugs (``rosario-central``); scraped files may
    include a name prefix (``ca-rosario-central.png``). Placeholder Opta
    badges are treated as missing.
    """
    if not slug:
        return None
    root = data_root if data_root is not None else get_data_root_path()
    folders: list[Path] = []
    if anio is not None:
        folders.append(crests_dir(root, anio))
    folders.append(crests_dir(root))
    for folder in folders:
        chosen = _crest_in_folder(folder, slug)
        if chosen is not None:
            return chosen
    return None


def draw_crest_hole(ax: Any, x: float, y: float) -> None:
    """Empty crest slot: a visible hole, not another club's badge."""
    import matplotlib.pyplot as plt

    ax.add_patch(
        plt.Rectangle(
            (x - 0.04, y),
            0.08,
            0.45,
            fill=False,
            edgecolor=CREST_HOLE_EDGE,
            linewidth=1.2,
            transform=ax.transAxes,
            clip_on=False,
        )
    )


def draw_crest(
    ax: Any,
    slug: str,
    x: float,
    y: float,
    zoom: float,
    *,
    anio: int | str | None = None,
    data_root: Path | None = None,
) -> None:
    """Draw the club crest at axes ``x``, or a hole when the file is missing."""
    import matplotlib.pyplot as plt
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage

    path = crest_path_for_slug(slug, data_root, anio)
    if path is None:
        draw_crest_hole(ax, x, y)
        return
    image = plt.imread(path)
    box = OffsetImage(image, zoom=zoom)
    ax.add_artist(
        AnnotationBbox(
            box,
            (x, y),
            xycoords=ax.transAxes,
            frameon=False,
            clip_on=False,
        )
    )
