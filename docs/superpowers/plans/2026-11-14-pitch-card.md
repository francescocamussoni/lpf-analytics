# Pitch card Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Una `PitchCard` arma la lámina de cancha, y shot map, pass map, pass network, pass heatmap y la cadena de action xT dejan de copiar el `GridSpec`, el `Pitch` y los rótulos del gutter.

**Architecture:** `pitch.py` conoce la cancha y la orientación. `chrome.py` tiene los sellos y la línea de liga. `pitch_layout.py` tiene tres layouts que devuelven un `PitchFrame`. `pitch_card.py` ejecuta zonas con `render(target)` en un orden fijo. Cada plot conserva su API pública y parte el `_draw_*` actual en una clase por zona.

**Tech Stack:** Python 3.11+, matplotlib, mplsoccer, pytest. Rama existente: `feature/viz_builder`. No crear otra rama ni un worktree.

## Global Constraints

- `PitchCard(layout)` y después `.side_left()`, `.side_right()`, `.title()`, `.content()`, `.foot()`, `.panel()`, `.figure()`.
- Cada zona implementa `render(target: ZoneTarget) -> None`. El layout implementa `build() -> PitchFrame`. No hay registry.
- `figure()` exige `title`, `content` y `foot`. Si falta alguna: `ValueError` `"PitchCard is missing title, content"` con las que falten, en el orden title, content, foot.
- `panel` está seteado exactamente cuando `ax_panel` no es `None`. Si no: `"PitchCard panel does not match the layout"`.
- `side_left` y `side_right` van los dos o ninguno. Si va uno solo: `"PitchCard side_left and side_right are set together"`.
- Lados con `gutter is None`: `"PitchCard sides need a gutter"`.
- Esas cuatro comprobaciones corren en ese orden. Una segunda asignación a la misma ranura: `"PitchCard.title was already set"` (el nombre de la ranura cambia). Una ranura después de `figure()`: `"PitchCard is already built"`. Una segunda `figure()`: `"PitchCard.figure() was already called"`.
- Orden de dibujo: `content`, `side_left`, `side_right`, `title`, `foot`, `panel`.
- Gutter estándar: `left_x = -(pad_left - 0.5)`, `right_x = PITCH_LENGTH + (pad_right - 0.5)`, `y = PITCH_WIDTH / 2`. Con pad 8 m eso es `-7.5`, `112.5`, `34`. Rotación 90 y 270.
- El gutter del heatmap es el fijo `Gutter(-7.5, 112.5, 34)`. No se calcula desde su pad de 18 m y 14 m.
- La cadena no tiene gutter y siempre tiene panel.
- `make_pitch()` sin argumentos sigue igual (`line_zorder=0.9`, pads 8 / 8 / 0.5 / 0.5, `line_alpha=0.85`). La superficie de xT sigue pasando `line_zorder=2`.
- `plot_x` y `plot_y` se pueden seguir importando desde `shot_map`. Esos nombres, más `format_legend_count`, `format_legend_pair` y `format_official_score`, siguen en `__all__`.
- Firmas públicas y result dicts no cambian. Quién va a cada lado no cambia: shot map de partido tiene el local a la izquierda; pass map, network y heatmap de partido tienen la visita a la izquierda; el shot map de jugador dice `"Como local"` y `"Como visitante"`.
- El heatmap de un partido pasa `zorder=6` y `clip_on=True` al `Sideline`. El resto no pasa ninguno de los dos.
- `HeatmapPlayerBars` no usa `draw_ranked_bars`.
- Barras de xT, radar y la superficie de xT no se redibujan. `hbar.py` solo cambia el import de la línea de liga.
- Los tests de gramática, smoke e integración siguen siendo el contrato del dibujo. Si falla el dibujo, se corrige el dibujo. Si falla un import de un símbolo que se movió y no se reexporta, se actualiza el import.
- No se envuelve `render`. Una excepción de matplotlib sale tal cual.

## File structure

- Modify `src/lpf/analytics/viz/pitch.py` — pads y `line_alpha` en `make_pitch`. Dueño de `plot_x` y `plot_y`.
- Create `src/lpf/analytics/viz/chrome.py` — línea de liga, sellos, flecha de ataque, venue y cobertura de un partido.
- Create `src/lpf/analytics/viz/pitch_layout.py` — `Gutter`, `PitchFrame`, los tres layouts.
- Create `src/lpf/analytics/viz/pitch_card.py` — `ZoneTarget`, `PitchZone`, `Sideline`, `PitchCard`.
- Modify `src/lpf/analytics/viz/shot_map.py` — reexporta `plot_x` / `plot_y`. Sus dos láminas pasan a la card.
- Modify `src/lpf/analytics/viz/pass_map.py`, `pass_network.py`, `pass_heatmap.py`, `action_xt.py` — cada lámina de cancha pasa a la card.
- Modify `src/lpf/analytics/viz/hbar.py` — importa `league_line` desde `chrome.py`.
- Create `tests/unit/test_pitch_geometry.py`, `tests/unit/test_viz_chrome.py`, `tests/unit/test_pitch_layout.py`, `tests/unit/test_pitch_card.py`, `tests/unit/test_viz_imports.py`.

---

### Task 1: Orientación y pads del pitch

**Files:**
- Modify: `src/lpf/analytics/viz/pitch.py`
- Modify: `src/lpf/analytics/viz/shot_map.py` (borrar los cuerpos de `plot_x` / `plot_y` y reexportar)
- Test: `tests/unit/test_pitch_geometry.py`

**Interfaces:**
- Consumes: `PITCH_LENGTH`, `PITCH_WIDTH` de `lpf.analytics.models.pitch`.
- Produces: `make_pitch(*, line_zorder: float = 0.9, pad_left: float = 8.0, pad_right: float = 8.0, pad_top: float = 0.5, pad_bottom: float = 0.5, line_alpha: float = 0.85) -> Pitch`. `plot_x(x: float, *, venue: str) -> float`. `plot_y(y: float, *, venue: str) -> float`. `shot_map.plot_x` y `shot_map.plot_y` son los mismos objetos.

- [ ] **Step 1: Write the failing test**

Crear `tests/unit/test_pitch_geometry.py`:

```python
"""Pitch constructor pads and attacking-frame orientation."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.viz.pitch import make_pitch, plot_x, plot_y


def test_plot_x_mirrors_home_only() -> None:
    assert plot_x(10.0, venue="away") == 10.0
    assert plot_x(10.0, venue="home") == PITCH_LENGTH - 10.0


def test_plot_y_mirrors_home_only() -> None:
    assert plot_y(20.0, venue="away") == 20.0
    assert plot_y(20.0, venue="home") == PITCH_WIDTH - 20.0


def test_make_pitch_default_matches_explicit_standard_pads() -> None:
    fig_a, ax_a = plt.subplots()
    fig_b, ax_b = plt.subplots()
    make_pitch().draw(ax=ax_a)
    make_pitch(pad_left=8.0, pad_right=8.0, pad_top=0.5, pad_bottom=0.5, line_alpha=0.85).draw(
        ax=ax_b
    )
    assert ax_a.get_xlim() == ax_b.get_xlim()
    assert ax_a.get_ylim() == ax_b.get_ylim()
    plt.close(fig_a)
    plt.close(fig_b)


def test_make_pitch_heatmap_pads_widen_the_x_limits() -> None:
    fig_std, ax_std = plt.subplots()
    fig_heat, ax_heat = plt.subplots()
    make_pitch().draw(ax=ax_std)
    make_pitch(pad_left=18.0, pad_right=14.0, line_zorder=5, line_alpha=0.95).draw(ax=ax_heat)
    assert ax_heat.get_xlim()[0] < ax_std.get_xlim()[0]
    assert ax_heat.get_xlim()[1] > ax_std.get_xlim()[1]
    plt.close(fig_std)
    plt.close(fig_heat)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_geometry.py -v`

Expected: FAIL with `ImportError` (`plot_x` is not in `pitch`).

- [ ] **Step 3: Write minimal implementation**

En `src/lpf/analytics/viz/pitch.py`, extender el import y `make_pitch`, y agregar las dos funciones. El resto del archivo no cambia.

