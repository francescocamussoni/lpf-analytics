"""Unconstrained quadratic program for the Pantuso / Gelade plus-minus.

Adaptation Notes
----------------
Pantuso and Hvattum (2019), arXiv:1911.04689, section 3.2 and section 4.4,
as used by Gelade and Hvattum (2020). ``f_LHS`` is scaled by ``d/90``.
Duration weight is the preprint's quotient ``(d + 300) / 300`` (Gelade prints
a power that cannot take ``rho3 = 300``). A segment already decided by two
or more goals at both ends weighs ``1 / 2.5`` (Pantuso's ``rho4`` upweights
those segments; this product downweights them).
Time weight follows the prose (older matches weigh less),
``exp(-0.1 * years)``, not the printed exponent. Competition adjustment is
omitted: with one league it cancels in the goal difference.
``lambda`` is Pantuso's published value, 16.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import lsqr

from lpf.analytics.analysis.lineup import MatchSegment

RHO_1 = 0.1
RHO_2 = 300.0
RHO_3 = 300.0
RHO_4 = 2.5
PAPER_LAMBDA = 16.0
# Stored on the fitted artefact. The fit does not search this interval.
LAMBDA_DOMAIN = (1e-2, 1e4)
W_SIMILAR = 0.85
W_AGE = 0.35
MAX_SIMILAR = 35
AGE_MIN = 16
AGE_MAX = 42
_YEAR_DAYS = 365.2425


def segment_weight(duration_min: float, g0: int, g1: int) -> float:
    """Duration and scoreline weights. Time decay is applied at fit time."""
    return float(duration_weight(duration_min) * goals_weight(g0, g1))


def duration_weight(duration_min: float) -> float:
    """Pantuso quotient. ``d`` is in minutes."""
    return (float(duration_min) + RHO_2) / RHO_3


def goals_weight(g0: int, g1: int) -> float:
    """Downweight a segment already decided at both ends (``1 / rho4``)."""
    if abs(g0) >= 2 and abs(g1) >= 2:
        return 1.0 / RHO_4
    return 1.0


def time_weight(kickoff: date, evaluated_at: date) -> float:
    """Discount older matches. Prose sign, ``rho1 = 0.1`` per year."""
    years = (evaluated_at - kickoff).days / _YEAR_DAYS
    return float(math.exp(-RHO_1 * years))


def parse_kickoff(value: str) -> date:
    """Parse a segment kickoff (ISO date prefix)."""
    return date.fromisoformat(str(value)[:10])


def player_age_years(dob: date | None, on: date) -> float | None:
    """Fractional age in years. ``None`` when the birth date is missing."""
    if dob is None:
        return None
    return (on - dob).days / _YEAR_DAYS


def age_basis(age: float | None) -> dict[int, float]:
    """Linear interpolation onto integer knots in ``[16, 42]``, clamped."""
    if age is None:
        return {}
    clamped = min(float(AGE_MAX), max(float(AGE_MIN), float(age)))
    if clamped >= AGE_MAX - 1e-9:
        return {AGE_MAX: 1.0}
    y0 = math.floor(clamped + 1e-12)
    frac = clamped - y0
    if frac <= 1e-12:
        return {y0: 1.0}
    return {y0: 1.0 - frac, y0 + 1: frac}


def dismissal_terms(home_n: int, away_n: int) -> dict[str, float]:
    """Red-card dummies. Both sides dismissed -> no dummy (only ``11/|P|``)."""
    if 1 <= home_n <= 4 and away_n == 0:
        return {f"red_home:{home_n}": 1.0}
    if 1 <= away_n <= 4 and home_n == 0:
        return {f"red_away:{away_n}": -1.0}
    return {}


def segment_lhs_terms(
    segment: MatchSegment,
    birth_dates: Mapping[str, date | None],
) -> dict[str, float]:
    """Coefficients of ``f_LHS``, already multiplied by ``d/90``."""
    scale = float(segment.duration_min) / 90.0
    terms: dict[str, float] = {"home": scale}
    kickoff = parse_kickoff(segment.kickoff_date)
    _add_side(
        terms,
        segment.home_player_ids,
        scale * _squad_scale(len(segment.home_player_ids)),
        birth_dates,
        kickoff,
    )
    _add_side(
        terms,
        segment.away_player_ids,
        -scale * _squad_scale(len(segment.away_player_ids)),
        birth_dates,
        kickoff,
    )
    for key, value in dismissal_terms(segment.home_dismissals, segment.away_dismissals).items():
        terms[key] = terms.get(key, 0.0) + scale * value
    return terms


def observation_weight(segment: MatchSegment, evaluated_at: date) -> float:
    """Full segment weight, including the time discount up to ``evaluated_at``."""
    kickoff = parse_kickoff(segment.kickoff_date)
    return time_weight(kickoff, evaluated_at) * segment_weight(
        segment.duration_min, segment.g0, segment.g1
    )


def similar_players(
    segments: list[MatchSegment],
    *,
    max_n: int = MAX_SIMILAR,
) -> dict[str, list[tuple[str, date]]]:
    """Up to ``max_n`` teammates per player, by shared minutes, with last date."""
    shared: dict[tuple[str, str], float] = {}
    last: dict[tuple[str, str], date] = {}
    for segment in segments:
        kickoff = parse_kickoff(segment.kickoff_date)
        for side in (segment.home_player_ids, segment.away_player_ids):
            ids = list(side)
            for i, left in enumerate(ids):
                for right in ids[i + 1 :]:
                    key = (left, right) if left < right else (right, left)
                    shared[key] = shared.get(key, 0.0) + segment.duration_min
                    previous = last.get(key)
                    if previous is None or kickoff >= previous:
                        last[key] = kickoff
    grouped: dict[str, list[tuple[float, str, date]]] = {}
    for (left, right), minutes in shared.items():
        when = last[(left, right)]
        grouped.setdefault(left, []).append((minutes, right, when))
        grouped.setdefault(right, []).append((minutes, left, when))
    result: dict[str, list[tuple[str, date]]] = {}
    for player_id, rows in grouped.items():
        rows.sort(key=lambda item: (-item[0], item[1]))
        result[player_id] = [(other, when) for _, other, when in rows[:max_n]]
    return result


@dataclass(frozen=True)
class PlusMinusSolution:
    """Point estimate of the quadratic program."""

    player_ids: list[str]
    betas: dict[str, float]
    age_curve: dict[int, float]
    home_advantage: float
    red_home: tuple[float, float, float, float]
    red_away: tuple[float, float, float, float]
    ratings: dict[str, float]
    evaluated_at: date


def fit_quadratic(
    segments: list[MatchSegment],
    *,
    lambda_: float,
    birth_dates: Mapping[str, date | None],
    evaluated_at: date | None = None,
) -> PlusMinusSolution:
    """Solve the paper's unconstrained quadratic program at a fixed ``lambda``."""
    if not segments:
        raise ValueError("plus-minus quadratic program needs at least one segment")
    when = evaluated_at or max(parse_kickoff(segment.kickoff_date) for segment in segments)
    player_ids = _player_ids(segments)
    keys = _parameter_keys(player_ids)
    index = {key: col for col, key in enumerate(keys)}
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    targets: list[float] = []
    row = 0
    for segment in segments:
        weight = observation_weight(segment, when)
        for key, value in segment_lhs_terms(segment, birth_dates).items():
            if value == 0.0 or key not in index:
                continue
            rows.append(row)
            cols.append(index[key])
            vals.append(weight * value)
        targets.append(weight * float(segment.goal_diff))
        row += 1
    similars = similar_players(segments)
    for penalty in _penalty_rows(player_ids, similars, birth_dates, when, float(lambda_)):
        for key, value in penalty.items():
            if value == 0.0 or key not in index:
                continue
            rows.append(row)
            cols.append(index[key])
            vals.append(value)
        targets.append(0.0)
        row += 1
    matrix = csr_matrix((vals, (rows, cols)), shape=(row, len(keys)))
    solved = lsqr(matrix, np.asarray(targets, dtype=float), atol=1e-10, btol=1e-10, iter_lim=8000)
    coef = np.asarray(solved[0], dtype=float)
    betas = {player_id: float(coef[index[f"p:{player_id}"]]) for player_id in player_ids}
    age_curve = {year: float(coef[index[f"age:{year}"]]) for year in range(AGE_MIN, AGE_MAX + 1)}
    red_home = tuple(float(coef[index[f"red_home:{n}"]]) for n in range(1, 5))
    red_away = tuple(float(coef[index[f"red_away:{n}"]]) for n in range(1, 5))
    ratings = {
        player_id: rating_at(betas, age_curve, player_id, birth_dates.get(player_id), when)
        for player_id in player_ids
    }
    return PlusMinusSolution(
        player_ids=player_ids,
        betas=betas,
        age_curve=age_curve,
        home_advantage=float(coef[index["home"]]),
        red_home=(red_home[0], red_home[1], red_home[2], red_home[3]),
        red_away=(red_away[0], red_away[1], red_away[2], red_away[3]),
        ratings=ratings,
        evaluated_at=when,
    )


