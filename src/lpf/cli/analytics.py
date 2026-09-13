"""``lpf analyze`` commands: shots, passes, network, heatmap, radar, xg-fit.

Domain imports (``lpf.analytics``) happen inside each command so that
``import lpf.cli.analytics`` does not pull pandas or matplotlib.
Selector flags are ``--torneo`` / ``--equipo`` / ``--partido`` (FR-008).

``xg-fit`` persists the trained model here (FR-011b).  ``--output`` on the
five visualizations writes the figure in this layer (principle VII).
"""

from pathlib import Path
from typing import Annotated, Any

import typer

from lpf.cli.output import build_envelope, render


def _state(ctx: typer.Context) -> dict[str, Any]:
    return ctx.ensure_object(dict)


def _json_mode(ctx: typer.Context) -> bool:
    return bool(_state(ctx).get("json"))


def _emit(ctx: typer.Context, payload: dict[str, Any]) -> None:
    render(payload, json_mode=_json_mode(ctx))


def _use_agg_backend() -> None:
    import matplotlib

    matplotlib.use("Agg")


def _close_figure(fig: Any) -> None:
    import matplotlib.pyplot as plt

    plt.close(fig)


def _result(stats: Any) -> dict[str, Any]:
    return dict(stats)


def _persist_xg_model(model: Any, path: Path) -> Path:
    """Write the fitted estimator to *path* (CLI-only; API never touches disk)."""
    import joblib

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, destination)
    return destination


def _save_figure(fig: Any, path: Path) -> Path:
    """Write a matplotlib figure to *path* (CLI-only; API never touches disk)."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, dpi=150, bbox_inches="tight")
    return destination


def _require_data_root() -> None:
    """Fail fast when the resolved data root is missing (FR-016, exit 1)."""
    from lpf.analytics.data.loader import data_root_error
    from lpf.core.config import get_data_root

    resolution = get_data_root()
    if not resolution.path.exists():
        raise data_root_error("Data root does not exist")


def register_analyze_commands(analyze_app: typer.Typer) -> None:
    """Attach visualization (and stub) commands to the ``analyze`` group."""

    @analyze_app.command("shots")
    def analyze_shots(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        incluir_rival: Annotated[bool, typer.Option("--incluir-rival")] = False,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Shot map for a team, tournament or match."""
        _require_data_root()
        from lpf.analytics import plot_shots

        _use_agg_backend()
        fig, stats = plot_shots(
            equipo,
            torneo=torneo,
            partido=partido,
            jugador=jugador,
            incluir_rival=incluir_rival,
        )
        try:
            output_path = _save_figure(fig, output) if output is not None else None
            _emit(
                ctx,
                build_envelope(
                    command="analyze shots",
                    selectors={
                        "torneo": torneo,
                        "equipo": equipo,
                        "partido": partido,
                        "jugador": jugador,
                        "incluir_rival": incluir_rival,
                    },
                    result=_result(stats),
                    output_path=output_path,
                ),
            )
        finally:
            _close_figure(fig)
        raise typer.Exit(code=0)

    @analyze_app.command("passes")
    def analyze_passes(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        partido: Annotated[str, typer.Option("--partido")],
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Pass map for a single match."""
        _require_data_root()
        from lpf.analytics import plot_passes

        _use_agg_backend()
        fig, stats = plot_passes(
            equipo,
            partido,
            torneo=torneo,
            jugador=jugador,
        )
        try:
            output_path = _save_figure(fig, output) if output is not None else None
            _emit(
                ctx,
                build_envelope(
                    command="analyze passes",
                    selectors={
                        "torneo": torneo,
                        "equipo": equipo,
                        "partido": partido,
                        "jugador": jugador,
                    },
                    result=_result(stats),
                    output_path=output_path,
                ),
            )
        finally:
            _close_figure(fig)
        raise typer.Exit(code=0)

    @analyze_app.command("network")
    def analyze_network(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        partido: Annotated[
            list[str],
            typer.Option("--partido", help="Match id (repeatable)"),
        ],
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Passing network for one or more matches."""
        _require_data_root()
        from lpf.analytics import plot_pass_network

        _use_agg_backend()
        fig, stats = plot_pass_network(equipo, partido, torneo=torneo)
        try:
            output_path = _save_figure(fig, output) if output is not None else None
            _emit(
                ctx,
                build_envelope(
                    command="analyze network",
                    selectors={
                        "torneo": torneo,
                        "equipo": equipo,
                        "partido": partido,
                    },
                    result=_result(stats),
                    output_path=output_path,
                ),
            )
        finally:
            _close_figure(fig)
        raise typer.Exit(code=0)

    @analyze_app.command("heatmap")
    def analyze_heatmap(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Pass-origin heat map."""
        _require_data_root()
        from lpf.analytics import plot_pass_heatmap

        _use_agg_backend()
        fig, stats = plot_pass_heatmap(equipo, torneo=torneo, partido=partido)
        try:
            output_path = _save_figure(fig, output) if output is not None else None
            _emit(
                ctx,
                build_envelope(
                    command="analyze heatmap",
                    selectors={
                        "torneo": torneo,
                        "equipo": equipo,
                        "partido": partido,
                    },
                    result=_result(stats),
                    output_path=output_path,
                ),
            )
        finally:
            _close_figure(fig)
        raise typer.Exit(code=0)

    @analyze_app.command("radar")
    def analyze_radar(
        ctx: typer.Context,
        torneo: Annotated[str, typer.Option("--torneo")],
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Tournament pizza/radar chart."""
        _require_data_root()
        from lpf.analytics import plot_radar

        _use_agg_backend()
        fig, stats = plot_radar(torneo, equipo=equipo)
        try:
            output_path = _save_figure(fig, output) if output is not None else None
            _emit(
                ctx,
                build_envelope(
                    command="analyze radar",
                    selectors={"torneo": torneo, "equipo": equipo},
                    result=_result(stats),
                    output_path=output_path,
                ),
            )
        finally:
            _close_figure(fig)
        raise typer.Exit(code=0)

    @analyze_app.command("xg-fit")
    def analyze_xg_fit(
        ctx: typer.Context,
        random_state: Annotated[int, typer.Option("--random-state")] = 42,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Fit the expected-goals model on the full event dataset."""
        _require_data_root()
        from lpf.analytics import fit_xg_model

        model, metrics = fit_xg_model(random_state=random_state)
        output_path = _persist_xg_model(model, output) if output is not None else None
        _emit(
            ctx,
            build_envelope(
                command="analyze xg-fit",
                selectors={"random_state": random_state},
                result=_result(metrics),
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)
