"""``lpf analyze`` commands: shots, shot-map, pass-map, pass-network, pass-heatmap,
danger-pass-heatmap, passes, network, heatmap, radar, player-radar, xg-fit,
plus-minus-fit, plus-minus-player, plus-minus-ranking.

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

    @analyze_app.command("plus-minus-fit")
    def analyze_plus_minus_fit(
        ctx: typer.Context,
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
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
    ) -> None:
        """Query one player's plus-minus rating from a JSON model artefact."""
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
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
    ) -> None:
        """List publicable plus-minus ratings for the whole fitted model."""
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

    def _load_xt_chain(path: Path) -> Any:
        from lpf.analytics import ThreatChain

        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return ThreatChain.from_dict(payload)

    def _persist_xt_chain(chain: Any, path: Path) -> Path:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(chain.to_dict()), encoding="utf-8")
        return destination

    def _save_xt_figure(figure: Any, path: Path | None) -> Path | None:
        if path is None:
            return None
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(destination)
        return destination

    @analyze_app.command("xt-fit")
    def analyze_xt_fit(
        ctx: typer.Context,
        xg_model: Annotated[Path | None, typer.Option("--xg-model")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Fit the expected-threat chain. JSON only when --output is set."""
        if any((equipo, partido, torneo, rival, fecha, jugador)):
            raise ValueError(
                "xt-fit does not accept equipo, partido, torneo, rival, fecha "
                "or jugador (scope / alcance)"
            )
        _require_data_root()
        from lpf.analytics import fit_xt_chain

        passed = None
        if xg_model is not None:
            import joblib

            passed = joblib.load(xg_model)
        chain, metrics = fit_xt_chain(xg_model=passed)
        output_path = _persist_xt_chain(chain, output) if output is not None else None
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-fit",
                selectors={"xg_model": str(xg_model) if xg_model else None},
                result=_result(metrics),
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("xt-player")
    def analyze_xt_player_cmd(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        equipo: Annotated[str, typer.Option("--equipo")],
        jugador: Annotated[str, typer.Option("--jugador")],
        partido: Annotated[str | None, typer.Option("--partido")] = None,
    ) -> None:
        """Print one player's contribution from a saved chain."""
        _require_data_root()
        from lpf.analytics import analyze_xt_player

        row = analyze_xt_player(
            _load_xt_chain(model),
            equipo,
            jugador,
            torneo=torneo,
            partido=partido,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-player",
                selectors={
                    "model": str(model),
                    "torneo": torneo,
                    "equipo": equipo,
                    "jugador": jugador,
                    "partido": partido,
                },
                result=_result(row),
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("xt-ranking")
    def analyze_xt_ranking_cmd(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        equipo: Annotated[str, typer.Option("--equipo")],
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Print the on-pitch ranking. Does not accept --jugador."""
        _require_data_root()
        from lpf.analytics import analyze_xt_ranking

        table = analyze_xt_ranking(
            _load_xt_chain(model),
            equipo,
            torneo=torneo,
            partido=partido,
            jugador=jugador,
        )
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-ranking",
                selectors={
                    "model": str(model),
                    "torneo": torneo,
                    "equipo": equipo,
                    "partido": partido,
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
        equipo: Annotated[str | None, typer.Option("--equipo")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        torneo: Annotated[str | None, typer.Option("--torneo")] = None,
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
    ) -> None:
        """Draw the zone surface. PNG only when --output is set."""
        if any((equipo, partido, torneo, rival, fecha, jugador)):
            raise ValueError(
                "xt-surface does not accept club or match selectors (scope / alcance)"
            )
        import matplotlib.pyplot as plt

        from lpf.analytics import plot_xt_surface

        result = plot_xt_surface(
            _load_xt_chain(model),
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

    @analyze_app.command("xt-actions")
    def analyze_xt_actions(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        equipo: Annotated[str, typer.Option("--equipo")],
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Draw valued actions. --rival and --fecha go together."""
        if bool(rival) ^ bool(fecha):
            raise ValueError("rival and fecha must be provided together (scope / alcance)")
        _require_data_root()
        import matplotlib.pyplot as plt

        from lpf.analytics import plot_xt_actions

        result = plot_xt_actions(
            _load_xt_chain(model),
            equipo,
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
                command="analyze xt-actions",
                selectors={
                    "model": str(model),
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                    "jugador": jugador,
                },
                result={"published": result["published"], "footer": result["footer"]},
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)

    @analyze_app.command("xt-bars")
    def analyze_xt_bars(
        ctx: typer.Context,
        model: Annotated[Path, typer.Option("--model")],
        torneo: Annotated[str, typer.Option("--torneo")],
        equipo: Annotated[str, typer.Option("--equipo")],
        rival: Annotated[str | None, typer.Option("--rival")] = None,
        fecha: Annotated[str | None, typer.Option("--fecha")] = None,
        partido: Annotated[str | None, typer.Option("--partido")] = None,
        jugador: Annotated[str | None, typer.Option("--jugador")] = None,
        output: Annotated[Path | None, typer.Option("--output")] = None,
    ) -> None:
        """Draw ranking bars. Fixture is --rival plus --fecha, not --partido."""
        _require_data_root()
        import matplotlib.pyplot as plt

        from lpf.analytics import plot_xt_ranking

        result = plot_xt_ranking(
            _load_xt_chain(model),
            equipo,
            torneo=torneo,
            rival=rival,
            fecha=fecha,
            partido=partido,
            jugador=jugador,
        )
        output_path = _save_xt_figure(result["figure"], output)
        plt.close(result["figure"])
        _emit(
            ctx,
            build_envelope(
                command="analyze xt-bars",
                selectors={
                    "model": str(model),
                    "torneo": torneo,
                    "equipo": equipo,
                    "rival": rival,
                    "fecha": fecha,
                },
                result={"labels": result["labels"]},
                output_path=output_path,
            ),
        )
        raise typer.Exit(code=0)
