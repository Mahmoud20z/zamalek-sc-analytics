"""End-to-end tests over the real raw files.

These are the tests that matter: they run the whole pipeline on the committed
raw extracts and check the numbers the dashboard reports.
"""

from __future__ import annotations

import pandas as pd
import pytest

import pipeline as pipeline_pkg
from pipeline import config

# The numbers on the Overview page of the Power BI report.
EXPECTED = {
    "matches": 293,
    "wins": 165,
    "goals_for": 459,
    "goals_against": 256,
    "clean_sheets": 125,
    "win_rate_pct": 56.3,
}


@pytest.fixture(scope="module")
def result():
    return pipeline_pkg.run(write=False)


def test_pipeline_reports_no_errors(result):
    assert result.report.errors == []


def test_headline_numbers_match_the_report(result):
    assert result.headline() == EXPECTED


def test_table_sizes(result):
    counts = result.row_counts()
    assert counts["fact_matches"] == 293
    assert counts["fact_player_season"] == 637
    assert counts["fact_team_season"] == 26
    assert counts["dim_player"] == 91
    assert counts["dim_competition"] == 7
    assert counts["dim_season"] == 6
    assert counts["dim_player_photo"] == 28
    assert counts["dim_date"] == 2557


def test_calendar_dimension_is_continuous(result):
    dim_date = result.tables["dim_date"]
    assert dim_date["date_key"].is_unique
    assert dim_date["date_key"].min() == pd.Timestamp("2020-01-01")
    assert dim_date["date_key"].max() == pd.Timestamp("2026-12-31")
    gaps = dim_date["date_key"].diff().dropna().unique()
    assert list(gaps) == [pd.Timedelta(days=1)]


def test_calendar_weekdays_are_correct(result):
    dim_date = result.tables["dim_date"]
    sample = dim_date[dim_date["date_key"].isin(pd.to_datetime(["2020-01-01", "2026-12-13"]))]
    names = dict(zip(sample["date_key"], sample["weekday_name"]))
    assert names[pd.Timestamp("2020-01-01")] == "Wednesday"
    assert names[pd.Timestamp("2026-12-13")] == "Sunday"


def test_season_labels_follow_the_august_boundary(result):
    dim_date = result.tables["dim_date"]
    first = dim_date[dim_date["date_key"] == pd.Timestamp("2020-07-31")].iloc[0]
    second = dim_date[dim_date["date_key"] == pd.Timestamp("2020-08-01")].iloc[0]
    assert first["season_id"] == "2019-20"
    assert second["season_id"] == "2020-21"


def test_every_match_has_a_result_consistent_with_the_score(result):
    matches = result.matches
    for _, row in matches.iterrows():
        expected = (
            "W" if row["goals_for"] > row["goals_against"]
            else "L" if row["goals_for"] < row["goals_against"]
            else "D"
        )
        assert row["result"] == expected, row["match_id"]


def test_shootouts_never_change_the_result(result):
    matches = result.matches
    shootouts = matches[matches["pens_for"].notna()]
    assert len(shootouts) == 9

    # A shootout is scored separately from the result: a level match stays a
    # draw even when it is won or lost on penalties.
    level = shootouts[shootouts["goals_for"] == shootouts["goals_against"]]
    assert len(level) == 8
    assert set(level["result"]) == {"D"}

    # The one exception is a two-legged tie whose second leg was won 1-0 in
    # normal time and then lost on penalties (2025-26 Confederation Cup final).
    decided = shootouts[shootouts["goals_for"] != shootouts["goals_against"]]
    assert list(decided["match_id"]) == ["M292"]
    assert decided.iloc[0]["result"] == "W"
    assert int(decided.iloc[0]["pens_for"]) < int(decided.iloc[0]["pens_against"])


def test_league_points_only_exist_for_league_matches(result):
    matches = result.matches
    league = matches[matches["competition_id"] == 1]
    cups = matches[matches["competition_id"] != 1]
    assert league["points"].notna().all()
    assert cups["points"].isna().all()
    assert set(league["points"].unique()) == {0, 1, 3}


def test_team_season_sums_back_to_the_match_log(result):
    team_season = result.team_season
    assert int(team_season["matches"].sum()) == 293
    assert int(team_season["wins"].sum()) == 165
    assert int(team_season["goals_for"].sum()) == 459
    assert int(team_season["goals_against"].sum()) == 256
    assert int(team_season["clean_sheets"].sum()) == 125
    assert (
        int(team_season["wins"].sum())
        + int(team_season["draws"].sum())
        + int(team_season["losses"].sum())
        == 293
    )


def test_player_goal_reconciliation_column_is_internally_consistent(result):
    team_season = result.team_season
    assert (
        team_season["goals_for"]
        == team_season["player_goals_sum"] + team_season["team_minus_player_goals"]
    ).all()
    assert int(team_season["team_minus_player_goals"].sum()) == 38


def test_starts_are_derived_from_appearances_and_substitutions(result):
    players = result.tables["fact_player_season"]
    assert (players["starts_derived"] == players["appearances"] - players["subs_on"]).all()
    assert (players["starts_derived"] >= 0).all()


def test_advanced_stats_are_blank_or_complete_per_row(result):
    players = result.tables["fact_player_season"]
    covered = players[players["advanced_source"] != ""]
    assert len(covered) == 115
    for column in config.ADVANCED_COLUMNS:
        assert covered[column].notna().all(), column
    uncovered = players[players["advanced_source"] == ""]
    for column in config.ADVANCED_COLUMNS:
        assert uncovered[column].isna().all(), column


def test_awarded_matches_are_flagged(result):
    matches = result.matches
    awarded = matches[matches["match_type"] == "awarded"]
    assert list(awarded["match_id"]) == ["M181", "M227"]


def test_runner_is_deterministic(tmp_path):
    first = pipeline_pkg.run(out_dir=tmp_path / "a")
    second = pipeline_pkg.run(out_dir=tmp_path / "b")
    for name in first.tables:
        assert first.tables[name].equals(second.tables[name]), name
    for path in first.written:
        twin = tmp_path / "b" / path.name
        assert path.read_text(encoding="utf-8") == twin.read_text(encoding="utf-8")
