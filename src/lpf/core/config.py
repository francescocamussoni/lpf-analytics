"""Data-root cascade resolution for ``lpf.core``.

Implements the three-level precedence defined in research.md R6:
    explicit argument / configure() > LPF_DATA_ROOT env var > ./data default

Existence of the resolved path is intentionally NOT validated here.
Each consuming domain is responsible for its own policy:
- ``lpf.scraping`` creates the directory on first run.
- ``lpf.analytics`` requires the directory to exist and contain data, and
  reports the resolved path + origin when it fails (FR-016).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_ENV_VAR: str = "LPF_DATA_ROOT"
_DEFAULT_DIR: str = "data"

# Module-level explicit override set by :func:`configure`.
_explicit_root: Path | None = None


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------

class DataRootOrigin(str, Enum):
    """Level of the cascade that produced the resolved data root.

    Values correspond to the three precedence levels:

    ``explicit``
        Set by the caller via the ``--data-dir`` flag or
        :func:`configure`.
    ``environment``
        Read from the ``LPF_DATA_ROOT`` environment variable.
    ``default``
        Fallback to ``./data`` relative to the current working directory.
    """

    explicit    = "explicit"
    environment = "environment"
    default     = "default"


@dataclass(frozen=True)
class DataRootResolution:
    """Result of applying the data-root cascade.

    Attributes
    ----------
    path:
        Resolved absolute path.  Always absolute; normalised at
        construction time via :meth:`Path.resolve`.
    origin:
        The cascade level that produced *path*.
    """

    path: Path
    origin: DataRootOrigin

    def __post_init__(self) -> None:
        # Freeze is set, so we bypass it to normalise path to absolute.
        object.__setattr__(self, "path", self.path.resolve())


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def resolve_data_root(
    explicit: str | Path | None = None,
) -> DataRootResolution:
    """Apply the three-level cascade and return a :class:`DataRootResolution`.

    Existence of the resolved path is **not** checked here (research.md R6).

    Parameters
    ----------
    explicit:
        Highest-priority override from the immediate caller (e.g. a
        ``--data-dir`` CLI flag).  When provided, it wins over every other
        source, including a previous :func:`configure` call.

    Returns
    -------
    DataRootResolution
        Resolved absolute path and the cascade level that produced it.
    """
    # Level 1a – caller-supplied explicit argument
    if explicit is not None:
        return DataRootResolution(Path(explicit), DataRootOrigin.explicit)

    # Level 1b – module-level explicit set via configure()
    if _explicit_root is not None:
        return DataRootResolution(_explicit_root, DataRootOrigin.explicit)

    # Level 2 – environment variable
    env_value = os.environ.get(_ENV_VAR)
    if env_value:
        return DataRootResolution(Path(env_value), DataRootOrigin.environment)

    # Level 3 – default (cwd/data)
    return DataRootResolution(Path(_DEFAULT_DIR), DataRootOrigin.default)


def configure(data_root: str | Path) -> None:
    """Fix the *explicit* level of the cascade globally.

    Equivalent to passing ``--data-dir`` to every command.  Calling this
    function is optional: without it, :func:`resolve_data_root` falls back
    to the environment variable or ``./data``.

    Existence of *data_root* is **not** validated here (research.md R6).

    Parameters
    ----------
    data_root:
        Path to use as the data root.

    Notes
    -----
    This function is the backend for ``lpf.analytics.configure()`` and for
    the global ``--data-dir`` CLI flag.  Call :func:`reset` to undo it
    (useful in tests — see research.md R9).
    """
    global _explicit_root
    _explicit_root = Path(data_root)


def get_data_root() -> DataRootResolution:
    """Return the current data root resolution using the module-level state.

    Shorthand for ``resolve_data_root()`` without an explicit argument.
    """
    return resolve_data_root()


def reset() -> None:
    """Reset the module-level explicit override to ``None``.

    Intended for use in tests to restore the cascade to its clean state
    between test cases (research.md R9).  Production code should not need
    to call this.
    """
    global _explicit_root
    _explicit_root = None
