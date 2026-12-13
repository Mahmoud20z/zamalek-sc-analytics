"""Tests for the analysis layer: the numbers and the findings must agree."""

from __future__ import annotations

import json

import pytest

import pipeline as pipeline_pkg
from analysis import measures
from analysis.metrics import build_findings, compute_summary
from analysis.render_report import build_slice


@pytest.fixture(scope="module")
def summary():
    return compute_summary(pipeline_pkg.run(write=False).tables)


def test_summary_matches_the_pipeline_headline(summary):
    headline = pipeline_pkg.run(write=False).headline()
    assert summary.headline.matches == headline["matches"]
    assert summary.headline.wins == headline["wins"]
    assert summary.headline.goals_for == headline["goals_for"]
    assert summary.headline.goals_against == headline["goals_against"]
    assert summary.headline.clean_sheets == headline["clean_sheets"]
    assert summary.headline.win_rate_pct == headline["win_rate_pct"]


def test_splits_add_up_to_the_whole(summary):
    assert sum(split.matches for split in summary.by_competition) == 293
    assert sum(split.matches for split in summary.by_season) == 293
    assert summary.home.matches + summary.away.matches == 293
    assert sum(split.wins for split in summary.by_competition) == 165


def test_top_scorer_and_share(summary):
    assert summary.players["top_scorer"]["name"] == "Zizo"
    assert summary.players["top_scorer"]["goals"] == 66
    assert summary.players["top_assists"]["name"] == "Zizo"
    assert summary.players["top_assists"]["assists"] == 53
    assert summary.players["players_used"] == 91


def test_coverage_and_reconciliation(summary):
    assert summary.coverage["advanced_rows"] == 115
    assert summary.coverage["player_season_rows"] == 637
    assert summary.reconciliation["unassigned"] == 38


def test_findings_are_complete_and_carry_numbers(summary):
    findings = build_findings(summary)
    assert len(findings) >= 8
    for finding in findings:
        assert finding.title and finding.detail
        assert any(character.isdigit() for character in finding.detail), finding.title


def test_measures_match_the_summary():
    """The DAX re-implementation and the metrics module must not drift apart."""
    ctx = build_slice(pipeline_pkg.run(write=False).tables)
    assert measures.evaluate("Matches", ctx) == 293
    assert measures.evaluate("Wins", ctx) == 165
    assert measures.evaluate("Goals For", ctx) == 459
    assert measures.evaluate("Clean Sheets", ctx) == 125
    assert measures.evaluate("Shootout Win %", ctx) == pytest.approx(5 / 9)
    assert measures.evaluate("Top Scorer", ctx) == "Zizo"
    assert measures.evaluate("Players Used", ctx) == 91


def test_summary_is_json_serialisable(summary):
    payload = json.dumps(summary.to_dict())
    assert '"matches": 293' in payload
