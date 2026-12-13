"""Builds the star schema the Power BI model imports.

Five dimensions and three fact tables, all derived from the two cleaned raw
frames plus two small config-driven tables (competition, season, calendar).
The output column names and order match the tables inside ``report/`` exactly,
which is what makes the parity test in ``tests/test_golden.py`` possible.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from . import config
from .validation import ValidationReport

WEEKDAY_NAMES = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]
MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

# Column order of every table, as the semantic model defines it.
TABLE_COLUMNS: dict[str, list[str]] = {
    "dim_competition": [
        "competition_id",
        "competition_name",
        "short_code",
        "competition_type",
        "governing_body",
    ],
    "dim_season": ["season_id", "label", "start_date", "end_date"],
    "dim_player": [
        "player_id",
        "player_name",
        "position",
        "nationality",
        "first_season",
        "last_season",
    ],
    "dim_player_photo": ["player_id", "photo_url", "photo_source"],
    "dim_date": [
        "date_key",
        "date",
        "year",
        "quarter",
        "month",
        "month_name",
        "day",
        "weekday_name",
        "weekday_num",
        "season_id",
    ],
    "fact_matches": [
        "match_id",
        "date_key",
        "season_id",
        "competition_id",
        "stage",
        "venue",
        "opponent",
        "goals_for",
        "goals_against",
        "result",
        "points",
        "decided_by",
        "pens_for",
        "pens_against",
        "match_type",
    ],
    "fact_player_season": [
        "season_id",
        "competition_id",
        "player_id",
        "player_name",
        "position",
        "nationality",
        "squad_appearances",
        "appearances",
        "starts_derived",
        "minutes",
        "goals",
        "assists",
        "yellow_cards",
        "second_yellow_cards",
        "red_cards",
        "subs_on",
        "subs_off",
        "key_passes",
        "chances_created",
        "tackles",
        "interceptions",
        "duels_won",
        "clearances",
        "blocks",
        "dribbles_successful",
        "offsides",
        "clean_sheets",
        "big_chances_created",
        "advanced_source",
    ],
    "fact_team_season": [
        "season_id",
        "competition_id",
        "matches",
        "wins",
        "draws",
        "losses",
        "goals_for",
        "goals_against",
        "clean_sheets",
        "points",
        "penalty_shootouts_won",
        "penalty_shootouts_lost",
        "matches_awarded",
        "player_goals_sum",
        "team_minus_player_goals",
    ],
}


# --------------------------------------------------------------------------- #
# Dimensions
# --------------------------------------------------------------------------- #


def build_dim_competition() -> pd.DataFrame:
    rows = [
        {
            "competition_id": c.competition_id,
            "competition_name": c.competition_name,
            "short_code": c.short_code,
            "competition_type": c.competition_type,
            "governing_body": c.governing_body,
        }
        for c in config.COMPETITIONS
    ]
    return pd.DataFrame(rows)


def build_dim_season() -> pd.DataFrame:
    rows = []
    for season_id in config.SEASON_IDS:
        start, end = config.season_bounds(season_id)
        rows.append(
            {
                "season_id": season_id,
                "label": season_id,
                "start_date": pd.Timestamp(start),
                "end_date": pd.Timestamp(end),
            }
        )
    return pd.DataFrame(rows)


def build_dim_date(start: date = config.DIM_DATE_START, end: date = config.DIM_DATE_END) -> pd.DataFrame:
    """One row per calendar day, with the season each day belongs to."""
    rows = []
    day = start
    while day <= end:
        rows.append(
            {
                "date_key": pd.Timestamp(day),
                "date": pd.Timestamp(day),
                "year": day.year,
                "quarter": (day.month - 1) // 3 + 1,
                "month": day.month,
                "month_name": MONTH_NAMES[day.month - 1],
                "day": day.day,
                "weekday_name": WEEKDAY_NAMES[day.weekday()],
                "weekday_num": day.isoweekday(),
                "season_id": config.calendar_season(day),
            }
        )
        day += timedelta(days=1)
    return pd.DataFrame(rows)


def build_dim_player(players: pd.DataFrame, report: ValidationReport) -> pd.DataFrame:
    """One row per player, with the first and last season he appears in."""
    rows = []
    for player_id, group in players.groupby("player_id", sort=True):
        for column in ("player_name", "position", "nationality"):
            distinct = group[column].unique()
            if len(distinct) > 1:
                latest = group.sort_values("season_id").iloc[-1][column]
                report.warn(
                    "dim_player.inconsistent-attribute",
                    f"{player_id} has {len(distinct)} different {column} values "
                    f"({', '.join(sorted(distinct))}); using the latest season's {latest!r}",
                    player_id,
                )
        latest_row = group.sort_values("season_id").iloc[-1]
        rows.append(
            {
                "player_id": player_id,
                "player_name": latest_row["player_name"],
                "position": latest_row["position"],
                "nationality": latest_row["nationality"],
                "first_season": group["season_id"].min(),
                "last_season": group["season_id"].max(),
            }
        )
    frame = pd.DataFrame(rows)
    report.count("dim_player.rows", len(frame))
    return frame


def build_dim_player_photo(
    photos: pd.DataFrame, players: pd.DataFrame, report: ValidationReport
) -> pd.DataFrame:
    known = set(players["player_id"])
    rows = []
    seen: set[str] = set()
    for record in photos.to_dict("records"):
        player_id = str(record["player_id"]).strip()
        url = str(record["photo_url"]).strip()
        source = str(record["photo_source"]).strip()
        if player_id in seen:
            report.error("photos.duplicate", f"{player_id} has more than one photo", player_id)
            continue
        seen.add(player_id)
        if player_id not in known:
            report.error(
                "photos.unknown-player",
                f"photo for {player_id}, which is not in the player dimension",
                player_id,
            )
            continue
        if not url.startswith(("http://", "https://")):
            report.error("photos.url", f"photo url {url!r} is not absolute", player_id)
            continue
        if not source:
            report.warn("photos.source", "photo has no source label", player_id)
        rows.append({"player_id": player_id, "photo_url": url, "photo_source": source})
    frame = pd.DataFrame(rows, columns=TABLE_COLUMNS["dim_player_photo"])
    report.count("dim_player_photo.rows", len(frame))
    return frame.sort_values("player_id").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Facts
# --------------------------------------------------------------------------- #


def build_fact_matches(matches: pd.DataFrame) -> pd.DataFrame:
    frame = matches[TABLE_COLUMNS["fact_matches"]].copy()
    return frame.sort_values("match_id").reset_index(drop=True)


def build_fact_player_season(players: pd.DataFrame, report: ValidationReport) -> pd.DataFrame:
    frame = players.copy()
    # Starts are not published as their own column; they follow from appearances
    # and substitutions on, because a substitute appearance cannot be a start.
    frame["starts_derived"] = frame["appearances"] - frame["subs_on"]
    negative = frame[frame["starts_derived"] < 0]
    for _, row in negative.iterrows():
        report.error(
            "players.starts-negative",
            f"appearances ({row['appearances']}) minus subs_on ({row['subs_on']}) is negative",
            str(row["player_id"]),
        )
    frame = frame[TABLE_COLUMNS["fact_player_season"]]
    return frame.sort_values(
        ["season_id", "competition_id", "player_id"], kind="mergesort"
    ).reset_index(drop=True)


def build_fact_team_season(
    matches: pd.DataFrame, players: pd.DataFrame, report: ValidationReport
) -> pd.DataFrame:
    """Aggregate the match log to season x competition and reconcile player goals."""
    rows = []
    grouped = matches.groupby(["season_id", "competition_id"], sort=True)
    player_goals = (
        players.groupby(["season_id", "competition_id"])["goals"].sum().astype("Int64")
    )

    for (season_id, competition_id), group in grouped:
        goals_for = int(group["goals_for"].sum())
        goals_against = int(group["goals_against"].sum())
        shootouts = group[group["pens_for"].notna()]
        player_goals_sum = int(player_goals.get((season_id, competition_id), 0))
        rows.append(
            {
                "season_id": season_id,
                "competition_id": competition_id,
                "matches": len(group),
                "wins": int((group["result"] == "W").sum()),
                "draws": int((group["result"] == "D").sum()),
                "losses": int((group["result"] == "L").sum()),
                "goals_for": goals_for,
                "goals_against": goals_against,
                "clean_sheets": int((group["goals_against"] == 0).sum()),
                "points": int(group["points"].sum()),
                "penalty_shootouts_won": int((shootouts["pens_for"] > shootouts["pens_against"]).sum()),
                "penalty_shootouts_lost": int((shootouts["pens_for"] < shootouts["pens_against"]).sum()),
                "matches_awarded": int((group["match_type"] == "awarded").sum()),
                "player_goals_sum": player_goals_sum,
                "team_minus_player_goals": goals_for - player_goals_sum,
            }
        )

    frame = pd.DataFrame(rows, columns=TABLE_COLUMNS["fact_team_season"])
    for column in TABLE_COLUMNS["fact_team_season"][2:]:
        frame[column] = frame[column].astype("Int64")

    # Player rows must never describe a competition the team did not play in.
    known = set(zip(frame["season_id"], frame["competition_id"]))
    orphans = set(zip(players["season_id"], players["competition_id"])) - known
    for season_id, competition_id in sorted(orphans):
        report.error(
            "team_season.orphan-player-rows",
            f"player rows exist for {season_id} / competition {competition_id} "
            "but no match was played in it",
        )

    report.note(
        "goal-reconciliation",
        f"{int(frame['goals_for'].sum())} team goals vs "
        f"{int(frame['player_goals_sum'].sum())} player goals "
        f"({int(frame['team_minus_player_goals'].sum())} unassigned). "
        + config.EXPECTED_GOAL_RECONCILIATION_NOTE,
    )
    return frame.sort_values(["season_id", "competition_id"]).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Reconciliation checks that span tables
# --------------------------------------------------------------------------- #


def check_team_season_reconciles(
    matches: pd.DataFrame, team_season: pd.DataFrame, report: ValidationReport
) -> None:
    """fact_team_season must be a faithful aggregation of fact_matches."""
    grouped = matches.groupby(["season_id", "competition_id"])
    for (season_id, competition_id), group in grouped:
        row = team_season[
            (team_season["season_id"] == season_id)
            & (team_season["competition_id"] == competition_id)
        ]
        if row.empty:
            report.error(
                "team_season.missing",
                f"no aggregate row for {season_id} / competition {competition_id}",
            )
            continue
        row = row.iloc[0]
        expected = {
            "matches": len(group),
            "wins": int((group["result"] == "W").sum()),
            "draws": int((group["result"] == "D").sum()),
            "losses": int((group["result"] == "L").sum()),
            "goals_for": int(group["goals_for"].sum()),
            "goals_against": int(group["goals_against"].sum()),
            "clean_sheets": int((group["goals_against"] == 0).sum()),
        }
        for column, value in expected.items():
            if int(row[column]) != value:
                report.error(
                    "team_season.reconcile",
                    f"{season_id} / competition {competition_id}: {column} is "
                    f"{int(row[column])}, match log says {value}",
                )
        report.count("team_season.reconciled-rows", 1)


def check_referential_integrity(
    matches: pd.DataFrame,
    players: pd.DataFrame,
    dim_player: pd.DataFrame,
    dim_competition: pd.DataFrame,
    dim_season: pd.DataFrame,
    report: ValidationReport,
) -> None:
    competitions = set(dim_competition["competition_id"])
    seasons = set(dim_season["season_id"])
    player_ids = set(dim_player["player_id"])

    for name, frame in (("fact_matches", matches), ("fact_player_season", players)):
        unknown = set(frame["competition_id"]) - competitions
        if unknown:
            report.error("integrity.competition", f"{name} references unknown competition ids {sorted(unknown)}")
        unknown = set(frame["season_id"]) - seasons
        if unknown:
            report.error("integrity.season", f"{name} references unknown seasons {sorted(unknown)}")

    unknown_players = set(players["player_id"]) - player_ids
    if unknown_players:
        report.error("integrity.player", f"fact_player_season references unknown players {sorted(unknown_players)[:5]}")

    unused_players = player_ids - set(players["player_id"])
    if unused_players:
        report.error(
            "integrity.player-unused",
            f"dim_player has players with no stats: {sorted(unused_players)[:5]}",
        )
    report.count("integrity.tables-checked", 2)


def check_match_date_coverage(matches: pd.DataFrame, dim_date: pd.DataFrame, report: ValidationReport) -> None:
    dates = set(dim_date["date_key"])
    missing = sorted(set(matches["date_key"]) - dates)
    if missing:
        report.error(
            "integrity.calendar",
            f"{len(missing)} match date(s) fall outside the calendar dimension, "
            f"first is {missing[0].date()}",
        )
    report.count("integrity.calendar-dates", len(matches))