def rating_at(
    betas: Mapping[str, float],
    age_curve: Mapping[int, float],
    player_id: str,
    dob: date | None,
    when: date,
) -> float:
    """``f_AUX(p, when, 1)``. Unknown players contribute only the age curve."""
    total = float(betas.get(player_id, 0.0))
    for year, weight in age_basis(player_age_years(dob, when)).items():
        total += weight * float(age_curve.get(year, 0.0))
    return total


def _player_ids(segments: list[MatchSegment]) -> list[str]:
    ids: set[str] = set()
    for segment in segments:
        ids.update(segment.home_player_ids)
        ids.update(segment.away_player_ids)
    return sorted(ids)


def _parameter_keys(player_ids: list[str]) -> list[str]:
    keys = [f"p:{player_id}" for player_id in player_ids]
    keys.extend(f"age:{year}" for year in range(AGE_MIN, AGE_MAX + 1))
    keys.append("home")
    keys.extend(f"red_home:{n}" for n in range(1, 5))
    keys.extend(f"red_away:{n}" for n in range(1, 5))
    return keys


def _squad_scale(n_players: int) -> float:
    if n_players <= 0:
        return 0.0
    return 11.0 / n_players


def _add_side(
    terms: dict[str, float],
    player_ids: tuple[str, ...],
    signed_scale: float,
    birth_dates: Mapping[str, date | None],
    kickoff: date,
) -> None:
    if signed_scale == 0.0:
        return
    for player_id in player_ids:
        key = f"p:{player_id}"
        terms[key] = terms.get(key, 0.0) + signed_scale
        age = player_age_years(birth_dates.get(player_id), kickoff)
        for year, weight in age_basis(age).items():
            age_key = f"age:{year}"
            terms[age_key] = terms.get(age_key, 0.0) + signed_scale * weight


