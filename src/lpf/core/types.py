"""Shared type aliases and selector vocabulary for ``lpf.core``.

These aliases define the *canonical selector names* that the CLI and every
public analysis function must expose identically.  See the constitution
§Contrato de selectores y alcance de análisis.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Selector type aliases
# ---------------------------------------------------------------------------

# Season slug   e.g. "liga-profesional-argentina-2026"
Torneo = str | None

# Team slug     e.g. "rosario-central"
Equipo = str | None

# Source match id from the data provider
# e.g. "1cozui22l093mgdx7d0il5bf8"
Partido = str | None
