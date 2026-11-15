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
