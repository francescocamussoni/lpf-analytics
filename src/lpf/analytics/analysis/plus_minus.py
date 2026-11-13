"""Pantuso / Gelade adjusted plus-minus for Liga Profesional.

Adaptation Notes
----------------
Reference: Gelade, G.A. and Hvattum, L.M. (2020), *On the relationship
between +/– ratings and event-level performance statistics*, Journal of
Sports Analytics 6:85–97, using Pantuso and Hvattum (2019) arXiv:1911.04689
sections 3.2 and 4.4.

The published rating is ``f_AUX(p, T, 1)``: base coefficient plus the age
curve at the last kickoff in the fit. Competition adjustment is omitted
because a single league cancels in the goal difference. A segment already
decided by two or more goals at both ends weighs ``1/2.5`` rather than
Pantuso's ``2.5``. Enhanced PM (saves and key passes) is out of product scope.

``lambda`` is Pantuso's published value, 16. ``random_state`` is kept on the
signature and does not change it.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from lpf.analytics.analysis.base import BaseAnalyzer
from lpf.analytics.analysis.lineup import MatchSegment, player_minutes, segment_match
from lpf.analytics.analysis.plus_minus_qp import (
    LAMBDA_DOMAIN,
    PAPER_LAMBDA,
    RHO_1,
    RHO_2,
    RHO_3,
    RHO_4,
    fit_quadratic,
    segment_weight,
)
from lpf.analytics.data.loader import DataLoader, MatchMeta, data_root_error
from lpf.analytics.data.team_registry import slugify_team_name
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.plus_minus import PlusMinusModel
from lpf.analytics.types import (
    PlusMinusFitMetricsDict,
    PlusMinusPlayerDict,
    PlusMinusRankingDict,
    PlusMinusRankingRowDict,
)
from lpf.core.coverage import Coverage, CoverageSummary

PUBLICABLE_MINUTES = 540.0
_SQUAD_YEARS = (2025, 2026, 2024)

__all__ = [
    "LAMBDA_DOMAIN",
    "PAPER_LAMBDA",
    "PUBLICABLE_MINUTES",
    "RHO_1",
    "RHO_2",
    "RHO_3",
    "RHO_4",
    "PlusMinusAnalyzer",
    "segment_weight",
]


def _load_player_squads(registry: Any) -> set[int]:
    """Load Opta squad JSONP files so ranking/query can resolve display names."""
    years: set[int] = set()
    for year in _SQUAD_YEARS:
        try:
            registry.load(year)
            years.add(year)
        except (FileNotFoundError, ValueError, OSError):
            continue
    return years


def _birth_dates(player_ids: list[str]) -> dict[str, date | None]:
    from lpf.analytics.data.player_registry import PlayerRegistry

    registry = PlayerRegistry.get_instance()
    _load_player_squads(registry)
    return {player_id: registry.birth_date(player_id) for player_id in player_ids}


def _player_ids(segments: list[MatchSegment]) -> list[str]:
    ids: set[str] = set()
    for segment in segments:
        ids.update(segment.home_player_ids)
        ids.update(segment.away_player_ids)
    return sorted(ids)


def _home_away_ids(loader: DataLoader, meta: MatchMeta) -> tuple[str, str] | None:
    payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
    home_slug = slugify_team_name(str(payload.get("home_team") or ""))
    away_slug = slugify_team_name(str(payload.get("away_team") or ""))
    if not home_slug or not away_slug:
        return None
    try:
        return (
            loader.team_id_for_match(meta, home_slug),
            loader.team_id_for_match(meta, away_slug),
        )
    except ValueError:
        return None


class PlusMinusAnalyzer(BaseAnalyzer):
    """Quadratic-program plus-minus fitted with ``fit()`` (same pattern as xG)."""

    def run(self, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        """Training is exposed via ``fit()`` rather than ``run()``."""
        raise NotImplementedError("Use fit() to train the plus-minus model")

    def collect_segments(
        self,
        metas: list[MatchMeta],
    ) -> tuple[list[MatchSegment], int]:
        """Return segments from complete matches with a starting XI, plus skip count."""
        loader = DataLoader.get_instance()
        segments: list[MatchSegment] = []
        n_excluded = 0
        seen: set[str] = set()
        for meta in metas:
            if meta.match_id in seen:
                continue
            seen.add(meta.match_id)
            if meta.coverage != Coverage.complete:
                n_excluded += 1
                continue
            sides = _home_away_ids(loader, meta)
            if sides is None:
                continue
            home_id, away_id = sides
            events = loader.load_full_match_events(meta)
            match_segments = segment_match(
                events,
                match_id=meta.match_id,
                kickoff_date=meta.kickoff_date,
                home_team_id=home_id,
                away_team_id=away_id,
            )
            segments.extend(match_segments)
        return segments, n_excluded

    def fit(
        self,
        *,
        torneo: str | None = None,
        coverage: CoverageSummary,
        random_state: int = 42,
    ) -> tuple[PlusMinusModel, PlusMinusFitMetricsDict]:
        """Estimate ``f_AUX`` on the resolved scope."""
        loader = DataLoader.get_instance()
        metas = loader.find_matches()
        phase = torneo in {"apertura", "clausura"}
        if not metas and torneo and not phase:
            raise data_root_error(f"No events for torneo '{torneo}'")
        segments, n_excluded = self.collect_segments(metas)
        if not segments:
            raise RuntimeError(
                "No plus-minus segments: need complete matches with a starting XI"
            )
        player_ids = _player_ids(segments)
        if not player_ids:
            raise RuntimeError("No plus-minus segments: need complete matches with a starting XI")
        birth_dates = _birth_dates(player_ids)
        solution = fit_quadratic(
            segments, lambda_=PAPER_LAMBDA, birth_dates=birth_dates
        )
        minutes = player_minutes(segments)
        n_matches = len({segment.match_id for segment in segments})
        scope = "corpus" if not torneo or torneo in {"apertura", "clausura"} else torneo
        model = PlusMinusModel(
            scope=scope,
            lambda_=PAPER_LAMBDA,
            lambda_search="paper_default",
            lambda_domain=LAMBDA_DOMAIN,
            home_advantage=solution.home_advantage,
            ratings=solution.ratings,
            minutes=minutes,
            random_state=random_state,
            coverage=coverage,
            n_matches=n_matches,
            n_segments=len(segments),
            n_players=len(player_ids),
            betas=solution.betas,
            age_curve={str(year): value for year, value in solution.age_curve.items()},
            red_home=solution.red_home,
            red_away=solution.red_away,
            evaluated_at=solution.evaluated_at.isoformat(),
            paper_lambda_loss=None,
        )
        metrics: PlusMinusFitMetricsDict = {
            "n_matches": n_matches,
            "n_segments": len(segments),
            "n_players": len(player_ids),
            "n_excluded_incomplete": n_excluded,
            "lambda_": PAPER_LAMBDA,
            "lambda_search": "paper_default",
            "lambda_domain": LAMBDA_DOMAIN,
            "val_quadratic_loss": None,
            "paper_lambda_loss": None,
            "home_advantage": solution.home_advantage,
            "coverage": coverage,
        }
        return model, metrics

    def query_player(
        self,
        jugador: str,
        model: PlusMinusModel,
    ) -> PlusMinusPlayerDict:
        from lpf.analytics.data.player_registry import PlayerRegistry

        if not isinstance(model, PlusMinusModel):
            raise TypeError("model must be a PlusMinusModel from fit_plus_minus")
        registry = PlayerRegistry.get_instance()
        years = _load_player_squads(registry)
        scope_ids = set(model.ratings)
        dummy_events = [
            CanonicalEvent(
                event_id="pm-scope",
                seq=0,
                period=1,
                minute=0,
                second=0,
                type_name="pass",
                raw_type_id=1,
                outcome=None,
                team_id="scope",
                player_id=player_id,
                x=0.0,
                y=0.0,
                end_x=None,
                end_y=None,
                body_part=None,
                fast_break=False,
                on_target=None,
                head_pass=False,
                from_set_piece=False,
            )
            for player_id in scope_ids
        ]
        jugador_id, jugador_name = registry.resolve_jugador(
            jugador, dummy_events, years=years or None
        )
        if jugador_id not in model.ratings:
            raise ValueError(
                f"Jugador '{jugador}' is not in this plus-minus model "
                f"(scope {model.scope!r})"
            )
        minutes = float(model.minutes.get(jugador_id, 0.0))
        return {
            "jugador_id": jugador_id,
            "jugador_name": jugador_name,
            "rating": float(model.ratings[jugador_id]),
            "minutes": minutes,
            "publicable": minutes >= PUBLICABLE_MINUTES,
            "scope": model.scope,
            "lambda_": model.lambda_,
            "coverage": model.coverage,
        }

    def ranking(self, model: PlusMinusModel) -> PlusMinusRankingDict:
        if not isinstance(model, PlusMinusModel):
            raise TypeError("model must be a PlusMinusModel from fit_plus_minus")
        from lpf.analytics.data.player_registry import PlayerRegistry

        registry = PlayerRegistry.get_instance()
        _load_player_squads(registry)
        rows: list[PlusMinusRankingRowDict] = []
        for player_id, minutes in model.minutes.items():
            if minutes < PUBLICABLE_MINUTES:
                continue
            rows.append(
                {
                    "jugador_id": player_id,
                    "jugador_name": registry.get_name(player_id),
                    "rating": float(model.ratings[player_id]),
                    "minutes": float(minutes),
                }
            )
        rows.sort(key=lambda row: (-row["rating"], -row["minutes"], row["jugador_id"]))
        return {
            "scope": model.scope,
            "n_publicable": len(rows),
            "rows": rows,
            "coverage": model.coverage,
        }
