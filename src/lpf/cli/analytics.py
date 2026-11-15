"""``lpf analyze`` commands: shots, shot-map, pass-map, pass-network, pass-heatmap,
danger-pass-heatmap, passes, network, heatmap, radar, player-radar, xg-fit,
plus-minus-fit, plus-minus-player, plus-minus-ranking.

Domain imports (``lpf.analytics``) happen inside each command so that
``import lpf.cli.analytics`` does not pull pandas, sklearn or matplotlib.
Selector flags are ``--anio`` / ``--torneo`` / ``--equipo`` / ``--partido``.
``--torneo`` without ``--anio`` is an error. ``shot-map`` also uses
``--rival`` / ``--fecha`` or ``--jugador``. ``pass-map`` requires ``--rival``
/ ``--jugador`` and optional ``--fecha`` (no ``--partido``). ``pass-network``
requires ``--rival`` and optional ``--fecha`` / ``--umbral`` (no ``--partido``
/ ``--jugador``). ``pass-heatmap`` and ``danger-pass-heatmap`` take
``--anio --torneo --equipo`` and optional ``--rival`` / ``--fecha``, plus
optional bins (no ``--partido`` / ``--jugador``). ``--fecha`` is passed
through; fixture resolution normalizes a bare matchday number.

``xg-fit --output`` persists the trained pipeline; ``plus-minus-fit --output``
writes JSON coefficients; ``plus-minus-ranking --output`` writes a CSV of
publicable players. ``shot-map`` / ``pass-map`` / ``pass-network`` /
``pass-heatmap`` / ``danger-pass-heatmap --output`` write a PNG.
"""

import csv
import json
from collections.abc import Mapping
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


def _persist_plus_minus_model(model: Any, path: Path) -> Path:
    """Write plus-minus coefficients as JSON (CLI-only; never pickle sklearn)."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(model.to_dict(), indent=2), encoding="utf-8")
    return destination


def _persist_plus_minus_ranking_csv(table: Mapping[str, Any], path: Path) -> Path:
    """Write publicable ranking rows as CSV (CLI-only)."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["rank", "jugador_id", "jugador", "rating", "minutes"])
        for rank, row in enumerate(table.get("rows") or [], start=1):
            writer.writerow(
                [
                    rank,
                    row["jugador_id"],
                    row["jugador_name"],
                    f"{float(row['rating']):.6f}",
                    f"{float(row['minutes']):.1f}",
                ]
            )
    return destination