```python
from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH


def make_pitch(
    *,
    line_zorder: float = 0.9,
    pad_left: float = 8.0,
    pad_right: float = 8.0,
    pad_top: float = 0.5,
    pad_bottom: float = 0.5,
    line_alpha: float = 0.85,
) -> Pitch:
    """Return an ``mplsoccer.Pitch`` in the canonical metre frame (105×68).

    ``line_zorder`` stays under markers by default. A heatmap that paints the
    whole pitch passes a higher value so the area, circle and halfway line
    stay visible. Pads are metres of gutter around the 105×68 frame.
    """
    return Pitch(
        pitch_type="custom",
        pitch_length=PITCH_LENGTH,
        pitch_width=PITCH_WIDTH,
        pitch_color="#0e1117",
        line_color="#c7d5cc",
        linewidth=1.2,
        line_alpha=line_alpha,
        line_zorder=line_zorder,
        pad_top=pad_top,
        pad_bottom=pad_bottom,
        pad_left=pad_left,
        pad_right=pad_right,
        axis=False,
        label=False,
        tick=False,
        goal_type="box",
        spot_scale=0.004,
        stripe=False,
    )


def plot_x(x: float, *, venue: str) -> float:
    """Place an event on the full pitch: home attacks left, away attacks right.

    The canonical ``x`` is already in the attacking frame, in metres. Home is
    mirrored so that side attacks toward ``x=0``; away keeps ``x`` unchanged.
    """
    if venue == "home":
        return PITCH_LENGTH - x
    return x


def plot_y(y: float, *, venue: str) -> float:
    """Keep left and right flanks consistent after home/away ``x`` orientation.

    The canonical ``y`` is in the attacking frame, in metres. Home mirrors
    ``x`` only. Away keeps ``x`` (attack to the right), so ``y`` is mirrored;
    otherwise a 3 and a 4 trade touchlines.
    """
    if venue == "home":
        return PITCH_WIDTH - y
    return y
```

El docstring de `plot_y` se copia tal cual está hoy en `shot_map.py`, aunque la implementación espeja al local y no a la visita. El test de `test_pass_network.py` fija ese comportamiento. No corregir el texto en esta tarea.

En `shot_map.py`, borrar los cuerpos de `plot_x` y `plot_y`. Importar los de `pitch` y dejarlos en `__all__`:

```python
from lpf.analytics.viz.pitch import plot_x, plot_y
```

Quitar `PITCH_LENGTH, PITCH_WIDTH` del import de `shot_map.py` solo si ya nadie en ese archivo los usa. Hoy `plot_x` / `plot_y` eran los únicos usos: el import de esos dos nombres se va con las funciones.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_geometry.py tests/unit/test_pass_network.py::test_plot_y_mirrors_home_flanks_only tests/unit/test_shot_map_vs_rival.py tests/smoke/test_plot_xt_surface.py -v`

Expected: PASS. La superficie sigue llamando `make_pitch(line_zorder=2)` y no se toca `xt.py`.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/pitch.py src/lpf/analytics/viz/shot_map.py tests/unit/test_pitch_geometry.py
git commit -m "Move pitch orientation next to the shared pitch constructor."
```

---

### Task 2: Chrome compartido

**Files:**
- Create: `src/lpf/analytics/viz/chrome.py`
- Modify: `src/lpf/analytics/viz/shot_map.py`
- Modify: `src/lpf/analytics/viz/pass_map.py`
- Modify: `src/lpf/analytics/viz/pass_network.py`
- Modify: `src/lpf/analytics/viz/pass_heatmap.py`
- Modify: `src/lpf/analytics/viz/hbar.py`
- Modify: `src/lpf/analytics/viz/action_xt.py`
- Test: `tests/unit/test_viz_chrome.py`

**Interfaces:**
- Consumes: `plot_x` y `plot_y` de Task 1. Constantes de `style.py`: `LEAGUE_NAME`, `COVERAGE_INCOMPLETE_LABEL`, `STAMP_COLOR`, `FONT_FAMILY`, `FOOTER_SIZE`, `SUBTITLE_SIZE`, `ATTACK_LABEL`, `format_unlocated`.
- Produces: `league_line(anio: str | int | None) -> str`, `stamp_incomplete_coverage(ax) -> None`, `stamp_unlocated(ax, count: int) -> None`, `attack_direction(ax, *, attacks_left: bool) -> None`, `club_venue(equipo: str, home_slug: str, away_slug: str) -> str | None`, `summary_from_meta(coverage: Coverage) -> CoverageSummary`, `cobertura_incompleta(summary: CoverageSummary) -> bool`.

`_new_shot_map_axes` se queda en `shot_map.py` hasta la Task 10. Pass map, network y heatmap todavía lo importan.

- [ ] **Step 1: Write the failing test**

Crear `tests/unit/test_viz_chrome.py`:

```python
"""Shared header, footer, and coverage helpers."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.viz.chrome import (
    cobertura_incompleta,
    league_line,
    stamp_incomplete_coverage,
    stamp_unlocated,
)
from lpf.analytics.viz.style import COVERAGE_INCOMPLETE_LABEL, LEAGUE_NAME
from lpf.core.coverage import Coverage, CoverageSummary


def test_league_line_appends_a_four_digit_year() -> None:
    assert league_line(2025) == f"{LEAGUE_NAME} — 2025"
    assert league_line("2026") == f"{LEAGUE_NAME} — 2026"
    assert league_line(None) == LEAGUE_NAME
    assert league_line("26") == LEAGUE_NAME


def test_cobertura_incompleta_is_false_only_for_a_complete_match() -> None:
    complete = CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1)
    partial = CoverageSummary(complete=0, partial=1, missing=0, unknown=0, total=1)
    assert cobertura_incompleta(complete) is False
    assert cobertura_incompleta(partial) is True


def test_unlocated_stamp_draws_nothing_when_the_count_is_zero() -> None:
    fig, ax = plt.subplots()
    stamp_unlocated(ax, 0)
    assert ax.texts == []
    stamp_incomplete_coverage(ax)
    assert COVERAGE_INCOMPLETE_LABEL in {text.get_text() for text in ax.texts}
    plt.close(fig)
    assert Coverage.complete is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_viz_chrome.py -v`

Expected: FAIL with `ModuleNotFoundError` for `lpf.analytics.viz.chrome`.

- [ ] **Step 3: Write minimal implementation**

Crear `src/lpf/analytics/viz/chrome.py` moviendo los cuerpos, sin el guion bajo. Copiar el cuerpo de cada función tal como está hoy. No cambiar coordenadas, colores ni el texto.

`league_line`, `stamp_incomplete_coverage` y `stamp_unlocated` salen de `shot_map.py` (`_league_line`, `_stamp_incomplete_coverage`, `_stamp_unlocated`).

`club_venue`, `summary_from_meta` y `cobertura_incompleta` salen de `shot_map.py` (`_club_venue`, `_summary_from_meta`, `_cobertura_incompleta`). Las firmas quedan iguales. `summary_from_meta` sigue importando `Coverage` y `CoverageSummary` desde `lpf.core.coverage`.

`attack_direction` es el cuerpo actual de `pass_map._draw_attack_direction`. La firma pasa a `attack_direction(ax, *, attacks_left: bool) -> None`.

En `shot_map.py`, borrar esos cuerpos y dejar alias para que el archivo siga compilando hasta la Task 5:

```python
from lpf.analytics.viz.chrome import (
    club_venue as _club_venue,
    cobertura_incompleta as _cobertura_incompleta,
    league_line as _league_line,
    stamp_incomplete_coverage as _stamp_incomplete_coverage,
    stamp_unlocated as _stamp_unlocated,
    summary_from_meta as _summary_from_meta,
)
```

Esos alias son privados de `shot_map.py`. No entran en `__all__`.

En `pass_map.py`:

