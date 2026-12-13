"""Orchestration: raw files in, star schema out, validation in between."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import config, model
from .cleaning import clean_matches, clean_players, read_raw_csv
from .validation import ValidationReport


@dataclass
class PipelineResult:
    tables: dict[str, pd.DataFrame]
    report: ValidationReport
    written: list[Path] = field(default_factory=list)

    def row_counts(self) -> dict[str, int]:
        return {name: len(frame) for name, frame in self.tables.items()}

    @property
    def matches(self) -> pd.DataFrame:
        return self.tables["fact_matches"]

    @property
    def team_season(self) -> pd.DataFrame:
        return self.tables["fact_team_season"]

    def headline(self) -> dict[str, float]:
        """The six numbers the dashboard puts on its Overview page."""
        matches = self.matches
        total = len(matches)
        wins = int((matches["result"] == "W").sum())
        return {
            "matches": total,
            "wins": wins,
            "goals_for": int(matches["goals_for"].sum()),
            "goals_against": int(matches["goals_against"].sum()),
            "clean_sheets": int((matches["goals_against"] == 0).sum()),
            "win_rate_pct": round(100 * wins / total, 1),
        }


def _format_for_csv(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Turn typed columns back into the exact strings the semantic model holds."""
    out = pd.DataFrame(index=frame.index)
    for column in columns:
        series = frame[column]
        if pd.api.types.is_datetime64_any_dtype(series):
            out[column] = series.dt.strftime("%Y-%m-%d")
        elif pd.api.types.is_integer_dtype(series) or str(series.dtype) == "Int64":
            out[column] = series.map(lambda v: "" if pd.isna(v) else str(int(v)))
        else:
            out[column] = series.map(lambda v: "" if pd.isna(v) else str(v))
    return out


def write_tables(tables: dict[str, pd.DataFrame], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, columns in model.TABLE_COLUMNS.items():
        frame = _format_for_csv(tables[name], columns)
        path = out_dir / f"{name}.csv"
        frame.to_csv(path, index=False, encoding="utf-8")
        written.append(path)
    return written


def run(raw_dir: Path | None = None, out_dir: Path | None = None, write: bool = True) -> PipelineResult:
    """Run the whole pipeline. Raises DataValidationError if anything is wrong."""
    raw_dir = Path(raw_dir) if raw_dir is not None else config.RAW_DIR
    out_dir = Path(out_dir) if out_dir is not None else config.PROCESSED_DIR
    report = ValidationReport()

    matches_raw = read_raw_csv(raw_dir / config.MATCHES_RAW.name, config.MATCHES_RAW_COLUMNS, report)
    players_raw = read_raw_csv(raw_dir / config.PLAYERS_RAW.name, config.PLAYERS_RAW_COLUMNS, report)
    photos_raw = read_raw_csv(raw_dir / config.PHOTOS_RAW.name, config.PHOTOS_RAW_COLUMNS, report)
    report.raise_if_errors()

    matches_clean = clean_matches(matches_raw, report)
    players_clean = clean_players(players_raw, report)
    report.raise_if_errors()

    tables = {
        "dim_competition": model.build_dim_competition(),
        "dim_season": model.build_dim_season(),
        "dim_date": model.build_dim_date(),
        "dim_player": model.build_dim_player(players_clean, report),
        "dim_player_photo": model.build_dim_player_photo(photos_raw, players_clean, report),
        "fact_matches": model.build_fact_matches(matches_clean),
        "fact_player_season": model.build_fact_player_season(players_clean, report),
    }
    tables["fact_team_season"] = model.build_fact_team_season(
        tables["fact_matches"], tables["fact_player_season"], report
    )
    report.raise_if_errors()

    model.check_team_season_reconciles(tables["fact_matches"], tables["fact_team_season"], report)
    model.check_referential_integrity(
        tables["fact_matches"],
        tables["fact_player_season"],
        tables["dim_player"],
        tables["dim_competition"],
        tables["dim_season"],
        report,
    )
    model.check_match_date_coverage(tables["fact_matches"], tables["dim_date"], report)
    report.raise_if_errors()

    result = PipelineResult(tables=tables, report=report)
    if write:
        result.written = write_tables(tables, out_dir)
    return result
