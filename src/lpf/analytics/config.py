"""Analytics shortcut over :mod:`lpf.core.config`.

The ``ModuleConfig`` singleton is gone.  Both domains share the same
three-level cascade (explicit > ``LPF_DATA_ROOT`` > ``./data``).

:func:`configure` is an optional shortcut that pins the *explicit* level.
It is no longer required: without it, :func:`lpf.core.config.resolve_data_root`
still produces a candidate path.  Existence is not validated here
(research.md R6); the loader applies that policy at the point of use (T048).
"""

from __future__ import annotations

from pathlib import Path

from lpf.core.config import configure as _core_configure
from lpf.core.config import get_data_root


def configure(data_root: str | Path | None = None) -> None:
    """Pin the data root at the explicit cascade level.

    Parameters
    ----------
    data_root:
        Path to the directory that contains ``events/`` and ``players/``.
        When ``None``, this is a no-op — the cascade already reads
        ``LPF_DATA_ROOT`` or falls back to ``./data``.

    Notes
    -----
    Calling this is optional.  ``lpf.configure(data_root=...)`` is the
    package-level equivalent.
    """
    if data_root is None:
        return
    _core_configure(data_root)


def get_data_root_path() -> Path:
    """Return the resolved data-root path (absolute, existence not checked)."""
    return get_data_root().path