- Importar `attack_direction`, `club_venue`, `cobertura_incompleta`, `league_line`, `stamp_incomplete_coverage`, `stamp_unlocated`, `summary_from_meta` desde `chrome`.
- Importar `plot_x` y `plot_y` desde `pitch`.
- Importar solo `_new_shot_map_axes` desde `shot_map`.
- Borrar `_draw_attack_direction`.
- Reemplazar cada llamada `_draw_attack_direction(...)` por `attack_direction(...)`, `_league_line` por `league_line`, y lo mismo con el resto de los alias.

En `pass_network.py` y `pass_heatmap.py`, el mismo cambio de imports. Donde decían `from lpf.analytics.viz.pass_map import _draw_attack_direction`, pasan a `attack_direction` de `chrome`. Siguen importando `_new_shot_map_axes` desde `shot_map` (el heatmap no lo usa: el heatmap tiene `_new_pass_heatmap_axes` y no importa la fábrica del shot map; no le agregues ese import).

En `hbar.py`, la línea `from lpf.analytics.viz.shot_map import _league_line` pasa a `from lpf.analytics.viz.chrome import league_line`. Las dos llamadas `_league_line(...)` pasan a `league_line(...)`.

En `action_xt.py`, el mismo reemplazo de `_league_line`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_viz_chrome.py tests/unit/test_shot_map_grammar.py tests/unit/test_pass_map_grammar.py tests/unit/test_pass_heatmap_grammar.py tests/unit/test_pass_network_grammar.py tests/smoke/test_plot_xt_bars.py tests/smoke/test_plot_action_xt_chain.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/chrome.py src/lpf/analytics/viz/shot_map.py src/lpf/analytics/viz/pass_map.py src/lpf/analytics/viz/pass_network.py src/lpf/analytics/viz/pass_heatmap.py src/lpf/analytics/viz/hbar.py src/lpf/analytics/viz/action_xt.py tests/unit/test_viz_chrome.py
git commit -m "Share league line, stamps, and the attack arrow outside shot map."
```

---

### Task 3: Tres layouts

**Files:**
- Create: `src/lpf/analytics/viz/pitch_layout.py`
- Test: `tests/unit/test_pitch_layout.py`

**Interfaces:**
- Consumes: `make_pitch` de Task 1. `PITCH_LENGTH`, `PITCH_WIDTH`. `PITCH_BACKGROUND` de `style.py`.
- Produces:
  - `Gutter(left_x: float, right_x: float, y: float, left_rotation: float = 90, right_rotation: float = 270)` frozen.
  - `PitchFrame(figure, ax_head, ax_pitch, ax_foot, pitch, ax_panel, gutter)`.
  - `StandardPitchLayout.build() -> PitchFrame`.
  - `HeatmapPitchLayout(panel: bool = False).build() -> PitchFrame`.
  - `ChainPitchLayout.build() -> PitchFrame`.

- [ ] **Step 1: Write the failing test**

Crear `tests/unit/test_pitch_layout.py`:

```python
"""Figure geometry for the three pitch layouts."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from lpf.analytics.viz.pitch import make_pitch
from lpf.analytics.viz.pitch_layout import (
    ChainPitchLayout,
    Gutter,
    HeatmapPitchLayout,
    StandardPitchLayout,
)

_STANDARD_GUTTER = Gutter(-7.5, 112.5, 34.0)


def _xlim(pitch_call) -> tuple[float, float]:
    fig, ax = plt.subplots()
    pitch_call.draw(ax=ax)
    limits = ax.get_xlim()
    plt.close(fig)
    return limits


def test_standard_layout_gutter_comes_from_the_eight_metre_pad() -> None:
    frame = StandardPitchLayout().build()
    assert frame.ax_panel is None
    assert frame.gutter == _STANDARD_GUTTER
    assert frame.ax_pitch.get_xlim() == _xlim(make_pitch())
    assert frame.figure.get_size_inches() == pytest.approx((10.5, 9.5))
    plt.close(frame.figure)


def test_heatmap_layout_keeps_the_standard_gutter_on_a_wider_pad() -> None:
    plain = HeatmapPitchLayout(panel=False).build()
    assert plain.ax_panel is None
    assert plain.gutter == _STANDARD_GUTTER
    assert plain.ax_pitch.get_xlim() == _xlim(
        make_pitch(pad_left=18.0, pad_right=14.0, line_zorder=5, line_alpha=0.95)
    )
    plt.close(plain.figure)

    panel = HeatmapPitchLayout(panel=True).build()
    assert panel.ax_panel is not None
    assert panel.gutter == _STANDARD_GUTTER
    assert panel.figure.get_size_inches() == pytest.approx((13.8, 9.5))
    plt.close(panel.figure)


def test_chain_layout_has_a_panel_and_no_gutter() -> None:
    frame = ChainPitchLayout().build()
    assert frame.ax_panel is not None
    assert frame.gutter is None
    assert frame.figure.get_size_inches() == pytest.approx((12.5, 7.8))
    assert frame.ax_pitch.get_xlim() == _xlim(
        make_pitch(
            pad_left=1.0,
            pad_right=1.0,
            pad_top=0.3,
            pad_bottom=0.3,
            line_zorder=2,
        )
    )
    plt.close(frame.figure)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_layout.py -v`

Expected: FAIL with `ModuleNotFoundError` for `pitch_layout`.

- [ ] **Step 3: Write minimal implementation**

Crear `src/lpf/analytics/viz/pitch_layout.py`.

`StandardPitchLayout` y `HeatmapPitchLayout` usan un helper privado `_three_band_figure`. `ChainPitchLayout` no lo usa.

```python
"""Three pitch-card layouts. Each one builds axes and reports its gutter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from matplotlib.figure import Figure

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.viz.pitch import make_pitch
from lpf.analytics.viz.style import PITCH_BACKGROUND


@dataclass(frozen=True)
class Gutter:
    left_x: float
    right_x: float
    y: float
    left_rotation: float = 90
    right_rotation: float = 270


@dataclass
class PitchFrame:
    figure: Figure
    ax_head: Any
    ax_pitch: Any
    ax_foot: Any
    pitch: Any
    ax_panel: Any | None
    gutter: Gutter | None


def _style_band(ax: Any) -> None:
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_facecolor(PITCH_BACKGROUND)


def _three_band_figure(
    *,
    figsize: tuple[float, float],
    panel: bool,
    wspace: float,
) -> tuple[Figure, Any, Any, Any, Any | None]:
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    height_ratios = [0.2, 1.0, 0.36]
    fig = plt.figure(figsize=figsize, facecolor=PITCH_BACKGROUND)
    if not panel:
        grid = GridSpec(3, 1, height_ratios=height_ratios, hspace=0.06, figure=fig)
        ax_head = fig.add_subplot(grid[0])
        ax_pitch = fig.add_subplot(grid[1])
        ax_foot = fig.add_subplot(grid[2])
        ax_panel = None
    else:
        grid = GridSpec(
            3,
            2,
            height_ratios=height_ratios,
            width_ratios=[3.55, 1.0],
            hspace=0.06,
            wspace=wspace,
            figure=fig,
        )
        ax_head = fig.add_subplot(grid[0, 0])
        ax_pitch = fig.add_subplot(grid[1, 0])
        ax_panel = fig.add_subplot(grid[1, 1])
        ax_foot = fig.add_subplot(grid[2, 0])
        ax_panel.set_facecolor(PITCH_BACKGROUND)
    for ax in (ax_head, ax_foot):
        _style_band(ax)
    return fig, ax_head, ax_pitch, ax_foot, ax_panel


def _gutter_from_pad(pad_left: float, pad_right: float) -> Gutter:
    return Gutter(
        left_x=-(pad_left - 0.5),
        right_x=PITCH_LENGTH + (pad_right - 0.5),
        y=PITCH_WIDTH / 2.0,
    )


class StandardPitchLayout:
    def build(self) -> PitchFrame:
        fig, ax_head, ax_pitch, ax_foot, ax_panel = _three_band_figure(
            figsize=(10.5, 9.5),
            panel=False,
            wspace=0.0,
        )
        pitch = make_pitch(
            pad_left=8.0,
            pad_right=8.0,
            pad_top=0.5,
            pad_bottom=0.5,
            line_zorder=0.9,
            line_alpha=0.85,
        )
        pitch.draw(ax=ax_pitch)
        return PitchFrame(
            figure=fig,
            ax_head=ax_head,
            ax_pitch=ax_pitch,
            ax_foot=ax_foot,
            pitch=pitch,
            ax_panel=ax_panel,
            gutter=_gutter_from_pad(8.0, 8.0),
        )


