"""Unit tests for the parsing and cleaning layer.

Each test builds the smallest possible raw frame and asserts that the cleaner
either produces the expected typed value or fails loudly with the right check.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from pipeline import config
from pipeline.cleaning import (
    clean_matches,
    clean_players,
    parse_notes,
    parse_score,
    parse_source_int,
    result_from_score,
)
from pipeline.validation import DataValidationError, ValidationReport


def raw_match(**overrides) -> dict[str, str]:
    row = {
        "match_no": "M001",
        "date": "12/12/2020",
        "season": "2020-21",
        "competition": "Premier League",
        "round": "Round 1",
        "home_away": "A",
        "opponent": "El Mokawloon",
        "score": "2-0",
        "notes": "",
    }
    row.update(overrides)
    return row


def raw_player(**overrides) -> dict[str, str]:
    row = {
        "season": "2022-23",
        "competition": "Egyptian Premier League",
        "player_id": "320722",
        "player": "Zizo",
        "position": "Right Winger",
        "nationality": "Egypt",
        "in_squad": "30",
        "appearances": "28",
        "minutes": "2.401",
        "goals": "13",
        "assists": "11",
        "yellow_cards": "3",
        "second_yellow_cards": "0",
        "red_cards": "0",
        "subs_on": "4",
        "subs_off": "6",
        "key_passes": "44",
        "tackles": "21",
        "interceptions": "9",
        "duels_won": "70",
        "clearances": "5",
        "blocks": "0",
        "dribbles_successful": "31",
        "offsides": "6",
        "big_chances_created": "7",
        "chances_created": "-",
        "clean_sheets": "-",
        "advanced_source": "Sofascore",
    }
    row.update(overrides)
    return row


# --------------------------------------------------------------------------- #
# Parsers
# --------------------------------------------------------------------------- #


def test_score_parses_for_and_against():
    report = ValidationReport()
    assert parse_score("3-1", report, "M001") == (3, 1)
    assert report.errors == []


@pytest.mark.parametrize("value", ["3:1", "3", "", "three-one", "3-"])
def test_unparseable_score_is_an_error(value):
    report = ValidationReport()
    assert parse_score(value, report, "M001") is None
    assert [issue.check for issue in report.errors] == ["score.unparseable"]


def test_notes_parse_shootout_extra_time_and_award():
    report = ValidationReport()
    shootout = parse_notes("8-7 pens", report, "M243")
    assert (shootout.decided_by, shootout.pens_for, shootout.pens_against) == ("penalties", 8, 7)

    extra = parse_notes("a.e.t.", report, "M078")
    assert extra.decided_by == "extra_time"

    awarded = parse_notes("awarded", report, "M227")
    assert awarded.awarded is True
    assert awarded.decided_by == "regulation"
    assert report.errors == []


def test_level_shootout_is_rejected():
    report = ValidationReport()
    parse_notes("5-5 pens", report, "M001")
    assert [issue.check for issue in report.errors] == ["notes.shootout-draw"]


def test_unknown_note_is_rejected():
    report = ValidationReport()
    parse_notes("abandoned", report, "M001")
    assert [issue.check for issue in report.errors] == ["notes.unknown"]


def test_source_integer_handles_dot_thousands_separator_and_empty_cells():
    report = ValidationReport()
    assert parse_source_int("1.234", report, "minutes", "M001") == 1234
    assert parse_source_int("535", report, "minutes", "M001") == 535
    assert parse_source_int("-", report, "minutes", "M001") is None
    assert parse_source_int("", report, "minutes", "M001") is None
    assert report.errors == []

    assert parse_source_int("12a", report, "minutes", "M001") is None
    assert [issue.check for issue in report.errors] == ["number.unparseable"]


def test_result_comes_from_the_regulation_score():
    assert result_from_score(2, 0) == "W"
    assert result_from_score(1, 1) == "D"
    assert result_from_score(0, 3) == "L"


# --------------------------------------------------------------------------- #
# Match cleaning
# --------------------------------------------------------------------------- #


def test_clean_match_derives_points_and_stage():
    report = ValidationReport()
    frame = pd.DataFrame([raw_match()])
    cleaned = clean_matches(frame, report)

    assert report.errors == []
    row = cleaned.iloc[0]
    assert row["date_key"] == pd.Timestamp("2020-12-12")
    assert row["stage"] == "1"  # "Round 1" -> "1"
    assert row["result"] == "W"
    assert int(row["points"]) == 3
    assert row["decided_by"] == "regulation"
    assert row["match_type"] == "played"


def test_cup_match_has_no_league_points():
    report = ValidationReport()
    frame = pd.DataFrame([raw_match(competition="Egypt Cup", round="Final")])
    cleaned = clean_matches(frame, report)
    assert pd.isna(cleaned.iloc[0]["points"])
    assert cleaned.iloc[0]["stage"] == "Final"


def test_unknown_competition_fails_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_match(competition="Cairo League")])
    with pytest.raises(DataValidationError) as error:
        clean_matches(frame, report)
        report.raise_if_errors()
    assert "competition.unknown" in str(error.value)


def test_duplicate_match_number_fails_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_match(), raw_match()])
    clean_matches(frame, report)
    assert [issue.check for issue in report.errors] == ["matches.duplicate"]


def test_match_in_the_wrong_season_fails_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_match(date="12/12/2025", season="2020-21")])
    clean_matches(frame, report)
    assert [issue.check for issue in report.errors] == ["matches.season-window"]


def test_delayed_fixture_is_a_warning_not_an_error():
    # 2021-08-07 is a real 2020-21 league fixture played after the nominal window.
    report = ValidationReport()
    frame = pd.DataFrame([raw_match(date="07/08/2021", season="2020-21")])
    cleaned = clean_matches(frame, report)
    assert report.errors == []
    assert [issue.check for issue in report.warnings] == ["matches.delayed-fixture"]
    assert len(cleaned) == 1


def test_bad_date_fails_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_match(date="2020-12-12")])
    clean_matches(frame, report)
    assert [issue.check for issue in report.errors] == ["date.unparseable"]


# --------------------------------------------------------------------------- #
# Player cleaning
# --------------------------------------------------------------------------- #


def test_clean_player_parses_thousands_separator():
    report = ValidationReport()
    cleaned = clean_players(pd.DataFrame([raw_player()]), report)
    assert report.errors == []
    assert int(cleaned.iloc[0]["minutes"]) == 2401
    assert cleaned.iloc[0]["advanced_source"] == "Sofascore"
    assert pd.isna(cleaned.iloc[0]["chances_created"])


def test_half_filled_advanced_block_fails_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_player(tackles="-")])
    clean_players(frame, report)
    assert [issue.check for issue in report.errors] == ["players.advanced-partial"]


def test_advanced_stats_without_a_source_fail_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_player(advanced_source="")])
    clean_players(frame, report)
    assert [issue.check for issue in report.errors] == ["players.advanced-source"]


def test_clean_sheets_on_an_outfielder_fail_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_player(clean_sheets="4")])
    clean_players(frame, report)
    assert [issue.check for issue in report.errors] == ["players.clean-sheets-position"]


def test_more_substitute_appearances_than_appearances_fails_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_player(appearances="2", subs_on="5")])
    clean_players(frame, report)
    assert "players.subs-on" in [issue.check for issue in report.errors]


def test_duplicate_player_season_fails_loudly():
    report = ValidationReport()
    frame = pd.DataFrame([raw_player(), raw_player()])
    clean_players(frame, report)
    assert [issue.check for issue in report.errors] == ["players.duplicate"]


def test_whitespace_is_trimmed_and_reported():
    report = ValidationReport()
    players = clean_players(pd.DataFrame([raw_player(player="  Zizo ")]), report)
    matches = clean_matches(pd.DataFrame([raw_match(opponent="Smouha ")]), report)
    assert players.iloc[0]["player_name"] == "Zizo"
    assert matches.iloc[0]["opponent"] == "Smouha"
    assert [issue.check for issue in report.warnings].count("text.whitespace") == 2


def test_missing_column_is_reported_before_parsing(tmp_path):
    path = tmp_path / "matches_raw.csv"
    path.write_text("match_no,date\nM001,12/12/2020\n", encoding="utf-8")
    report = ValidationReport()
    from pipeline.cleaning import read_raw_csv

    read_raw_csv(path, config.MATCHES_RAW_COLUMNS, report)
    checks = [issue.check for issue in report.errors]
    assert "file.columns" in checks
