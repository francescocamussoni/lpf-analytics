"""US3: missing crest is a visible hole, never another club (T029)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle

import lpf.analytics
from lpf.analytics.viz.crests import crest_path_for_slug
from lpf.analytics.viz.shot_map import ShotMap
from lpf.core.paths import crests_dir


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'sm_complete')


def _hole_rectangles(figure) -> list[Rectangle]:
    expected = to_rgba("#888888")[:3]
    holes: list[Rectangle] = []
    for axes in figure.axes:
        for patch in axes.patches:
            if not isinstance(patch, Rectangle):
                continue
            edge = patch.get_edgecolor()
            if edge is None or len(edge) < 3:
                continue
            rgb = tuple(float(channel) for channel in edge[:3])
            if all(abs(left - right) < 0.05 for left, right in zip(rgb, expected, strict=True)):
                holes.append(patch)
    return holes


def test_crest_resolver_does_not_borrow_unrelated_files(
    fixture_data_root: Path,
) -> None:
    folder = crests_dir(fixture_data_root)
    assert (folder / "sample_crest.png").is_file()
    assert crest_path_for_slug("home-fc", fixture_data_root) is None
    assert crest_path_for_slug("away-fc", fixture_data_root) is None
    assert crest_path_for_slug("sample_crest", fixture_data_root) is not None


def test_vs_rival_missing_crest_is_visible_hole_not_another_club(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    imported: list[str] = []
    original = plt.imread

    def spy_imread(fname: object, *args: object, **kwargs: object) -> object:
        imported.append(Path(str(fname)).name)
        return original(fname, *args, **kwargs)

    monkeypatch.setattr(plt, "imread", spy_imread)

    result = lpf.analytics.plot_shot_map_vs_rival(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "match-vs-rival"
        assert "sample_crest.png" not in imported
        assert _hole_rectangles(result["figure"])
        assert len(_hole_rectangles(result["figure"])) >= 2
    finally:
        plt.close(result["figure"])
