"""Parity test: the pipeline must reproduce the tables inside the Power BI model.

``tests/golden/`` holds an export of the eight tables as they sit inside
``report/Zamalek.SemanticModel`` (they are stored inline in the TMDL). The
pipeline output is compared cell by cell against that export.

One difference is expected and asserted below rather than papered over: the
shipped model records ``matches_awarded = 0`` for the 2024-25 league even though
match M227 (11 Mar 2025, Al Ahly, 3-0) is stored as ``match_type = 'awarded'``
in the same model. The pipeline derives the column from the match log, so it
says 1, which is the correct figure. See README, "Known differences".
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import pipeline as pipeline_pkg
from pipeline import model
from pipeline.pipeline import _format_for_csv

GOLDEN = Path(__file__).resolve().parent / "golden"

KEY_COLUMNS = {
    "dim_competition": ["competition_id"],
    "dim_season": ["season_id"],
    "dim_player": ["player_id"],
    "dim_player_photo": ["player_id"],
    "fact_matches": ["match_id"],
    "fact_player_season": ["season_id", "competition_id", "player_id"],
    "fact_team_season": ["season_id", "competition_id"],
}

# (table, key values, column) -> (value in the shipped model, value the pipeline produces)
DOCUMENTED_DIFFERENCES = {
    ("fact_team_season", ("2024-25", "1"), "matches_awarded"): ("0", "1"),
}

TABLES = sorted(KEY_COLUMNS)


@pytest.fixture(scope="module")
def result():
    return pipeline_pkg.run(write=False)


def _diffs(table: str, frame: pd.DataFrame, key: list[str]) -> list[tuple[tuple, str, str, str]]:
    golden = pd.read_csv(GOLDEN / f"{table}.csv", dtype=str, keep_default_na=False)
    produced = _format_for_csv(frame, model.TABLE_COLUMNS[table])
    assert list(golden.columns) == list(produced.columns), f"{table} column order differs"

    golden = golden.sort_values(key).reset_index(drop=True)
    produced = produced.sort_values(key).reset_index(drop=True)
    assert len(golden) == len(produced), f"{table} row count differs"

    diffs = []
    for column in golden.columns:
        mismatch = golden[column].fillna("") != produced[column].fillna("")
        for position in golden.index[mismatch]:
            key_value = tuple(golden.at[position, k] for k in key)
            diffs.append((key_value, column, golden.at[position, column], produced.at[position, column]))
    return diffs


@pytest.mark.parametrize("table", TABLES)
def test_table_matches_the_shipped_model(table, result):
    diffs = _diffs(table, result.tables[table], KEY_COLUMNS[table])
    unexpected = [
        diff
        for diff in diffs
        if DOCUMENTED_DIFFERENCES.get((table, diff[0], diff[1]))
        != (diff[2], diff[3])
    ]
    assert unexpected == [], f"{table} differs from the model: {unexpected[:5]}"


def test_the_documented_difference_is_still_the_only_one(result):
    """If the model is ever rebuilt with the corrected flag, this test tells us."""
    diffs = _diffs("fact_team_season", result.tables["fact_team_season"], KEY_COLUMNS["fact_team_season"])
    assert diffs == [(("2024-25", "1"), "matches_awarded", "0", "1")]
