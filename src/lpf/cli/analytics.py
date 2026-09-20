"""``lpf analyze`` commands: shots, shot-map, pass-map, pass-network, pass-heatmap,
danger-pass-heatmap, passes, network, heatmap, radar, player-radar, xg-fit.

Domain imports (``lpf.analytics``) happen inside each command so that
``import lpf.cli.analytics`` does not pull pandas, sklearn or matplotlib.
Selector flags are ``--torneo`` / ``--equipo`` / ``--partido``; ``shot-map``
also uses ``--rival`` / ``--fecha`` or ``--jugador``. ``pass-map`` requires
``--rival`` / ``--fecha`` / ``--jugador`` (no ``--partido``).
``pass-network`` requires ``--rival`` / ``--fecha`` and optional ``--umbral``
(no ``--partido`` / ``--jugador``).
``pass-heatmap`` and ``danger-pass-heatmap`` take ``--torneo --equipo`` and
optional ``--rival`` / ``--fecha`` together (or neither), plus optional bins
(no ``--partido`` / ``--jugador``).

``xg-fit --output`` persists the trained model; ``shot-map`` / ``pass-map`` /
``pass-network`` / ``pass-heatmap`` / ``danger-pass-heatmap --output`` write a PNG.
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


def _result(stats: Any) -> dict[str, Any]:
    return dict(stats)


def _persist_xg_model(model: Any, path: Path) -> Path:
    """Write the fitted estimator to *path* (CLI-only; API never touches disk)."""
    import joblib

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, destination)
    return destination


def _require_data_root() -> None:
    """Fail fast when the resolved data root is missing (FR-016, exit 1)."""
    from lpf.analytics.data.loader import data_root_error
    from lpf.core.config import get_data_root

    resolution = get_data_root()
    if not resolution.path.exists():
        raise data_root_error("Data root does not exist")


def register_analyze_commands(analyze_app: typer.Typer) -> None:
    """Attach analysis commands to the ``analyze`` group."""

    @analyze_app.command("shots")
    def analyze_shots(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Shot statistics for a team, tournament or match."""
        _require_data_root()
        from lpf.analytics import analyze_shots as shots_stats

        stats = shots_stats(
            equipo,
            torneo=torneo,
            partido=partido,
            jugador=jugador,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze shots",
                selectors={
                    "torneo": torneo,
                    "equipo": equipo,
                    "partido": partido,
                    "jugador": jugador,
                },
                result=_result(stats),
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("passes")
    def analyze_passes(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        partido: Annotated[str, typer.Option("--partido")],
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Pass statistics for a single match."""
        _require_data_root()
        from lpf.analytics import analyze_passes as pass_stats

        stats = pass_stats(
            equipo,
            partido,
            torneo=torneo,
            jugador=jugador,
        )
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
            ),
        )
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
    ) -> None:
        """Passing-network statistics for one or more matches."""
        _require_data_root()
        from lpf.analytics import analyze_pass_network

        stats = analyze_pass_network(equipo, partido, torneo=torneo)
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
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("heatmap")
    def analyze_heatmap(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
    ) -> None:
        """Pass-origin heat-map statistics."""
        _require_data_root()
        from lpf.analytics import analyze_pass_heatmap

        stats = analyze_pass_heatmap(equipo, torneo=torneo, partido=partido)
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
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("radar")
    def analyze_radar(
        ctx: typer.Context,
        torneo: Annotated[str, typer.Option("--torneo")],
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
    ) -> None:
        """Tournament per-90 team metrics."""
        _require_data_root()
        from lpf.analytics import analyze_radar as radar_stats

        stats = radar_stats(torneo, equipo=equipo)
        _emit(
            ctx,
            build_envelope(
                command="analyze radar",
                selectors={"torneo": torneo, "equipo": equipo},
                result=_result(stats),
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("player-radar")
    def analyze_player_radar(
        ctx: typer.Context,
        torneo: Annotated[str, typer.Option("--torneo")],
        equipo: Annotated[str, typer.Option("--equipo")],
        jugador: Annotated[str, typer.Option("--jugador")],
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Player radar for one club in one tournament (stats + figure)."""
        _require_data_root()
        if rival or fecha or partido:
            raise ValueError(
                "invalid combination: player-radar does not accept "
                "--rival, --fecha or --partido"
            )
        from lpf.analytics import plot_radar_player

        result = plot_radar_player(equipo, torneo=torneo, jugador=jugador)
        output_path = None
        if output is not None:
            destination = Path(output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            output_path = destination
        payload = dict(result)
        payload.pop("figure", None)
        payload["figure_built"] = True
        _emit(
            ctx,
            build_envelope(
                command="analyze player-radar",
                selectors={"torneo": torneo, "equipo": equipo, "jugador": jugador},
                result=payload,
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("shot-map")
    def analyze_shot_map(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str, typer.Option("--torneo")],
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Shot map for a match (vs rival) or a player in a tournament."""
        _require_data_root()
        if jugador and (rival or fecha):
            raise ValueError(
                "invalid combination: --jugador is not valid with --rival/--fecha "
                "(alcance vs-rival)"
            )
        if rival and not fecha:
            raise ValueError("fecha is required with --rival (vs-rival scope)")
        if fecha and not rival:
            raise ValueError("rival is required with --fecha (vs-rival scope)")
        if not jugador and (not rival or not fecha):
            raise ValueError(
                "invalid combination: vs-rival requires --rival and --fecha, "
                "or player scope requires --jugador"
            )

        if jugador:
            from lpf.analytics import plot_shot_map_player

            result = plot_shot_map_player(
                equipo,
                torneo=torneo,
                jugador=jugador,
            )
        else:
            from lpf.analytics import plot_shot_map_vs_rival

            result = plot_shot_map_vs_rival(
                equipo,
                torneo=torneo,
                rival=rival,
                fecha=fecha,
            )
        output_path = None
        if output is not None:
            destination = Path(output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            output_path = destination

        payload = dict(result)
        payload.pop("figure", None)
        payload["figure_built"] = True
        _emit(
            ctx,
            build_envelope(
                command="analyze shot-map",
                selectors={
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "jugador": jugador,
                },
                result=payload,
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("pass-map")
    def analyze_pass_map(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str, typer.Option("--torneo")],
        rival: Annotated[str, typer.Option("--rival")],
        fecha: Annotated[str, typer.Option("--fecha")],
        jugador: Annotated[str, typer.Option("--jugador")],
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Pass map for one player in one match (open play only)."""
        _require_data_root()
        from lpf.analytics import plot_pass_map_player

        result = plot_pass_map_player(
            equipo,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            jugador=jugador,
        )
        output_path = None
        if output is not None:
            destination = Path(output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            output_path = destination

        payload = dict(result)
        payload.pop("figure", None)
        payload["figure_built"] = True
        _emit(
            ctx,
            build_envelope(
                command="analyze pass-map",
                selectors={
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "jugador": jugador,
                },
                result=payload,
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("pass-network")
    def analyze_pass_network_viz(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str, typer.Option("--torneo")],
        rival: Annotated[str, typer.Option("--rival")],
        fecha: Annotated[str, typer.Option("--fecha")],
        umbral: Annotated[int, typer.Option("--umbral")] = 1,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Passing network for one club in one match (starting XI, open play)."""
        _require_data_root()
        from lpf.analytics import plot_pass_network

        result = plot_pass_network(
            equipo,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            umbral=umbral,
        )
        output_path = None
        if output is not None:
            destination = Path(output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            output_path = destination

        payload = dict(result)
        payload.pop("figure", None)
        payload["figure_built"] = True
        _emit(
            ctx,
            build_envelope(
                command="analyze pass-network",
                selectors={
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                },
                result=payload,
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("pass-heatmap")
    def analyze_pass_heatmap_viz(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str, typer.Option("--torneo")],
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        bins_x: Annotated[int, typer.Option("--bins-x")] = 6,
        bins_y: Annotated[int, typer.Option("--bins-y")] = 5,
        jugadores: Annotated[bool, typer.Option("--jugadores/--sin-jugadores")] = False,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Pass-origin heatmap for one club (one fixture or a tournament)."""
        _require_data_root()
        from lpf.analytics import plot_pass_heatmap

        result = plot_pass_heatmap(
            equipo,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            bins_x=bins_x,
            bins_y=bins_y,
            jugadores=jugadores,
        )
        output_path = None
        if output is not None:
            destination = Path(output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            output_path = destination

        payload = dict(result)
        payload.pop("figure", None)
        payload["figure_built"] = True
        _emit(
            ctx,
            build_envelope(
                command="analyze pass-heatmap",
                selectors={
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                },
                result=payload,
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("danger-pass-heatmap")
    def analyze_danger_pass_heatmap_viz(
        ctx: typer.Context,
        equipo: Annotated[str, typer.Option("--equipo")],
        torneo: Annotated[str, typer.Option("--torneo")],
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        bins_x: Annotated[int, typer.Option("--bins-x")] = 6,
        bins_y: Annotated[int, typer.Option("--bins-y")] = 5,
        jugadores: Annotated[bool, typer.Option("--jugadores/--sin-jugadores")] = False,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Danger-pass origin heatmap for one club (fixture or tournament)."""
        _require_data_root()
        from lpf.analytics import plot_danger_pass_heatmap

        result = plot_danger_pass_heatmap(
            equipo,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            bins_x=bins_x,
            bins_y=bins_y,
            jugadores=jugadores,
        )
        output_path = None
        if output is not None:
            destination = Path(output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            result["figure"].savefig(destination, dpi=150, bbox_inches="tight")
            output_path = destination

        payload = dict(result)
        payload.pop("figure", None)
        payload["figure_built"] = True
        _emit(
            ctx,
            build_envelope(
                command="analyze danger-pass-heatmap",
                selectors={
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                },
                result=payload,
                output_path=output_path,
            ),
        )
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