class HeatmapPitchLayout:
    def __init__(self, panel: bool = False) -> None:
        self.panel = panel

    def build(self) -> PitchFrame:
        figsize = (13.8, 9.5) if self.panel else (10.5, 9.5)
        fig, ax_head, ax_pitch, ax_foot, ax_panel = _three_band_figure(
            figsize=figsize,
            panel=self.panel,
            wspace=0.06,
        )
        pitch = make_pitch(
            pad_left=18.0,
            pad_right=14.0,
            pad_top=0.5,
            pad_bottom=0.5,
            line_zorder=5,
            line_alpha=0.95,
        )
        pitch.draw(ax=ax_pitch)
        return PitchFrame(
            figure=fig,
            ax_head=ax_head,
            ax_pitch=ax_pitch,
            ax_foot=ax_foot,
            pitch=pitch,
            ax_panel=ax_panel,
            gutter=Gutter(-7.5, 112.5, 34.0),
        )


class ChainPitchLayout:
    def build(self) -> PitchFrame:
        import matplotlib.pyplot as plt
        from matplotlib.gridspec import GridSpec

        fig = plt.figure(figsize=(12.5, 7.8), facecolor=PITCH_BACKGROUND)
        outer = GridSpec(
            3,
            1,
            height_ratios=[0.16, 1.0, 0.12],
            hspace=0.02,
            figure=fig,
            left=0.02,
            right=0.98,
            top=0.97,
            bottom=0.03,
        )
        cols = {"width_ratios": [3.1, 1.0], "wspace": 0.03}
        top = outer[0].subgridspec(1, 2, **cols)
        mid = outer[1].subgridspec(1, 2, **cols)
        bot = outer[2].subgridspec(1, 2, **cols)
        ax_head = fig.add_subplot(top[0, 0])
        ax_pitch = fig.add_subplot(mid[0, 0])
        ax_panel = fig.add_subplot(mid[0, 1])
        ax_foot = fig.add_subplot(bot[0, 0])
        for ax in (ax_head, ax_panel, ax_foot):
            _style_band(ax)
        pitch = make_pitch(
            pad_left=1.0,
            pad_right=1.0,
            pad_top=0.3,
            pad_bottom=0.3,
            line_zorder=2,
            line_alpha=0.85,
        )
        pitch.draw(ax=ax_pitch)
        return PitchFrame(
            figure=fig,
            ax_head=ax_head,
            ax_pitch=ax_pitch,
            ax_foot=ax_foot,
            pitch=pitch,
            ax_panel=ax_panel,
            gutter=None,
        )
```

No crear las celdas derecha de arriba y de abajo en la cadena. El código de arriba no las crea.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_layout.py tests/smoke/test_plot_xt_surface.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/pitch_layout.py tests/unit/test_pitch_layout.py
git commit -m "Add the three pitch layouts and their gutter geometry."
```

---

### Task 4: PitchCard y Sideline

**Files:**
- Create: `src/lpf/analytics/viz/pitch_card.py`
- Test: `tests/unit/test_pitch_card.py`

**Interfaces:**
- Consumes: `PitchFrame`, `Gutter`, `StandardPitchLayout`, `HeatmapPitchLayout`, `ChainPitchLayout` de Task 3. `SIDELINE_SIZE` y `FONT_FAMILY` de `style.py`.
- Produces:
  - `ZoneTarget(ax, pitch=None, x=None, y=None, rotation=None)`.
  - `PitchZone` protocol con `render(self, target: ZoneTarget) -> None`.
  - `Sideline(text: str, *, zorder: float | None = None, clip_on: bool | None = None)`.
  - `PitchCard(layout)` con `side_left`, `side_right`, `title`, `content`, `foot`, `panel` devolviendo `PitchCard`, y `figure() -> Figure`.

- [ ] **Step 1: Write the failing test**

Crear `tests/unit/test_pitch_card.py`:

```python
"""PitchCard slot rules and sideline placement."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from lpf.analytics.viz.pitch_card import PitchCard, Sideline, ZoneTarget
from lpf.analytics.viz.pitch_layout import (
    ChainPitchLayout,
    HeatmapPitchLayout,
    StandardPitchLayout,
)


class Probe:
    def __init__(self, name: str, order: list[str]) -> None:
        self.name = name
        self.order = order

    def render(self, target: ZoneTarget) -> None:
        self.order.append(self.name)


def _card(order: list[str], layout: object | None = None) -> PitchCard:
    card = PitchCard(layout or StandardPitchLayout())
    return (
        card.title(Probe("title", order))
        .content(Probe("content", order))
        .foot(Probe("foot", order))
    )


def test_draw_order_is_content_sides_title_foot_panel() -> None:
    order: list[str] = []
    card = _card(order, HeatmapPitchLayout(panel=True))
    card.side_left(Probe("side_left", order))
    card.side_right(Probe("side_right", order))
    card.panel(Probe("panel", order))
    fig = card.figure()
    assert order == ["content", "side_left", "side_right", "title", "foot", "panel"]
    plt.close(fig)


def test_sideline_lands_on_the_layout_gutter() -> None:
    order: list[str] = []
    fig = (
        _card(order)
        .side_left(Sideline("Local"))
        .side_right(Sideline("Visita"))
        .figure()
    )
    found = {
        text.get_text(): (text.get_position(), text.get_rotation())
        for ax in fig.axes
        for text in ax.texts
    }
    assert found["Local"][0] == pytest.approx((-7.5, 34.0))
    assert found["Local"][1] == pytest.approx(90)
    assert found["Visita"][0] == pytest.approx((112.5, 34.0))
    assert found["Visita"][1] == pytest.approx(270)
    plt.close(fig)


def test_missing_zones_are_named_in_order() -> None:
    card = PitchCard(StandardPitchLayout()).content(Probe("content", []))
    with pytest.raises(ValueError, match="PitchCard is missing title, foot"):
        card.figure()


def test_one_side_is_rejected() -> None:
    card = _card([]).side_left(Sideline("solo"))
    with pytest.raises(
        ValueError, match="PitchCard side_left and side_right are set together"
    ):
        card.figure()


def test_sides_on_the_chain_are_rejected() -> None:
    order: list[str] = []
    card = (
        _card(order, ChainPitchLayout())
        .panel(Probe("panel", order))
        .side_left(Sideline("a"))
        .side_right(Sideline("b"))
    )
    with pytest.raises(ValueError, match="PitchCard sides need a gutter"):
        card.figure()


def test_panel_must_match_the_layout() -> None:
    with pytest.raises(ValueError, match="PitchCard panel does not match the layout"):
        _card([]).panel(Probe("panel", [])).figure()
    with pytest.raises(ValueError, match="PitchCard panel does not match the layout"):
        _card([], HeatmapPitchLayout(panel=True)).figure()


def test_a_slot_cannot_be_set_twice_or_after_build() -> None:
    card = _card([])
    with pytest.raises(ValueError, match="PitchCard.title was already set"):
        card.title(Probe("title", []))
    fig = card.figure()
    with pytest.raises(ValueError, match="PitchCard.figure\\(\\) was already called"):
        card.figure()
    with pytest.raises(ValueError, match="PitchCard is already built"):
        card.foot(Probe("foot", []))
    plt.close(fig)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_card.py -v`

Expected: FAIL with `ModuleNotFoundError` for `pitch_card`.

- [ ] **Step 3: Write minimal implementation**

Crear `src/lpf/analytics/viz/pitch_card.py` con este módulo completo:

