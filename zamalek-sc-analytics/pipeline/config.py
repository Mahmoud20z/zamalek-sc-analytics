"""Project constants: paths, the season calendar, and the competition dimension.

Everything that a reader might want to change (where the raw files live, which
competitions exist, which source spellings map to them) is defined here and
nowhere else, so the cleaning layer stays generic.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"

MATCHES_RAW = RAW_DIR / "matches_raw.csv"
PLAYERS_RAW = RAW_DIR / "player_season_raw.csv"
PHOTOS_RAW = RAW_DIR / "player_photos.csv"

CLUB = "Zamalek SC"

# --------------------------------------------------------------------------- #
# Season calendar
# --------------------------------------------------------------------------- #

# The model uses a single reference calendar: a season runs 1 August to 31 July
# and is labelled by its starting year ("2025-26"). Egyptian seasons are played
# on roughly that rhythm but routinely overrun it (see `SEASON_WINDOW_TOLERANCE_DAYS`).
SEASON_START_MONTH = 8
FIRST_SEASON_START_YEAR = 2020
LAST_SEASON_START_YEAR = 2025

# A fixture may be played this many days outside its season's nominal window
# before the pipeline treats it as a data error. Egyptian league seasons have
# finished in August and cup ties have been played a year after their edition's
# nominal close, so the tolerance is wide; anything outside it is a wrong season
# label rather than a delayed fixture.
SEASON_WINDOW_TOLERANCE_DAYS = 400

# The calendar table spans a wider range than the season dimension so that a
# report can slice by calendar month without losing rows.
DIM_DATE_START = date(2020, 1, 1)
DIM_DATE_END = date(2026, 12, 31)


def season_id_for(start_year: int) -> str:
    """'2020-21' style label for a season that starts in `start_year`."""
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def season_start_year(season_id: str) -> int:
    return int(season_id[:4])


def season_bounds(season_id: str) -> tuple[date, date]:
    """Nominal first and last day of a season."""
    start_year = season_start_year(season_id)
    return (
        date(start_year, SEASON_START_MONTH, 1),
        date(start_year + 1, SEASON_START_MONTH - 1, 31),
    )


def calendar_season(day: date) -> str:
    """Season label implied by a calendar date (used to build dim_date)."""
    if day.month >= SEASON_START_MONTH:
        return season_id_for(day.year)
    return season_id_for(day.year - 1)


SEASON_IDS = [
    season_id_for(y) for y in range(FIRST_SEASON_START_YEAR, LAST_SEASON_START_YEAR + 1)
]

# --------------------------------------------------------------------------- #
# Competition dimension
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Competition:
    competition_id: int
    competition_name: str
    short_code: str
    competition_type: str
    governing_body: str
    awards_league_points: bool


# Order matters: competition_id is the sort key of the dimension, and the
# report relies on it to keep the competitions in a football-sensible order.
COMPETITIONS: tuple[Competition, ...] = (
    Competition(1, "Egyptian Premier League", "EPL", "Domestic league", "CAF/Egypt", True),
    Competition(2, "Egypt Cup", "EGYCUP", "Domestic cup", "Egypt", False),
    Competition(3, "Egyptian Super Cup", "EGYSC", "Domestic super cup", "Egypt", False),
    Competition(4, "Egyptian League Cup", "EGYLC", "Domestic cup (league cup)", "Egypt", False),
    Competition(5, "CAF Champions League", "CAFCL", "Continental", "CAF", False),
    Competition(6, "CAF Confederation Cup", "CAFCC", "Continental", "CAF", False),
    Competition(7, "CAF Super Cup", "CAFSC", "Continental super cup", "CAF", False),
)

COMPETITION_BY_ID = {c.competition_id: c for c in COMPETITIONS}
COMPETITION_BY_NAME = {c.competition_name: c for c in COMPETITIONS}

# Source pages spell the same competition in several ways across seasons.
# Every spelling that appears in the raw files must be listed here; the cleaner
# rejects anything else instead of silently dropping or inventing a competition.
COMPETITION_ALIASES: dict[str, str] = {
    # Egyptian Premier League
    "Egyptian Premier League": "Egyptian Premier League",
    "Premier League": "Egyptian Premier League",
    "EPL": "Egyptian Premier League",
    "Egyptian league": "Egyptian Premier League",
    # Egypt Cup
    "Egypt Cup": "Egypt Cup",
    "Egyptian Cup": "Egypt Cup",
    # Egyptian Super Cup
    "Egyptian Super Cup": "Egyptian Super Cup",
    "Egypt Super Cup": "Egyptian Super Cup",
    # Egyptian League Cup
    "Egyptian League Cup": "Egyptian League Cup",
    "League Cup": "Egyptian League Cup",
    # CAF Champions League
    "CAF Champions League": "CAF Champions League",
    "Champions League": "CAF Champions League",
    # CAF Confederation Cup
    "CAF Confederation Cup": "CAF Confederation Cup",
    "Confederation Cup": "CAF Confederation Cup",
    "Confed Cup": "CAF Confederation Cup",
    # CAF Super Cup
    "CAF Super Cup": "CAF Super Cup",
}

# --------------------------------------------------------------------------- #
# Raw file contracts
# --------------------------------------------------------------------------- #

MATCHES_RAW_COLUMNS = [
    "match_no",
    "date",
    "season",
    "competition",
    "round",
    "home_away",
    "opponent",
    "score",
    "notes",
]

PLAYERS_RAW_COLUMNS = [
    "season",
    "competition",
    "player_id",
    "player",
    "position",
    "nationality",
    "in_squad",
    "appearances",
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
    "big_chances_created",
    "clean_sheets",
    "advanced_source",
]

PHOTOS_RAW_COLUMNS = ["player_id", "photo_url", "photo_source"]

# Player columns that only exist for the competitions the advanced provider
# covered. They are either all filled or all empty on a given row.
ADVANCED_COLUMNS = [
    "key_passes",
    "tackles",
    "interceptions",
    "duels_won",
    "clearances",
    "blocks",
    "dribbles_successful",
    "offsides",
    "big_chances_created",
]

# Columns that exist in the source schema but that the provider never filled.
# They are carried through so the table keeps the source layout; the report does
# not use them.
ADVANCED_EMPTY_COLUMNS = ["chances_created"]

# Columns the provider fills but that carry no information (every row is 0).
# Kept for the same reason, flagged in the run report, not used in the report.
CONSTANT_ZERO_COLUMNS = ["blocks"]

PLAYER_COUNT_COLUMNS = [
    "in_squad",
    "appearances",
    "minutes",
    "goals",
    "assists",
    "yellow_cards",
    "second_yellow_cards",
    "red_cards",
    "subs_on",
    "subs_off",
    "clean_sheets",
] + ADVANCED_COLUMNS + ADVANCED_EMPTY_COLUMNS

# Goalscorers are not tracked for every player, so the team total will not equal
# the sum of player goals. This is expected and reconciled in fact_team_season.
EXPECTED_GOAL_RECONCILIATION_NOTE = (
    "Team goals exceed the sum of player goals by own goals, goals by players "
    "who left the squad before the season page was captured, and awarded results."
)
