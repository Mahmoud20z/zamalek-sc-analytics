"""Python implementations of the DAX measures in ``_Measures.tmdl``.

Each function mirrors the DAX expression one-for-one, including the detail that
matters for correctness: the change measures always compare the latest season
with the one before it regardless of slicers, and the per-90 measures divide by
advanced-coverage minutes only, not by all minutes played.

Anything not implemented raises :class:`UnsupportedMeasure` so the renderer can
show a placeholder instead of a wrong number.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

import pandas as pd

from .report_model import FieldRef


class UnsupportedMeasure(KeyError):
    pass


@dataclass(frozen=True)
class Slice:
    """The rows a visual is looking at, plus the unfiltered tables."""

    matches: pd.DataFrame
    players: pd.DataFrame
    team_season: pd.DataFrame
    full_matches: pd.DataFrame
    full_players: pd.DataFrame
    dim_season: pd.DataFrame
    dim_competition: pd.DataFrame
    dim_player: pd.DataFrame

    def with_rows(self, matches: pd.DataFrame, players: pd.DataFrame, team_season: pd.DataFrame) -> "Slice":
        return replace(self, matches=matches, players=players, team_season=team_season)


def _divide(numerator: float, denominator: float) -> float | None:
    if not denominator:
        return None
    return numerator / denominator


# --------------------------------------------------------------------------- #
# Match measures
# --------------------------------------------------------------------------- #


def matches(ctx: Slice) -> int:
    return len(ctx.matches)


def wins(ctx: Slice) -> int:
    return int((ctx.matches["result"] == "W").sum())


def draws(ctx: Slice) -> int:
    return int((ctx.matches["result"] == "D").sum())


def losses(ctx: Slice) -> int:
    return int((ctx.matches["result"] == "L").sum())


def goals_for(ctx: Slice) -> int:
    return int(ctx.matches["goals_for"].sum())


def goals_against(ctx: Slice) -> int:
    return int(ctx.matches["goals_against"].sum())


def clean_sheets(ctx: Slice) -> int:
    return int((ctx.matches["goals_against"] == 0).sum())


def shootouts(ctx: Slice) -> int:
    return int(ctx.matches["pens_for"].notna().sum())


def shootouts_won(ctx: Slice) -> int:
    frame = ctx.matches
    return int((frame["pens_for"] > frame["pens_against"]).sum())


def league_points(ctx: Slice) -> int:
    return int(ctx.matches["points"].sum())


def _season_measure(ctx: Slice, measure: Callable[[Slice], float], season: str) -> float | None:
    """Evaluate a match measure for one season, ignoring the current filters."""
    matches = ctx.full_matches[ctx.full_matches["season_id"] == season]
    return measure(replace(ctx, matches=matches))


def _latest_and_prior_seasons(ctx: Slice) -> tuple[str, str]:
    seasons = sorted(ctx.dim_season["season_id"])
    return seasons[-1], seasons[-2]


def goals_for_change(ctx: Slice) -> float:
    latest, prior = _latest_and_prior_seasons(ctx)
    current = _season_measure(ctx, goals_for, latest) or 0
    previous = _season_measure(ctx, goals_for, prior) or 0
    return current - previous


def goals_per_match_change(ctx: Slice) -> float | None:
    # With one season in context (a column per season) the change is that season
    # against the one before it; with no season in context it is the latest pair.
    seasons_in_context = sorted(ctx.matches["season_id"].unique()) if not ctx.matches.empty else []
    if len(seasons_in_context) == 1:
        latest = seasons_in_context[0]
        all_seasons = sorted(ctx.dim_season["season_id"])
        position = all_seasons.index(latest)
        if position == 0:
            return None
        prior = all_seasons[position - 1]
    else:
        latest, prior = _latest_and_prior_seasons(ctx)

    def per_match(season: str) -> float | None:
        matches = ctx.full_matches[ctx.full_matches["season_id"] == season]
        return _divide(float(matches["goals_for"].sum()), len(matches))

    current, previous = per_match(latest), per_match(prior)
    if current is None or previous is None:
        return None
    return current - previous


def win_pct_change(ctx: Slice) -> float | None:
    latest, prior = _latest_and_prior_seasons(ctx)

    def rate(season: str) -> float | None:
        matches = ctx.full_matches[ctx.full_matches["season_id"] == season]
        return _divide(float((matches["result"] == "W").sum()), len(matches))

    current, previous = rate(latest), rate(prior)
    if current is None or previous is None:
        return None
    return current - previous


def cumulative_points(ctx: Slice) -> int:
    if ctx.matches.empty:
        return 0
    last_season = ctx.matches["season_id"].max()
    frame = ctx.full_matches[ctx.full_matches["season_id"] <= last_season]
    return int(frame["points"].sum())


def matches_in_competition(ctx: Slice) -> int:
    return int(len(ctx.team_season))


# --------------------------------------------------------------------------- #
# Player measures
# --------------------------------------------------------------------------- #


def player_goals(ctx: Slice) -> int:
    return int(ctx.players["goals"].sum())


def player_assists(ctx: Slice) -> int:
    return int(ctx.players["assists"].sum())


def player_appearances(ctx: Slice) -> int:
    return int(ctx.players["appearances"].sum())


def player_minutes(ctx: Slice) -> int:
    return int(ctx.players["minutes"].sum())


def player_starts(ctx: Slice) -> int:
    return int(ctx.players["starts_derived"].sum())


def advanced_mask(frame: pd.DataFrame) -> pd.Series:
    return frame["key_passes"].notna()


def advanced_minutes(ctx: Slice) -> int:
    return int(ctx.players.loc[advanced_mask(ctx.players), "minutes"].sum())


def _sum_column(column: str) -> Callable[[Slice], int]:
    def measure(ctx: Slice) -> int:
        return int(ctx.players[column].fillna(0).sum())

    return measure


def _per_90(column: str) -> Callable[[Slice], float | None]:
    def measure(ctx: Slice) -> float | None:
        total = int(ctx.players[column].fillna(0).sum())
        minutes = advanced_minutes(ctx)
        return _divide(total * 90, minutes)

    return measure


def _name_for(ctx: Slice, player_id: str) -> str:
    match = ctx.dim_player.loc[ctx.dim_player["player_id"] == player_id, "player_name"]
    return str(match.iloc[0]) if len(match) else player_id


def top_scorer(ctx: Slice) -> str:
    if ctx.players.empty:
        return ""
    per_player = ctx.players.groupby("player_id")["goals"].sum()
    return _name_for(ctx, str(per_player.idxmax()))


def top_scorer_goals(ctx: Slice) -> int:
    if ctx.players.empty:
        return 0
    per_player = ctx.players.groupby("player_id")["goals"].sum()
    return int(per_player.max())


def top_contributor(ctx: Slice) -> str:
    if ctx.players.empty:
        return ""
    frame = ctx.players.copy()
    frame["contributions"] = frame["goals"] + frame["assists"]
    per_player = frame.groupby("player_id")["contributions"].sum()
    return _name_for(ctx, str(per_player.idxmax()))


def advanced_coverage(ctx: Slice) -> str:
    covered = int(advanced_mask(ctx.players).sum())
    if covered == 0:
        return "No data"
    return f"{covered:,}"


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #

MEASURES: dict[str, Callable[[Slice], float | str | None]] = {
    "Matches": matches,
    "Wins": wins,
    "Draws": draws,
    "Losses": losses,
    "Win %": lambda ctx: _divide(wins(ctx), matches(ctx)),
    "Draw %": lambda ctx: _divide(draws(ctx), matches(ctx)),
    "Loss %": lambda ctx: _divide(losses(ctx), matches(ctx)),
    "Goals For": goals_for,
    "Goals Against": goals_against,
    "Goal Difference": lambda ctx: goals_for(ctx) - goals_against(ctx),
    "Goals per Match": lambda ctx: _divide(goals_for(ctx), matches(ctx)),
    "Conceded per Match": lambda ctx: _divide(goals_against(ctx), matches(ctx)),
    "Clean Sheets": clean_sheets,
    "Clean Sheet %": lambda ctx: _divide(clean_sheets(ctx), matches(ctx)),
    "Shootouts": shootouts,
    "Shootouts Won": shootouts_won,
    "Shootout Win %": lambda ctx: _divide(shootouts_won(ctx), shootouts(ctx)),
    "League Points": league_points,
    "Points per Match": lambda ctx: _divide(
        league_points(ctx), int((ctx.matches["competition_id"] == 1).sum())
    ),
    "Goals For Change": goals_for_change,
    "Goals per Match Change": goals_per_match_change,
    "Win % Change": win_pct_change,
    "Cumulative Points": cumulative_points,
    "Matches in Competition": matches_in_competition,
    "Player Goals": player_goals,
    "Player Assists": player_assists,
    "Goal Contributions": lambda ctx: player_goals(ctx) + player_assists(ctx),
    "Player Appearances": player_appearances,
    "Player Minutes": player_minutes,
    "Player Starts": player_starts,
    "Goals per 90": lambda ctx: _divide(player_goals(ctx) * 90, player_minutes(ctx)),
    "Assists per 90": lambda ctx: _divide(player_assists(ctx) * 90, player_minutes(ctx)),
    "Minutes per Appearance": lambda ctx: _divide(player_minutes(ctx), player_appearances(ctx)),
    "Yellow Cards": _sum_column("yellow_cards"),
    "Red Cards": _sum_column("red_cards"),
    "Discipline Points": lambda ctx: int(ctx.players["yellow_cards"].fillna(0).sum())
    + 3 * int(ctx.players["red_cards"].fillna(0).sum()),
    "Players Used": lambda ctx: int(ctx.players["player_id"].nunique()),
    "Top Scorer": top_scorer,
    "Top Scorer Goals": top_scorer_goals,
    "Top Contributor": top_contributor,
    "Advanced Player-Seasons": lambda ctx: int(advanced_mask(ctx.players).sum()),
    "Advanced Coverage": advanced_coverage,
    "Advanced Minutes": advanced_minutes,
    "Key Passes": _sum_column("key_passes"),
    "Big Chances Created": _sum_column("big_chances_created"),
    "Tackles": _sum_column("tackles"),
    "Interceptions": _sum_column("interceptions"),
    "Duels Won": _sum_column("duels_won"),
    "Clearances": _sum_column("clearances"),
    "Blocks": _sum_column("blocks"),
    "Dribbles Completed": _sum_column("dribbles_successful"),
    "Offsides": _sum_column("offsides"),
    "Keeper Clean Sheets": _sum_column("clean_sheets"),
    "Tackles per 90": _per_90("tackles"),
    "Interceptions per 90": _per_90("interceptions"),
    "Key Passes per 90": _per_90("key_passes"),
    "Duels Won per 90": _per_90("duels_won"),
    "Big Chances per 90": _per_90("big_chances_created"),
    # The metric switch defaults to Goals; the renderer shows the default state.
    "Selected Metric": player_goals,
    "Profile Player": lambda ctx: "Select a player",
    "Profile Position": lambda ctx: "-",
    "Profile Nationality": lambda ctx: "-",
}


def evaluate(name: str, ctx: Slice):
    if name not in MEASURES:
        raise UnsupportedMeasure(name)
    return MEASURES[name](ctx)


# --------------------------------------------------------------------------- #
# Filtering by a dimension member
# --------------------------------------------------------------------------- #


def filter_by(ctx: Slice, ref: FieldRef, value) -> Slice:
    """Slice the facts down to one member of a dimension or a fact column."""
    matches = ctx.matches
    players = ctx.players
    team_season = ctx.team_season

    if ref.entity == "dim_season" and ref.prop == "season_id":
        mask = matches["season_id"] == value
        return ctx.with_rows(
            matches[mask],
            players[players["season_id"] == value],
            team_season[team_season["season_id"] == value],
        )

    if ref.entity == "dim_competition" and ref.prop == "competition_name":
        competition_id = int(
            ctx.dim_competition.loc[ctx.dim_competition["competition_name"] == value, "competition_id"].iloc[0]
        )
        return ctx.with_rows(
            matches[matches["competition_id"] == competition_id],
            players[players["competition_id"] == competition_id],
            team_season[team_season["competition_id"] == competition_id],
        )

    if ref.entity == "dim_player" and ref.prop in {"player_name", "player_id"}:
        return ctx.with_rows(
            matches,
            players[players["player_id"] == value],
            team_season,
        )

    if ref.entity == "dim_player" and ref.prop == "position":
        return ctx.with_rows(matches, players[players["position"] == value], team_season)

    if ref.entity == "fact_matches" and ref.prop in {"result", "venue", "opponent", "match_type", "decided_by"}:
        mask = matches[ref.prop] == value
        return ctx.with_rows(matches[mask], players, team_season)

    raise KeyError(f"cannot filter {ref.key} by {value!r}")


def category_values(ctx: Slice, ref: FieldRef) -> list:
    """Distinct members of a grouping column, in the order the model sorts them."""
    if ref.entity == "dim_season":
        column = "season_id" if ref.prop == "season_id" else ref.prop
        frame = ctx.dim_season.sort_values("start_date")
        return list(frame[column].unique())
    if ref.entity == "dim_competition":
        frame = ctx.dim_competition.sort_values("competition_id")
        return list(frame[ref.prop].unique())
    if ref.entity == "dim_player":
        if ref.prop in {"player_name", "player_id"}:
            # Keyed by id: two players can share a name, and the model keeps them apart.
            return list(ctx.dim_player.sort_values("player_name")["player_id"].unique())
        return list(ctx.dim_player[ref.prop].dropna().unique())
    if ref.entity == "fact_matches":
        return list(pd.Series(ctx.full_matches[ref.prop]).dropna().unique())
    if ref.entity == "fact_player_season":
        return list(ctx.full_players[ref.prop].dropna().unique())
    if ref.entity == "fact_team_season":
        return list(ctx.team_season[ref.prop].dropna().unique())
    raise KeyError(f"cannot enumerate {ref.key}")


def member_label(ctx: Slice, ref: FieldRef, member) -> str:
    """Display label for a category member (player ids render as names)."""
    if ref.entity == "dim_player" and ref.prop in {"player_name", "player_id"}:
        return _name_for(ctx, str(member))
    return str(member)