```python
"""Fluent pitch card. Layouts build the axes; zones draw into them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from matplotlib.figure import Figure

from lpf.analytics.viz.pitch_layout import PitchFrame
from lpf.analytics.viz.style import FONT_FAMILY, SIDELINE_SIZE


@dataclass
class ZoneTarget:
    ax: Any
    pitch: Any | None = None
    x: float | None = None
    y: float | None = None
    rotation: float | None = None


class PitchZone(Protocol):
    def render(self, target: ZoneTarget) -> None:
        """Draw this zone into ``target``."""


class Sideline:
    """Gutter name. Position and rotation come from the layout."""

    def __init__(
        self,
        text: str,
        *,
        zorder: float | None = None,
        clip_on: bool | None = None,
    ) -> None:
        self.text = text
        self.zorder = zorder
        self.clip_on = clip_on

    def render(self, target: ZoneTarget) -> None:
        extra: dict[str, Any] = {}
        if self.zorder is not None:
            extra["zorder"] = self.zorder
        if self.clip_on is not None:
            extra["clip_on"] = self.clip_on
        target.ax.text(
            target.x,
            target.y,
            self.text,
            rotation=target.rotation,
            ha="center",
            va="center",
            color="white",
            fontsize=SIDELINE_SIZE,
            fontfamily=FONT_FAMILY,
            **extra,
        )


class _Layout(Protocol):
    def build(self) -> PitchFrame:
        """Create the figure, axes, pitch, and gutter."""


class PitchCard:
    def __init__(self, layout: _Layout) -> None:
        self._layout = layout
        self._slots: dict[str, PitchZone | None] = {
            "side_left": None,
            "side_right": None,
            "title": None,
            "content": None,
            "foot": None,
            "panel": None,
        }
        self._built = False

    def side_left(self, zone: PitchZone) -> PitchCard:
        return self._set("side_left", zone)

    def side_right(self, zone: PitchZone) -> PitchCard:
        return self._set("side_right", zone)

    def title(self, zone: PitchZone) -> PitchCard:
        return self._set("title", zone)

    def content(self, zone: PitchZone) -> PitchCard:
        return self._set("content", zone)

    def foot(self, zone: PitchZone) -> PitchCard:
        return self._set("foot", zone)

    def panel(self, zone: PitchZone) -> PitchCard:
        return self._set("panel", zone)

    def _set(self, name: str, zone: PitchZone) -> PitchCard:
        if self._built:
            raise ValueError("PitchCard is already built")
        if self._slots[name] is not None:
            raise ValueError(f"PitchCard.{name} was already set")
        self._slots[name] = zone
        return self

    def figure(self) -> Figure:
        if self._built:
            raise ValueError("PitchCard.figure() was already called")
        missing = [
            name
            for name in ("title", "content", "foot")
            if self._slots[name] is None
        ]
        if missing:
            raise ValueError("PitchCard is missing " + ", ".join(missing))

        frame = self._layout.build()
        try:
            self._check_frame(frame)
        except ValueError:
            import matplotlib.pyplot as plt

            plt.close(frame.figure)
            raise

        self._built = True
        assert self._slots["content"] is not None
        assert self._slots["title"] is not None
        assert self._slots["foot"] is not None
        self._slots["content"].render(
            ZoneTarget(ax=frame.ax_pitch, pitch=frame.pitch)
        )
        left = self._slots["side_left"]
        right = self._slots["side_right"]
        if left is not None and right is not None and frame.gutter is not None:
            gutter = frame.gutter
            left.render(
                ZoneTarget(
                    ax=frame.ax_pitch,
                    x=gutter.left_x,
                    y=gutter.y,
                    rotation=gutter.left_rotation,
                )
            )
            right.render(
                ZoneTarget(
                    ax=frame.ax_pitch,
                    x=gutter.right_x,
                    y=gutter.y,
                    rotation=gutter.right_rotation,
                )
            )
        self._slots["title"].render(ZoneTarget(ax=frame.ax_head))
        self._slots["foot"].render(ZoneTarget(ax=frame.ax_foot))
        panel = self._slots["panel"]
        if panel is not None:
            self._slots["panel"].render(ZoneTarget(ax=frame.ax_panel))
        return frame.figure

    def _check_frame(self, frame: PitchFrame) -> None:
        has_panel = frame.ax_panel is not None
        if (self._slots["panel"] is not None) != has_panel:
            raise ValueError("PitchCard panel does not match the layout")
        left = self._slots["side_left"]
        right = self._slots["side_right"]
        if (left is None) != (right is None):
            raise ValueError("PitchCard side_left and side_right are set together")
        if left is not None and frame.gutter is None:
            raise ValueError("PitchCard sides need a gutter")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_card.py tests/unit/test_pitch_layout.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/pitch_card.py tests/unit/test_pitch_card.py
git commit -m "Add the pitch card that places gutter names from the layout."
```

---

### Task 5: Shot map sobre la card

**Files:**
- Modify: `src/lpf/analytics/viz/shot_map.py`
- Test: los tests de shot map que ya existen. No se agrega un test de gramática nuevo.

**Interfaces:**
- Consumes: `PitchCard`, `Sideline`, `StandardPitchLayout`, `ZoneTarget`, `league_line`, `stamp_incomplete_coverage`, `stamp_unlocated`.
- Produces: `ShotMarks`, `ShotMapVsRivalTitle`, `ShotMapVsRivalFoot`, `ShotMapPlayerTitle`, `ShotMapPlayerFoot`. `ShotMap.vs_rival` y `ShotMap.player` no cambian de firma ni de result dict.

- [ ] **Step 1: Write the failing test**

No hay un comportamiento nuevo. El fallo de esta tarea es de estructura, y se comprueba así:

```python
def test_shot_map_draws_through_sideline() -> None:
    import ast
    from pathlib import Path

    source = Path("src/lpf/analytics/viz/shot_map.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in {-7.5, 112.5}
    ]
    assert numbers == []
```

Agregarlo a `tests/unit/test_pitch_card.py`. Hoy `shot_map.py` todavía tiene esos literales en `_draw_vs_rival` y `_draw_player`, así que el test falla.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_card.py::test_shot_map_draws_through_sideline -v`

Expected: FAIL (`assert numbers == []` con los cuatro literales).

- [ ] **Step 3: Write minimal implementation**

Borrar `_draw_vs_rival`, `_draw_player` y los alias de chrome que ya no hagan falta. Borrar el import de `SIDELINE_SIZE` si nadie lo usa. `_new_shot_map_axes` se queda: pass map y pass network todavía lo importan.

`_scatter_shots` se queda como función de módulo. `ShotMarks.render` la llama. No dejar una segunda copia del scatter.

```python
@dataclass(frozen=True)
class _VsRivalDraw:
    drawn: list[tuple[float, float, str, str]]
    legend: dict[str, tuple[int, int]]
    total_home: int
    total_away: int
    sin_ubicacion: int
    scores: ShotMapScoresDict
    cobertura_incompleta: bool
    home_name: str
    away_name: str
    home_slug: str
    away_slug: str
    anio: str
    colors: dict[str, str]


@dataclass(frozen=True)
class _PlayerDraw:
    drawn: list[tuple[float, float, str, str]]
    legend: dict[str, tuple[int, int]]
    total_shots: int
    sin_ubicacion: int
    cobertura_incompleta: bool
    jugador_name: str
    anio: str | int
    equipo: str
    colors: dict[str, str]


class ShotMarks:
    def __init__(self, drawn: list[tuple[float, float, str, str]], colors: dict[str, str]) -> None:
        self.drawn = drawn
        self.colors = colors

    def render(self, target: ZoneTarget) -> None:
        _scatter_shots(target.pitch, target.ax, self.drawn, colors=self.colors)