def _penalty_rows(
    player_ids: list[str],
    similars: Mapping[str, list[tuple[str, date]]],
    birth_dates: Mapping[str, date | None],
    evaluated_at: date,
    lambda_: float,
) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = [{"home": lambda_}]
    for n in range(1, 5):
        rows.append({f"red_home:{n}": lambda_})
        rows.append({f"red_away:{n}": lambda_})
    for year in range(AGE_MIN + 1, AGE_MAX):
        rows.append(
            {
                f"age:{year}": lambda_,
                f"age:{year - 1}": -0.5 * lambda_,
                f"age:{year + 1}": -0.5 * lambda_,
            }
        )
    known = set(player_ids)
    for player_id in player_ids:
        rows.append(
            _player_penalty(player_id, similars.get(player_id, []), birth_dates, evaluated_at, lambda_, known)
        )
    return rows


def _player_penalty(
    player_id: str,
    teammates: list[tuple[str, date]],
    birth_dates: Mapping[str, date | None],
    evaluated_at: date,
    lambda_: float,
    known: set[str],
) -> dict[str, float]:
    """Shrink ``f_AUX(p, T, 1)`` toward teammates, or toward 0 if there are none."""
    coeffs: dict[str, float] = {f"p:{player_id}": 1.0}
    _add_aux_age(coeffs, player_id, birth_dates.get(player_id), evaluated_at, 1.0)
    usable = [(other, when) for other, when in teammates if other in known]
    if usable:
        share = W_SIMILAR / len(usable)
        for other, when in usable:
            coeffs[f"p:{other}"] = coeffs.get(f"p:{other}", 0.0) - share
            _add_aux_age(coeffs, other, birth_dates.get(other), when, -share * W_AGE)
    return {key: lambda_ * value for key, value in coeffs.items()}


def _add_aux_age(
    coeffs: dict[str, float],
    player_id: str,
    dob: date | None,
    when: date,
    age_weight: float,
) -> None:
    del player_id
    for year, weight in age_basis(player_age_years(dob, when)).items():
        key = f"age:{year}"
        coeffs[key] = coeffs.get(key, 0.0) + age_weight * weight
