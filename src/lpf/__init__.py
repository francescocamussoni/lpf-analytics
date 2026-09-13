"""``lpf`` — Liga Profesional Argentina scraping and analytics.

This module is intentionally **lightweight**: it imports only ``lpf.core``
(standard-library only) and exposes ``__version__`` plus a top-level
``configure()`` shortcut.  It does **not** import ``lpf.scraping`` or
``lpf.analytics`` at package load time — that would drag in Playwright,
pandas and matplotlib for *every* use of the package, defeating the purpose
of optional extras (research.md R7, constitution §VI).

The public API of the analysis domain lives in ``lpf.analytics``; access it
as::

    from lpf.analytics import plot_shots, fit_xg_model   # etc.

Usage
-----
::

    import lpf

    # One-time configuration (optional — falls back to LPF_DATA_ROOT or ./data)
    lpf.configure(data_root="/path/to/data")

    # Inspect current resolution
    resolution = lpf.core.config.get_data_root()
    print(resolution.path, resolution.origin)
"""

from __future__ import annotations

from pathlib import Path

from lpf.core import config as _core_config
from lpf.core.config import DataRootOrigin, DataRootResolution

__version__: str = "0.2.0"

__all__ = [
    "DataRootOrigin",
    "DataRootResolution",
    "__version__",
    "configure",
]


def configure(data_root: str | Path) -> None:
    """Set the data root for the entire ``lpf`` package.

    Shorthand for :func:`lpf.core.config.configure`.  Fixes the *explicit*
    level of the three-level cascade (explicit > ``LPF_DATA_ROOT`` > ``./data``).

    Calling this is optional.  Without it, both scraping and analytics resolve
    the data root from the environment variable or the default ``./data``
    directory.

    Parameters
    ----------
    data_root:
        Path to the directory that contains (or will contain) the ``events/``,
        ``raw/`` and ``players/`` sub-trees.  Existence is NOT checked here;
        each domain validates as needed.
    """
    _core_config.configure(data_root)