class ShotMapVsRivalTitle:
    def __init__(self, data: _VsRivalDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        draw_crest(ax, slug=data.home_slug, x=0.3, y=0.45, zoom=0.4, anio=data.anio)
        draw_crest(ax, slug=data.away_slug, x=0.7, y=0.45, zoom=0.4, anio=data.anio)
        ax.text(
            0.5, 0.62,
            format_official_score(data.scores["score_home"], data.scores["score_away"]),
            ha="center", va="center", color="white",
            fontsize=TITLE_SIZE, fontfamily=FONT_FAMILY, fontweight="bold",
        )
        ax.text(
            0.5, 0.22, league_line(data.anio),
            ha="center", va="center", color="#c7d5cc",
            fontsize=SUBTITLE_SIZE, fontfamily=FONT_FAMILY,
        )
        if data.cobertura_incompleta:
            stamp_incomplete_coverage(ax)


class ShotMapVsRivalFoot:
    def __init__(self, data: _VsRivalDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        ax.text(
            0.5, 0.86, format_shots_pair(data.total_home, data.total_away),
            ha="center", va="center", color="white",
            fontsize=FOOTER_SIZE, fontfamily=FONT_FAMILY,
        )
        _draw_split_outcome_legend(ax, data.legend, data.colors)
        stamp_unlocated(ax, data.sin_ubicacion)


class ShotMapPlayerTitle:
    def __init__(self, data: _PlayerDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        ax.text(
            0.5, 0.62, data.jugador_name,
            ha="center", va="center", color="white",
            fontsize=TITLE_SIZE, fontfamily=FONT_FAMILY, fontweight="bold",
        )
        ax.text(
            0.5, 0.22, league_line(data.anio),
            ha="center", va="center", color="#c7d5cc",
            fontsize=SUBTITLE_SIZE, fontfamily=FONT_FAMILY,
        )
        if data.cobertura_incompleta:
            stamp_incomplete_coverage(ax)
        draw_crest(ax, slug=data.equipo, x=0.3, y=0.45, zoom=0.4, anio=data.anio)


class ShotMapPlayerFoot:
    def __init__(self, data: _PlayerDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        ax.text(
            0.5, 0.86, format_shots_total(data.total_shots),
            ha="center", va="center", color="white",
            fontsize=FOOTER_SIZE, fontfamily=FONT_FAMILY,
        )
        _draw_split_outcome_legend(ax, data.legend, data.colors)
        stamp_unlocated(ax, data.sin_ubicacion)
```

Reemplazar el cuerpo de los dos draw por composición. Los métodos `vs_rival` y `player` siguen armando `drawn`, `legend` y la cobertura como hoy, y llaman a estas funciones.

```python
def _compose_vs_rival(**kwargs: Any) -> Any:
    home_color, away_color = vs_rival_colors(kwargs["home_slug"], kwargs["away_slug"])
    data = _VsRivalDraw(
        colors={"home": home_color, "away": away_color},
        **kwargs,
    )
    return (
        PitchCard(StandardPitchLayout())
        .side_left(Sideline(data.home_name))
        .side_right(Sideline(data.away_name))
        .title(ShotMapVsRivalTitle(data))
        .content(ShotMarks(data.drawn, data.colors))
        .foot(ShotMapVsRivalFoot(data))
        .figure()
    )


def _compose_player(**kwargs: Any) -> Any:
    data = _PlayerDraw(colors=player_colors(kwargs["equipo"]), **kwargs)
    return (
        PitchCard(StandardPitchLayout())
        .side_left(Sideline("Como local"))
        .side_right(Sideline("Como visitante"))
        .title(ShotMapPlayerTitle(data))
        .content(ShotMarks(data.drawn, data.colors))
        .foot(ShotMapPlayerFoot(data))
        .figure()
    )
```

`vs_rival` llama `_compose_vs_rival` con los mismos argumentos que hoy le pasaba a `_draw_vs_rival`. `player` hace lo mismo con `_compose_player`. No pases `colors` desde afuera: lo calcula la función de composición.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_card.py::test_shot_map_draws_through_sideline tests/unit/test_shot_map_vs_rival.py tests/unit/test_shot_map_player.py tests/unit/test_shot_map_grammar.py tests/unit/test_shot_map_crests.py tests/unit/test_shot_map_load_scope.py tests/unit/test_shot_map_located.py tests/contract/test_shot_map_cli.py tests/smoke/test_plot_shot_map_player.py tests/smoke/test_plot_shot_map_vs_rival.py -q`

Expected: PASS. Si un test afirma un texto, una leyenda o la orientación y falla, el dibujo está mal: no se afloja el assert. Si falla porque importaba un privado que ya no existe y no está reexportado, se actualiza el import.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/shot_map.py tests/unit/test_pitch_card.py
git commit -m "Draw both shot maps through the pitch card."
```

---

### Task 6: Pass map sobre la card

**Files:**
- Modify: `src/lpf/analytics/viz/pass_map.py`

**Interfaces:**
- Consumes: `PitchCard`, `Sideline`, `StandardPitchLayout`, `attack_direction`, `league_line`, `stamp_incomplete_coverage`, `stamp_unlocated`.
- Produces: `PassMapTitle`, `PassMapArrows`, `PassMapFoot`. `PassMap.player` no cambia de firma ni de result dict. Este módulo deja de importar `shot_map`.

- [ ] **Step 1: Write the failing test**

Agregar a `tests/unit/test_pitch_card.py`:

```python
def test_pass_map_does_not_import_shot_map_or_hardcode_the_gutter() -> None:
    import ast
    from pathlib import Path

    source = Path("src/lpf/analytics/viz/pass_map.py").read_text(encoding="utf-8")
    assert "lpf.analytics.viz.shot_map" not in source
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in {-7.5, 112.5}
    ]
    assert numbers == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_card.py::test_pass_map_does_not_import_shot_map_or_hardcode_the_gutter -v`

Expected: FAIL porque `pass_map.py` todavía importa `_new_shot_map_axes` y escribe `-7.5` / `112.5`.

- [ ] **Step 3: Write minimal implementation**

Borrar `_draw_player_passes`. Borrar el import de `_new_shot_map_axes`.

`_draw_pass_arrows` se queda. `PassMapArrows.render` lo llama con `target.pitch` y `target.ax`.

Dataclass congelado `_PassMapDraw` con los mismos campos que hoy recibe `_draw_player_passes`: `drawn`, `legend`, `total_passes`, `sin_ubicacion`, `cobertura_incompleta`, `jugador_name`, `anio`, `equipo`, `club_venue`, `home_name`, `away_name`, `fixture_line`.

`PassMapTitle.render` escribe, sobre `target.ax`, el nombre del jugador en `(0.5, 0.62)` bold blanco `TITLE_SIZE`, `league_line(anio)` en `(0.5, 0.33)` color `#c7d5cc` `SUBTITLE_SIZE`, `fixture_line` en `(0.5, 0.11)` con el mismo estilo de subtítulo, el sello si `cobertura_incompleta`, y `draw_crest(..., slug=equipo, x=0.05, y=0.45, zoom=0.4, anio=anio)`.

`PassMapFoot.render` llama `attack_direction(target.ax, attacks_left=club_venue == "home")`, el total con `format_passes_total(total_passes)` en `(0.5, 0.67)` blanco `FOOTER_SIZE`, `_draw_pass_outcome_legend`, y `stamp_unlocated`.

`PassMap.player` arma los datos como hoy y devuelve el mismo `PassMapResultDict`. La figura sale de:

```python
figure = (
    PitchCard(StandardPitchLayout())
    .side_left(Sideline(away_name))
    .side_right(Sideline(home_name))
    .title(PassMapTitle(data))
    .content(PassMapArrows(data))
    .foot(PassMapFoot(data))
    .figure()
)
```

`away_name` a la izquierda y `home_name` a la derecha. No invertirlos.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_card.py::test_pass_map_does_not_import_shot_map_or_hardcode_the_gutter tests/unit/test_pass_map_player.py tests/unit/test_pass_map_grammar.py tests/unit/test_pass_map_load_scope.py tests/integration/test_quickstart_pass_map.py tests/contract/test_pass_map_cli.py tests/smoke/test_plot_pass_map_player.py -q`

Expected: PASS. Misma regla que en la Task 5 si un assert de comportamiento falla.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/pass_map.py tests/unit/test_pitch_card.py
git commit -m "Draw the pass map through the pitch card."
```

---

### Task 7: Pass network sobre la card

**Files:**
- Modify: `src/lpf/analytics/viz/pass_network.py`

**Interfaces:**
- Consumes: `PitchCard`, `Sideline`, `StandardPitchLayout`, `attack_direction`, `league_line`, `stamp_incomplete_coverage`, `stamp_unlocated`. El dataclass que ya existe, `_BuiltNetwork`.
- Produces: `PassNetworkTitle`, `PassNetworkMarks`, `PassNetworkFoot`. `PassNetwork.club` no cambia de firma ni de result dict. Este módulo deja de importar `shot_map`.

- [ ] **Step 1: Write the failing test**

Agregar a `tests/unit/test_pitch_card.py` el mismo chequeo de la Task 6, con el archivo `src/lpf/analytics/viz/pass_network.py` y el nombre `test_pass_network_does_not_import_shot_map_or_hardcode_the_gutter`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_card.py::test_pass_network_does_not_import_shot_map_or_hardcode_the_gutter -v`

Expected: FAIL.

- [ ] **Step 3: Write minimal implementation**

Borrar `_draw_network`, `_compose_header`, `_compose_sidelines` y `_compose_footer`. Borrar el import de `_new_shot_map_axes`.

Dejar `_draw_network_edges`, `_draw_network_nodes` y `_label_network_nodes`. `PassNetworkMarks.render` hace lo que hoy hace el medio de `_draw_network`: color primario del equipo, filtra `edge.drawn`, arma `nodes_by_id`, y llama a esas tres funciones con `target.pitch` y `target.ax`. El escudo no va en esta zona.

`PassNetworkTitle.render` es el cuerpo de `_compose_header`, con `league_line` y `stamp_incomplete_coverage`, más `draw_crest(target.ax, slug=built.equipo, x=0.05, y=0.45, zoom=0.4, anio=built.anio)`.

`PassNetworkFoot.render` es el cuerpo de `_compose_footer`: `attack_direction(target.ax, attacks_left=built.venue == "home")`, la línea `format_network_passes_line` en `(0.5, 0.67)`, la línea de conexiones en `(0.5, 0.48)`, y `stamp_unlocated(target.ax, built.sin_ubicacion)`.

`PassNetwork.club` sigue construyendo el `_BuiltNetwork` como hoy. La figura sale de:

```python
home_name = display_name_from_slug(built.home_slug)
away_name = display_name_from_slug(built.away_slug)
figure = (
    PitchCard(StandardPitchLayout())
    .side_left(Sideline(away_name))
    .side_right(Sideline(home_name))
    .title(PassNetworkTitle(built))
    .content(PassNetworkMarks(built))
    .foot(PassNetworkFoot(built))
    .figure()
)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_card.py::test_pass_network_does_not_import_shot_map_or_hardcode_the_gutter tests/unit/test_pass_network.py tests/unit/test_pass_network_grammar.py tests/unit/test_pass_network_load_scope.py tests/integration/test_quickstart_pass_network.py tests/contract/test_pass_network_cli.py tests/smoke/test_plot_pass_network.py tests/smoke/test_analyze_pass_network.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/pass_network.py tests/unit/test_pitch_card.py
git commit -m "Draw the passing network through the pitch card."
```

---

### Task 8: Pass heatmap sobre la card

**Files:**
- Modify: `src/lpf/analytics/viz/pass_heatmap.py`

**Interfaces:**
- Consumes: `PitchCard`, `Sideline`, `HeatmapPitchLayout`, `attack_direction`, `league_line`, `stamp_incomplete_coverage`, `stamp_unlocated`.
- Produces: `HeatmapDraw`, `PassHeatmapTitle`, `PassHeatmapMesh`, `PassHeatmapFoot`, `HeatmapPlayerBars`. `PassHeatmap.fixture`, `.tournament` y `.club` no cambian de firma ni de result dict.

El mesh lo necesita el pie para la colorbar. `HeatmapDraw.mesh` empieza en `None`. `PassHeatmapMesh.render` lo asigna. `PassHeatmapFoot.render` lo lee. El orden de la card garantiza que el mesh ya está.

- [ ] **Step 1: Write the failing test**

Agregar a `tests/unit/test_pitch_card.py`:

```python
def test_pass_heatmap_does_not_build_its_own_pitch() -> None:
    source = Path("src/lpf/analytics/viz/pass_heatmap.py").read_text(encoding="utf-8")
    assert "_heatmap_pitch" not in source
    assert "_new_pass_heatmap_axes" not in source
    assert "lpf.analytics.viz.shot_map" not in source
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in {-7.5, 112.5}
    ]
    assert numbers == []
```

El import de `ast` y `Path` ya está en el archivo de test desde la Task 5. Si el test nuevo queda en el mismo módulo, no los vuelvas a importar.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_card.py::test_pass_heatmap_does_not_build_its_own_pitch -v`

Expected: FAIL.

- [ ] **Step 3: Write minimal implementation**

Borrar `_heatmap_pitch`, `_new_pass_heatmap_axes` y `_draw_heatmap`.

`_draw_player_bars` se queda. `HeatmapPlayerBars.render` lo llama con `target.ax`. No pasar esta barra por `draw_ranked_bars`.

`_draw_count_colorbar` se queda. El pie lo llama.

```python
@dataclass
class HeatmapDraw:
    xs: list[float]
    ys: list[float]
    bins_x: int
    bins_y: int
    equipo: str
    anio: int | str
    kind: HeatmapKind
    scope: str
    matches_aggregated: int
    sin_ubicacion: int
    cobertura_incompleta: bool
    club_venue: str
    home_name: str
    away_name: str
    fixture_line: str | None
    player_counts: list[tuple[str, int]]
    jugadores: bool
    punto: HeatmapPoint
    mesh: Any = None
```

`PassHeatmapMesh.render` es el bloque actual de `bin_statistic` / `pitch.heatmap` (el `if xs` / `else` con `np.array([])`, `vmax`, `edgecolors="#c7d5cc"`, `alpha=0.88`, `mesh.set_zorder(1)`). Usa `target.pitch` y `target.ax`. Al final: `self.data.mesh = mesh`.

`PassHeatmapTitle.render` es el bloque actual del encabezado, sin los `ax_pitch.text` del gutter. Conservar las alturas:

- título en `0.70` si `kind == _KIND_DANGER`, si no `0.62`
- subtítulo en `0.48` si danger, si no `0.46`
- liga en `0.33` si `kind == _KIND_PASSES`, si no `0.28`
- `fixture_line` en `0.11` solo cuando no es `None`
- sello si `cobertura_incompleta`
- `draw_crest(..., x=0.05, y=0.45, zoom=0.4, anio=anio)`

`PassHeatmapFoot.render` es el bloque actual del pie: `attack_direction(target.ax, attacks_left=club_venue == "home")`, total en `0.67`, grilla en `0.50`, `format_matches_aggregated` en `0.40` solo si `scope == "club-tournament"`, `_draw_count_colorbar(target.ax, self.data.mesh)`, `stamp_unlocated`. No dibuja las barras de jugadores.

`HeatmapPlayerBars.render` llama `_draw_player_bars(target.ax, data.player_counts, equipo=data.equipo)`.

La función que hoy llama a `_draw_heatmap` pasa a esto. Los lados solo en `club-match`:

```python
card = (
    PitchCard(HeatmapPitchLayout(panel=data.jugadores))
    .title(PassHeatmapTitle(data))
    .content(PassHeatmapMesh(data))
    .foot(PassHeatmapFoot(data))
)
if data.scope == "club-match":
    card.side_left(Sideline(data.away_name, zorder=6, clip_on=True))
    card.side_right(Sideline(data.home_name, zorder=6, clip_on=True))
if data.jugadores:
    card.panel(HeatmapPlayerBars(data))
return card.figure()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_card.py::test_pass_heatmap_does_not_build_its_own_pitch tests/unit/test_pass_heatmap.py tests/unit/test_pass_heatmap_grammar.py tests/unit/test_pass_heatmap_bins.py tests/unit/test_pass_heatmap_tournament.py tests/unit/test_pass_heatmap_load_scope.py tests/unit/test_danger_pass_heatmap.py tests/integration/test_quickstart_pass_heatmap.py tests/contract/test_pass_heatmap_cli.py tests/smoke/test_plot_pass_heatmap.py tests/smoke/test_plot_danger_pass_heatmap.py tests/smoke/test_analyze_pass_heatmap.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/pass_heatmap.py tests/unit/test_pitch_card.py
git commit -m "Draw pass heatmaps through the pitch card."
```

---

### Task 9: Cadena de action xT sobre la card

**Files:**
- Modify: `src/lpf/analytics/viz/action_xt.py`

**Interfaces:**
- Consumes: `PitchCard`, `ChainPitchLayout`, `league_line`. No usa `Sideline`.
- Produces: `ChainTitle`, `ChainMarks`, `ChainFoot`, `ChainMetrics`. `plot_action_xt_chain` no cambia de firma ni de result dict. `plot_action_xt_bars` no se redibuja: ya usa `draw_ranked_bars` y, desde la Task 2, `league_line`.

- [ ] **Step 1: Write the failing test**

Agregar a `tests/unit/test_pitch_card.py`:

```python
def test_action_chain_does_not_build_its_own_pitch() -> None:
    source = Path("src/lpf/analytics/viz/action_xt.py").read_text(encoding="utf-8")
    assert "_chain_pitch" not in source
    assert "_new_chain_axes" not in source
    assert "lpf.analytics.viz.shot_map" not in source
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_pitch_card.py::test_action_chain_does_not_build_its_own_pitch -v`

Expected: FAIL.

- [ ] **Step 3: Write minimal implementation**

Borrar `_chain_pitch` y `_new_chain_axes`.

Dejar el loop de flechas, `_draw_chain_legend` y `_draw_metrics_table`. Cada uno lo llama una zona.

```python
@dataclass
class _ChainDraw:
    chain: PossessionChain
    club_slug: str | None
    rival_slug: str | None
    pass_color: str
    shot_color: str
    flip: bool
    year: int | None


class ChainMarks:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        # El loop actual de plot_action_xt_chain sobre chain.actions.
        # pitch.arrows / pitch.lines / _draw_threat_along_line / _draw_shirt_circle
        # usan target.pitch y target.ax. No crear ejes acá.
        ...


class ChainFoot:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        _draw_chain_legend(
            target.ax,
            pass_color=self.data.pass_color,
            shot_color=self.data.shot_color,
        )


class ChainMetrics:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        _draw_metrics_table(target.ax, _chain_metrics(self.data.chain))


class ChainTitle:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        club_name = _club_display(data.club_slug, year=data.year)
        if data.rival_slug:
            fixture_line = (
                f"vs {_club_display(data.rival_slug, year=data.year)}"
                f"  ·  Minuto {data.chain.start_minute}"
            )
        else:
            fixture_line = f"Minuto {data.chain.start_minute}"
        ax.text(
            0.5, 0.62, club_name,
            ha="center", va="center", color="white",
            fontsize=TITLE_SIZE, fontfamily=FONT_FAMILY, fontweight="bold",
        )
        ax.text(
            0.5, 0.33, league_line(data.chain.anio),
            ha="center", va="center", color="#c7d5cc",
            fontsize=SUBTITLE_SIZE, fontfamily=FONT_FAMILY,
        )
        ax.text(
            0.5, 0.11, fixture_line,
            ha="center", va="center", color="#c7d5cc",
            fontsize=SUBTITLE_SIZE, fontfamily=FONT_FAMILY,
        )
        if data.club_slug:
            draw_crest(
                ax, slug=data.club_slug, x=0.05, y=0.45, zoom=0.4, anio=data.chain.anio
            )
```

`ChainMarks.render` no se deja con `...`. Se mueve el loop que hoy está en `plot_action_xt_chain`, desde el cálculo de `valued` / `max_threat` / `first_action` hasta el último `first_action = False`, inclusive. Donde el loop dice `ax`, pasa a `target.ax`. Donde dice `pitch`, pasa a `target.pitch`. `flip`, `pass_color`, `shot_color` y `year` salen de `self.data`.

`plot_action_xt_chain` sigue calculando `palette`, `flip` y `year` como hoy, arma `_ChainDraw`, y devuelve el mismo dict. La figura sale de:

```python
figure = (
    PitchCard(ChainPitchLayout())
    .title(ChainTitle(data))
    .content(ChainMarks(data))
    .foot(ChainFoot(data))
    .panel(ChainMetrics(data))
    .figure()
)
```

No llamar a `side_left` ni a `side_right`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_pitch_card.py::test_action_chain_does_not_build_its_own_pitch tests/smoke/test_plot_action_xt_chain.py tests/unit/analytics/test_action_xt_chains_query.py tests/smoke/test_plot_xt_bars.py -q`

Expected: PASS. `plot_action_xt_bars` sigue pasando.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/action_xt.py tests/unit/test_pitch_card.py
git commit -m "Draw the action-threat chain through the pitch card."
```

---

### Task 10: Borrar las fábricas viejas

**Files:**
- Modify: `src/lpf/analytics/viz/shot_map.py` (borrar `_new_shot_map_axes` y los alias de chrome si todavía están)
- Test: `tests/unit/test_viz_imports.py`

**Interfaces:**
- Consumes: nada nuevo.
- Produces: `shot_map.py` ya no tiene `_new_shot_map_axes`. Ningún módulo de la lista importa `lpf.analytics.viz.shot_map`.

- [ ] **Step 1: Write the failing test**

Crear `tests/unit/test_viz_imports.py`:

```python
"""Pitch plots no longer reach into shot_map for shared chrome."""

from __future__ import annotations

from pathlib import Path

_VIZ = Path(__file__).resolve().parents[2] / "src" / "lpf" / "analytics" / "viz"
_DETACHED = (
    "pass_map.py",
    "pass_network.py",
    "pass_heatmap.py",
    "hbar.py",
    "action_xt.py",
)


def test_pitch_modules_do_not_import_shot_map() -> None:
    for name in _DETACHED:
        source = (_VIZ / name).read_text(encoding="utf-8")
        assert "lpf.analytics.viz.shot_map" not in source, name


def test_old_pitch_factories_are_gone() -> None:
    shot = (_VIZ / "shot_map.py").read_text(encoding="utf-8")
    heat = (_VIZ / "pass_heatmap.py").read_text(encoding="utf-8")
    chain = (_VIZ / "action_xt.py").read_text(encoding="utf-8")
    assert "_new_shot_map_axes" not in shot
    assert "_heatmap_pitch" not in heat
    assert "_new_pass_heatmap_axes" not in heat
    assert "_chain_pitch" not in chain
    assert "_new_chain_axes" not in chain
```

`parents[2]` desde `tests/unit/` es la raíz del repo.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_viz_imports.py::test_old_pitch_factories_are_gone -v`

Expected: FAIL porque `_new_shot_map_axes` sigue en `shot_map.py`. El otro test, `test_pitch_modules_do_not_import_shot_map`, tiene que pasar ya: las Tasks 6 a 9 soltaron ese import. Si no pasa, el módulo que lo afirma todavía importa `shot_map` y se corrige ese import antes de seguir. No se borra el assert.

- [ ] **Step 3: Write minimal implementation**

Borrar `_new_shot_map_axes` de `shot_map.py`. Borrar los alias `as _league_line` y compañía si quedaron y nadie en el archivo los usa. `plot_x` y `plot_y` siguen importados desde `pitch` y siguen en `__all__`.

Confirmar con una búsqueda que no quede ninguna llamada a `_new_shot_map_axes`, `_heatmap_pitch`, `_new_pass_heatmap_axes`, `_chain_pitch` o `_new_chain_axes`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_viz_imports.py tests/unit/test_pitch_geometry.py tests/unit/test_viz_chrome.py tests/unit/test_pitch_layout.py tests/unit/test_pitch_card.py tests/unit/test_shot_map_grammar.py tests/unit/test_pass_map_grammar.py tests/unit/test_pass_network_grammar.py tests/unit/test_pass_heatmap_grammar.py tests/smoke/test_plot_xt_surface.py tests/smoke/test_plot_xt_bars.py tests/smoke/test_plot_action_xt_chain.py tests/smoke/test_plot_radar_player.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/viz/shot_map.py tests/unit/test_viz_imports.py
git commit -m "Remove the per-plot pitch factories now that the card owns them."
```