def _reject_plus_minus_match_filters(
    *,
    equipo: str | None = None,
    partido: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> None:
    if equipo or partido or rival or fecha:
        raise ValueError(
            "plus-minus does not support equipo/partido/rival/fecha as a "
            "match filter (alcance)"
        )


def _guard_analyze_selectors(
    *,
    anio: int | None = None,
    torneo: str | None = None,
    partido: str | list[str] | None = None,
    rival: str | None = None,
    fecha: str | None = None,
) -> None:
    """Reject ``--torneo`` without ``--anio``, and ``--partido`` with a cruce."""
    try:
        if torneo is not None and anio is None:
            raise ValueError("torneo requiere anio")
        if partido and (rival or fecha):
            raise ValueError("partido no se combina con rival ni fecha")
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc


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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Shot statistics for a team, tournament or match."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, partido=partido)
        _require_data_root()
        from lpf.analytics import analyze_shots as shots_stats

        stats = shots_stats(
            equipo,
            anio=anio,
            torneo=torneo,
            partido=partido,
            jugador=jugador,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze shots",
                selectors={
                    "anio": anio,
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Pass statistics for a single match."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, partido=partido)
        _require_data_root()
        from lpf.analytics import analyze_passes as pass_stats

        stats = pass_stats(
            equipo,
            partido,
            anio=anio,
            torneo=torneo,
            jugador=jugador,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze passes",
                selectors={
                    "anio": anio,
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
    ) -> None:
        """Passing-network statistics for one or more matches."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, partido=partido)
        _require_data_root()
        from lpf.analytics import analyze_pass_network

        stats = analyze_pass_network(equipo, partido, anio=anio, torneo=torneo)
        _emit(
            ctx,
            build_envelope(
                command="analyze network",
                selectors={
                    "anio": anio,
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
    ) -> None:
        """Pass-origin heat-map statistics."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, partido=partido)
        _require_data_root()
        from lpf.analytics import analyze_pass_heatmap

        stats = analyze_pass_heatmap(equipo, anio=anio, torneo=torneo, partido=partido)
        _emit(
            ctx,
            build_envelope(
                command="analyze heatmap",
                selectors={
                    "anio": anio,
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
    ) -> None:
        """Tournament per-90 team metrics."""
        _guard_analyze_selectors(anio=anio, torneo=torneo)
        _require_data_root()
        from lpf.analytics import analyze_radar as radar_stats

        assert anio is not None
        stats = radar_stats(torneo, anio=anio, equipo=equipo)
        _emit(
            ctx,
            build_envelope(
                command="analyze radar",
                selectors={"anio": anio, "torneo": torneo, "equipo": equipo},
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Player radar for one club in one tournament (stats + figure)."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        _require_data_root()
        if rival or fecha or partido:
            raise ValueError(
                "invalid combination: player-radar does not accept "
                "--rival, --fecha or --partido"
            )
        from lpf.analytics import plot_radar_player

        assert anio is not None
        result = plot_radar_player(equipo, anio=anio, torneo=torneo, jugador=jugador)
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
                selectors={
                    "anio": anio,
                    "torneo": torneo,
                    "equipo": equipo,
                    "jugador": jugador,
                },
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Shot map for a match (vs rival) or a player in a tournament."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        if jugador and (rival or fecha):
            raise ValueError(
                "invalid combination: --jugador is not valid with --rival/--fecha "
                "(alcance vs-rival)"
            )
        if fecha and not rival:
            raise ValueError("rival is required with --fecha (vs-rival scope)")
        if not jugador and not rival:
            raise ValueError(
                "invalid combination: vs-rival requires --rival, "
                "or player scope requires --jugador"
            )

        assert anio is not None
        if jugador:
            from lpf.analytics import plot_shot_map_player

            result = plot_shot_map_player(
                equipo,
                anio=anio,
                torneo=torneo,
                jugador=jugador,
            )
        else:
            from lpf.analytics import plot_shot_map_vs_rival

            result = plot_shot_map_vs_rival(
                equipo,
                anio=anio,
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
                    "anio": anio,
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
        jugador: Annotated[str, typer.Option("--jugador")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Pass map for one player in one match (open play only)."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        from lpf.analytics import plot_pass_map_player

        assert anio is not None
        result = plot_pass_map_player(
            equipo,
            anio=anio,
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
                    "anio": anio,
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        umbral: Annotated[int, typer.Option("--umbral")] = 1,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Passing network for one club in one match (starting XI, open play)."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        from lpf.analytics import plot_pass_network

        assert anio is not None
        result = plot_pass_network(
            equipo,
            anio=anio,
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
                    "anio": anio,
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        bins_x: Annotated[int, typer.Option("--bins-x")] = 6,
        bins_y: Annotated[int, typer.Option("--bins-y")] = 5,
        jugadores: Annotated[bool, typer.Option("--jugadores/--sin-jugadores")] = False,
        punto: Annotated[str, typer.Option("--punto")] = "salida",
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Pass heatmap for one club (one fixture or a tournament)."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        from lpf.analytics import plot_pass_heatmap

        assert anio is not None
        result = plot_pass_heatmap(
            equipo,
            anio=anio,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            bins_x=bins_x,
            bins_y=bins_y,
            jugadores=jugadores,
            punto=punto,  # type: ignore[arg-type]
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
                    "anio": anio,
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "punto": punto,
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
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        bins_x: Annotated[int, typer.Option("--bins-x")] = 6,
        bins_y: Annotated[int, typer.Option("--bins-y")] = 5,
        jugadores: Annotated[bool, typer.Option("--jugadores/--sin-jugadores")] = False,
        punto: Annotated[str, typer.Option("--punto")] = "salida",
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Danger-pass heatmap for one club (fixture or tournament)."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        from lpf.analytics import plot_danger_pass_heatmap

        assert anio is not None
        result = plot_danger_pass_heatmap(
            equipo,
            anio=anio,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            bins_x=bins_x,
            bins_y=bins_y,
            jugadores=jugadores,
            punto=punto,  # type: ignore[arg-type]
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
                    "anio": anio,
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "punto": punto,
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

    @analyze_app.command("plus-minus-fit")
    def analyze_plus_minus_fit(
        ctx: typer.Context,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        random_state: Annotated[int, typer.Option("--random-state")] = 42,
        output: Annotated[Path | None, typer.Option("--output")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Fit the regularized plus-minus model (JSON artefact, not pickle)."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        _reject_plus_minus_match_filters(
            equipo=equipo, partido=partido, rival=rival, fecha=fecha
        )
        if jugador:
            raise ValueError(
                "plus-minus-fit does not accept --jugador (alcance); "
                "use plus-minus-player after fitting"
            )
        _require_data_root()
        from lpf.analytics import fit_plus_minus

        model, metrics = fit_plus_minus(torneo=torneo, random_state=random_state)
        output_path = (
            _persist_plus_minus_model(model, output) if output is not None else None
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze plus-minus-fit",
                selectors={"torneo": torneo, "random_state": random_state},
                result=_result(metrics),
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("plus-minus-player")
    def analyze_plus_minus_player_cmd(
        ctx: typer.Context,
        jugador: Annotated[str, typer.Option("--jugador")],
        model: Annotated[Path, typer.Option("--model")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
    ) -> None:
        """Query one player's plus-minus rating from a JSON model artefact."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        _reject_plus_minus_match_filters(
            equipo=equipo, partido=partido, rival=rival, fecha=fecha
        )
        if torneo:
            raise ValueError(
                "plus-minus-player does not recut by --torneo (alcance); "
                "the fitted model already has a scope"
            )
        from lpf.analytics import PlusMinusModel, analyze_plus_minus_player

        payload = json.loads(Path(model).read_text(encoding="utf-8"))
        fitted = PlusMinusModel.from_dict(payload)
        row = analyze_plus_minus_player(jugador, model=fitted)
        _emit(
            ctx,
            build_envelope(
                command="analyze plus-minus-player",
                selectors={"jugador": jugador, "model": str(model)},
                result=_result(row),
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("plus-minus-ranking")
    def analyze_plus_minus_ranking_cmd(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        output: Annotated[Path | None, typer.Option("--output")] = None,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
    ) -> None:
        """List publicable plus-minus ratings for the whole fitted model."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        _reject_plus_minus_match_filters(
            equipo=equipo, partido=partido, rival=rival, fecha=fecha
        )
        if torneo:
            raise ValueError(
                "plus-minus-ranking does not recut by --torneo (alcance); "
                "the fitted model already has a scope"
            )
        from lpf.analytics import PlusMinusModel, analyze_plus_minus_ranking

        payload = json.loads(Path(model).read_text(encoding="utf-8"))
        fitted = PlusMinusModel.from_dict(payload)
        table = analyze_plus_minus_ranking(model=fitted)
        output_path = (
            _persist_plus_minus_ranking_csv(table, output) if output is not None else None
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze plus-minus-ranking",
                selectors={"model": str(model)},
                result=_result(table),
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    def _load_xt_surface(path: Path) -> Any:
        from lpf.analytics import ThreatSurface

        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return ThreatSurface.from_dict(payload)

    def _persist_xt_surface(surface: Any, path: Path) -> Path:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(surface.to_dict()), encoding="utf-8")
        return destination

    def _save_xt_figure(figure: Any, path: Path | None) -> Path | None:
        if path is None:
            return None
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(destination)
        return destination

    def _save_action_xt_chain_plots(
        plots: list[dict[str, Any]],
        path: Path | None,
    ) -> Path | list[Path] | None:
        """Save one PNG, or many as ``stem_rankNN.png`` / ``dir/rankNN_….png``."""
        if path is None or not plots:
            return None
        if len(plots) == 1:
            return _save_xt_figure(plots[0]["figure"], path)

        destination = Path(path)
        saved: list[Path] = []
        if destination.suffix.lower() == ".png":
            stem = destination.with_suffix("")
            destination.parent.mkdir(parents=True, exist_ok=True)
            for index, plot in enumerate(plots, start=1):
                out = Path(f"{stem}_rank{index:02d}.png")
                plot["figure"].savefig(out)
                saved.append(out)
            return saved

        destination.mkdir(parents=True, exist_ok=True)
        for index, plot in enumerate(plots, start=1):
            safe = str(plot["chain_id"]).replace(":", "-").replace("/", "-")
            out = destination / f"rank{index:02d}_{safe}.png"
            plot["figure"].savefig(out)
            saved.append(out)
        return saved

    @analyze_app.command("xt-fit")
    def analyze_xt_fit(
        ctx: typer.Context,
        xg_model: Annotated[Path | None, typer.Option("--xg-model")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Fit the position surface. JSON only when --output is set."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        if xg_model is not None:
            raise ValueError("xt-fit does not accept --xg-model (scope / alcance)")
        if any((equipo, partido, torneo, rival, fecha, jugador)):
            raise ValueError(
                "xt-fit does not accept equipo, partido, torneo, rival, fecha "
                "or jugador (scope / alcance)"
            )
        _require_data_root()
        from lpf.analytics import fit_xt_surface

        surface, metrics = fit_xt_surface()
        output_path = _persist_xt_surface(surface, output) if output is not None else None
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-fit",
                selectors={},
                result=_result(metrics),
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("xt-rating")
    def analyze_xt_rating_cmd(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        credit: Annotated[str, typer.Option("--credit")] = "added",
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
    ) -> None:
        """Print the tournament rating. A club limits the matches; a match does not."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        if credit not in {"added", "net"}:
            raise ValueError("credit must be 'added' or 'net'")
        if any((partido, rival, fecha)):
            raise ValueError(
                "xt-rating does not accept partido, rival or fecha (scope / alcance)"
            )
        _require_data_root()
        from lpf.analytics import analyze_xt_rating

        assert anio is not None
        table = analyze_xt_rating(
            _load_xt_surface(model),
            anio=anio,
            torneo=torneo,
            jugador=jugador,
            credit=credit,
            equipo=equipo,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-rating",
                selectors={
                    "anio": anio,
                    "model": str(model),
                    "torneo": torneo,
                    "jugador": jugador,
                    "credit": credit,
                    "equipo": equipo,
                },
                result=_result(table),
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("xt-surface")
    def analyze_xt_surface(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        output: Annotated[Path | None, typer.Option("--output")] = None,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Draw the zone surface. PNG only when --output is set."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        if any((equipo, partido, torneo, rival, fecha, jugador)):
            raise ValueError(
                "xt-surface does not accept club or match selectors (scope / alcance)"
            )
        import matplotlib.pyplot as plt

        from lpf.analytics import plot_xt_surface

        result = plot_xt_surface(
            _load_xt_surface(model),
            anio=anio,
            equipo=equipo,
            partido=partido,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            jugador=jugador,
        )
        output_path = _save_xt_figure(result["figure"], output)
        plt.close(result["figure"])
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-surface",
                selectors={"model": str(model)},
                result={"n_labels": result["n_labels"], "n_matches": result["n_matches"]},
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("xt-bars")
    def analyze_xt_bars(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        credit: Annotated[str, typer.Option("--credit")] = "added",
        output: Annotated[Path | None, typer.Option("--output")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
    ) -> None:
        """Draw the tournament rating. PNG only when --output is set."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        if credit not in {"added", "net"}:
            raise ValueError("credit must be 'added' or 'net'")
        if any((partido, rival, fecha)):
            raise ValueError(
                "xt-bars does not accept partido, rival or fecha (scope / alcance)"
            )
        _require_data_root()
        import matplotlib.pyplot as plt

        from lpf.analytics import plot_xt_bars

        assert anio is not None
        result = plot_xt_bars(
            _load_xt_surface(model),
            anio=anio,
            torneo=torneo,
            jugador=jugador,
            credit=credit,
            equipo=equipo,
        )
        output_path = _save_xt_figure(result["figure"], output)
        plt.close(result["figure"])
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-bars",
                selectors={
                    "anio": anio,
                    "model": str(model),
                    "torneo": torneo,
                    "jugador": jugador,
                    "credit": credit,
                    "equipo": equipo,
                },
                result={"labels": result["labels"], "footer": result["footer"]},
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    def _load_action_xt_model(path: Path):
        from lpf.analytics.models.action_xt import ActionThreatModel

        return ActionThreatModel.from_bundle(path)

    @analyze_app.command("action-xt-fit")
    def analyze_action_xt_fit(
        ctx: typer.Context,
        output: Annotated[Path | None, typer.Option("--output")] = None,
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Fit action-based expected threat. Persist only with --output."""
        _guard_analyze_selectors(
            anio=anio, torneo=torneo, partido=partido, rival=rival, fecha=fecha
        )
        if any((equipo, partido, torneo, rival, fecha, jugador)):
            raise ValueError(
                "action-xt-fit does not accept equipo, partido, torneo, rival, "
                "fecha or jugador (scope / alcance)"
            )
        _require_data_root()
        from lpf.analytics import fit_action_xt

        model, metrics = fit_action_xt()
        output_path = None
        if output is not None:
            output_path = model.to_bundle(output)
        _emit(
            ctx,
            build_envelope(
                command="analyze action-xt-fit",
                selectors={},
                result=_result(metrics),
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("action-xt-chains")
    def analyze_action_xt_chains_cmd(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        n: Annotated[int, typer.Option("--n")] = 10,
        goal_end: Annotated[bool, typer.Option("--goal-end")] = False,
    ) -> None:
        """Print the most dangerous action chains."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        from lpf.analytics import analyze_action_xt_chains

        table = analyze_action_xt_chains(
            _load_action_xt_model(model),
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            n=n,
            goal_end=True if goal_end else None,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze action-xt-chains",
                selectors={
                    "anio": anio,
                    "model": str(model),
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "n": n,
                    "goal_end": goal_end or None,
                },
                result=_result(table),
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("action-xt-chain-plot")
    def analyze_action_xt_chain_plot(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        rank: Annotated[int | None, typer.Option("--rank")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        n: Annotated[int, typer.Option("--n")] = 10,
        goal_end: Annotated[bool, typer.Option("--goal-end")] = False,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Draw ranked chain(s). With --goal-end and no --rank, plots all goals."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        import matplotlib.pyplot as plt

        from lpf.analytics.viz.action_xt import plot_action_xt_chain_ranks

        goal_filter = True if goal_end else None
        plot_rank = rank
        if plot_rank is None and not goal_end:
            plot_rank = 1

        bundle = plot_action_xt_chain_ranks(
            _load_action_xt_model(model),
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            n=n,
            rank=plot_rank,
            goal_end=goal_filter,
        )
        saved = _save_action_xt_chain_plots(bundle["plots"], output)
        for plot in bundle["plots"]:
            plt.close(plot["figure"])
        if isinstance(saved, list):
            output_paths = [str(path) for path in saved]
            envelope_output: Path | None = saved[0].parent if saved else None
        elif saved is not None:
            output_paths = [str(saved)]
            envelope_output = saved
        else:
            output_paths = []
            envelope_output = None
        _emit(
            ctx,
            build_envelope(
                command="analyze action-xt-chain-plot",
                selectors={
                    "anio": anio,
                    "model": str(model),
                    "torneo": torneo,
                    "rank": plot_rank,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "n": n,
                    "goal_end": goal_filter,
                },
                result={
                    "n_returned": bundle["n_returned"],
                    "plots": [
                        {
                            "chain_id": plot["chain_id"],
                            "danger_published": plot["danger_published"],
                        }
                        for plot in bundle["plots"]
                    ],
                    "output_paths": output_paths,
                },
                output_path=envelope_output,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("action-xt-rating")
    def analyze_action_xt_rating_cmd(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Print action-threat player rating."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        from lpf.analytics import analyze_action_xt_rating

        table = analyze_action_xt_rating(
            _load_action_xt_model(model),
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            jugador=jugador,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze action-xt-rating",
                selectors={
                    "anio": anio,
                    "model": str(model),
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "jugador": jugador,
                },
                result=_result(table),
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("action-xt-bars")
    def analyze_action_xt_bars(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        anio: Annotated[int | None, typer.Option("--anio")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Draw action-threat player bars. PNG only when --output is set."""
        _guard_analyze_selectors(anio=anio, torneo=torneo, rival=rival, fecha=fecha)
        _require_data_root()
        import matplotlib.pyplot as plt

        from lpf.analytics import plot_action_xt_bars

        result = plot_action_xt_bars(
            _load_action_xt_model(model),
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            jugador=jugador,
        )
        output_path = _save_xt_figure(result["figure"], output)
        plt.close(result["figure"])
        _emit(
            ctx,
            build_envelope(
                command="analyze action-xt-bars",
                selectors={
                    "anio": anio,
                    "model": str(model),
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "jugador": jugador,
                },
                result={"labels": result["labels"], "footer": result["footer"]},
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)
