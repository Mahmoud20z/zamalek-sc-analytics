"""Raw file readers and the cleaning layer.

The raw extracts keep the sources' own formatting: ``dd/mm/yyyy`` dates,
``"2-1"`` score strings, competition names spelled differently from season to
season, Transfermarkt's dot thousands separator (``1.234``) and ``-`` for an
empty cell. This module turns all of that into typed columns and records every
problem it meets in a :class:`~pipeline.validation.ValidationReport`.

Nothing here decides what the model looks like; that is :mod:`pipeline.model`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from . import config
from .validation import ValidationReport

DATE_FORMAT = "%d/%m/%Y"
SCORE_RE = re.compile(r"^(\d{1,2})\s*-\s*(\d{1,2})$")
PENS_RE = re.compile(r"^(\d{1,2})\s*-\s*(\d{1,2})\s*pens?$", re.IGNORECASE)
SOURCE_INT_RE = re.compile(r"^-?\d{1,3}(\.\d{3})*$|^-?\d+$")
SEASON_RE = re.compile(r"^\d{4}-\d{2}$")
ROUND_PREFIX_RE = re.compile(r"^round\s+", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")

EMPTY_CELLS = {"", "-", "--", "n/a", "N/A", "nan", "None"}


# --------------------------------------------------------------------------- #
# Small parsers
# --------------------------------------------------------------------------- #


def normalise_text(value: str, report: ValidationReport, column: str, location: str) -> str:
    """Strip and collapse whitespace, noting when a value actually changed."""
    original = value
    cleaned = WHITESPACE_RE.sub(" ", value).strip()
    if cleaned != original:
        report.warn(
            "text.whitespace",
            f"{column} {original!r} stored as {cleaned!r}",
            location,
        )
    return cleaned


def parse_date(value: str, report: ValidationReport, location: str) -> date | None:
    value = value.strip()
    try:
        return datetime.strptime(value, DATE_FORMAT).date()
    except ValueError:
        report.error(
            "date.unparseable",
            f"expected dd/mm/yyyy, got {value!r}",
            location,
        )
        return None


def parse_score(value: str, report: ValidationReport, location: str) -> tuple[int, int] | None:
    match = SCORE_RE.match(value.strip())
    if not match:
        report.error(
            "score.unparseable",
            f"expected a 'for-against' score such as '2-1', got {value!r}",
            location,
        )
        return None
    return int(match.group(1)), int(match.group(2))


def parse_source_int(
    value: str, report: ValidationReport, column: str, location: str
) -> int | None:
    """Parse an integer written the way the source writes it, or an empty cell."""
    text = value.strip()
    if text in EMPTY_CELLS:
        return None
    if not SOURCE_INT_RE.match(text):
        report.error(
            "number.unparseable",
            f"{column} expected an integer (dots allowed as thousands separators), got {value!r}",
            location,
        )
        return None
    return int(text.replace(".", ""))


def parse_season(value: str, report: ValidationReport, location: str) -> str | None:
    text = value.strip()
    if not SEASON_RE.match(text):
        report.error("season.unparseable", f"expected a '2024-25' style label, got {value!r}", location)
        return None
    if text not in config.SEASON_IDS:
        report.error(
            "season.unknown",
            f"{text!r} is not one of the seasons the project covers ({', '.join(config.SEASON_IDS)})",
            location,
        )
        return None
    return text


def parse_competition(
    value: str, report: ValidationReport, location: str
) -> config.Competition | None:
    text = WHITESPACE_RE.sub(" ", value).strip()
    name = config.COMPETITION_ALIASES.get(text)
    if name is None:
        report.error(
            "competition.unknown",
            f"no alias maps {value!r} to a known competition; add it to config.COMPETITION_ALIASES",
            location,
        )
        return None
    return config.COMPETITION_BY_NAME[name]


@dataclass(frozen=True)
class MatchNotes:
    """What the free-text ``notes`` cell says about how a result was decided."""

    decided_by: str = "regulation"
    pens_for: int | None = None
    pens_against: int | None = None
    awarded: bool = False


def parse_notes(value: str, report: ValidationReport, location: str) -> MatchNotes:
    """Parse the notes cell, which may hold a shootout score, 'a.e.t.' and 'awarded'."""
    text = WHITESPACE_RE.sub(" ", value).strip()
    if not text:
        return MatchNotes()

    decided_by = "regulation"
    pens_for = pens_against = None
    awarded = False
    extra_time = False

    for raw_token in text.split(","):
        token = raw_token.strip()
        if not token:
            continue
        lowered = token.lower()
        if lowered in {"a.e.t.", "aet", "after extra time"}:
            extra_time = True
        elif lowered == "awarded":
            awarded = True
        elif PENS_RE.match(token):
            match = PENS_RE.match(token)
            assert match is not None
            pens_for, pens_against = int(match.group(1)), int(match.group(2))
        else:
            report.error("notes.unknown", f"unrecognised note {token!r}", location)

    if pens_for is not None:
        decided_by = "penalties"
        if pens_for == pens_against:
            report.error(
                "notes.shootout-draw",
                f"a shootout cannot end level ({pens_for}-{pens_against})",
                location,
            )
        if awarded:
            report.error(
                "notes.awarded-with-shootout",
                "a result cannot be both awarded and decided on penalties",
                location,
            )
        if extra_time:
            report.warn(
                "notes.shootout-after-extra-time",
                "shootout recorded together with a.e.t.; the shootout takes precedence",
                location,
            )
    elif extra_time:
        decided_by = "extra_time"

    return MatchNotes(
        decided_by=decided_by,
        pens_for=pens_for,
        pens_against=pens_against,
        awarded=awarded,
    )


def result_from_score(goals_for: int, goals_against: int) -> str:
    """W/D/L from the regulation score. Shootouts are not part of the result."""
    if goals_for > goals_against:
        return "W"
    if goals_for < goals_against:
        return "L"
    return "D"


# --------------------------------------------------------------------------- #
# Readers
# --------------------------------------------------------------------------- #


def read_raw_csv(path: Path, required_columns: list[str], report: ValidationReport) -> pd.DataFrame:
    """Read a raw file as text, checking the header before anything else."""
    if not path.exists():
        report.error("file.missing", f"{path} does not exist", str(path))
        return pd.DataFrame(columns=required_columns)

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")
    frame.columns = [c.strip() for c in frame.columns]

    missing = [c for c in required_columns if c not in frame.columns]
    if missing:
        report.error(
            "file.columns",
            f"{path.name} is missing column(s): {', '.join(missing)}",
            str(path),
        )
    extra = [c for c in frame.columns if c not in required_columns]
    if extra:
        report.warn(
            "file.extra-columns",
            f"{path.name} has column(s) the pipeline does not use: {', '.join(extra)}",
            str(path),
        )
    if frame.empty:
        report.error("file.empty", f"{path.name} has no rows", str(path))
    return frame


# --------------------------------------------------------------------------- #
# Matches
# --------------------------------------------------------------------------- #


def clean_matches(frame: pd.DataFrame, report: ValidationReport) -> pd.DataFrame:
    """Raw match rows -> typed rows, one per match."""
    rows: list[dict[str, object]] = []
    seen: dict[str, int] = {}

    for position, record in enumerate(frame.to_dict("records"), start=2):
        match_no = str(record.get("match_no", "")).strip()
        location = match_no or f"row {position}"

        if not match_no:
            report.error("matches.match_no", "match_no is empty", f"row {position}")
            continue
        if match_no in seen:
            report.error(
                "matches.duplicate",
                f"match_no {match_no} appears more than once",
                location,
            )
            continue
        seen[match_no] = position

        match_date = parse_date(str(record["date"]), report, location)
        season_id = parse_season(str(record["season"]), report, location)
        competition = parse_competition(str(record["competition"]), report, location)
        venue = normalise_text(str(record["home_away"]), report, "home_away", location)
        opponent = normalise_text(str(record["opponent"]), report, "opponent", location)
        notes = parse_notes(str(record["notes"]), report, location)
        score = parse_score(str(record["score"]), report, location)
        stage = normalise_text(str(record["round"]), report, "round", location)

        if venue not in {"H", "A"}:
            report.error("matches.venue", f"home_away must be H or A, got {venue!r}", location)
        if not opponent:
            report.error("matches.opponent", "opponent is empty", location)
        if not stage:
            report.error("matches.round", "round is empty", location)

        if competition is not None:
            stage = ROUND_PREFIX_RE.sub("", stage) if competition.awards_league_points else stage
            if not stage:
                report.error("matches.round", "round is empty after cleaning", location)
            if competition.awards_league_points and not stage.isdigit():
                report.error(
                    "matches.round",
                    f"league rounds must be numbers, got {stage!r}",
                    location,
                )

        if match_date is not None and season_id is not None:
            start, end = config.season_bounds(season_id)
            delta = max((start - match_date).days, (match_date - end).days)
            if delta > config.SEASON_WINDOW_TOLERANCE_DAYS:
                report.error(
                    "matches.season-window",
                    f"{match_date.isoformat()} is {delta} days outside season {season_id}; "
                    "the season label looks wrong",
                    location,
                )
            elif delta > 0:
                report.warn(
                    "matches.delayed-fixture",
                    f"{match_date.isoformat()} played {delta} day(s) outside the nominal "
                    f"window of season {season_id}",
                    location,
                )

        if score is None or competition is None or match_date is None or season_id is None:
            continue

        goals_for, goals_against = score
        result = result_from_score(goals_for, goals_against)
        points = None
        if competition.awards_league_points:
            points = {"W": 3, "D": 1, "L": 0}[result]

        rows.append(
            {
                "match_id": match_no,
                "date_key": pd.Timestamp(match_date),
                "season_id": season_id,
                "competition_id": competition.competition_id,
                "stage": stage,
                "venue": venue,
                "opponent": opponent,
                "goals_for": goals_for,
                "goals_against": goals_against,
                "result": result,
                "points": points,
                "decided_by": notes.decided_by,
                "pens_for": notes.pens_for,
                "pens_against": notes.pens_against,
                "match_type": "awarded" if notes.awarded else "played",
            }
        )
        report.count("matches.row-clean", 1)

    frame_out = pd.DataFrame(rows)
    if frame_out.empty:
        return frame_out

    numbers = frame_out["match_id"].str.extract(r"^[A-Za-z]+(\d+)$")[0]
    if numbers.notna().all():
        ordered = numbers.astype(int).is_monotonic_increasing
        if not ordered:
            report.warn(
                "matches.order",
                "match_no is not in ascending numeric order; rows are sorted by it anyway",
            )
        expected = list(range(1, len(frame_out) + 1))
        if [int(n) for n in numbers] != expected:
            report.warn(
                "matches.sequence",
                "match_no has gaps or repeats after cleaning; the ids are still unique",
            )

    frame_out = frame_out.sort_values("match_id").reset_index(drop=True)
    frame_out["goals_for"] = frame_out["goals_for"].astype("Int64")
    frame_out["goals_against"] = frame_out["goals_against"].astype("Int64")
    frame_out["competition_id"] = frame_out["competition_id"].astype("Int64")
    frame_out["points"] = frame_out["points"].astype("Int64")
    frame_out["pens_for"] = frame_out["pens_for"].astype("Int64")
    frame_out["pens_against"] = frame_out["pens_against"].astype("Int64")
    return frame_out


# --------------------------------------------------------------------------- #
# Player seasons
# --------------------------------------------------------------------------- #


def clean_players(frame: pd.DataFrame, report: ValidationReport) -> pd.DataFrame:
    """Raw player-season rows -> typed rows, one per player, season and competition."""
    rows: list[dict[str, object]] = []
    seen: set[tuple[str, int, str]] = set()

    for position, record in enumerate(frame.to_dict("records"), start=2):
        player_id = str(record.get("player_id", "")).strip()
        location = f"{player_id or 'row ' + str(position)}"

        season_id = parse_season(str(record["season"]), report, location)
        competition = parse_competition(str(record["competition"]), report, location)
        player_name = normalise_text(str(record["player"]), report, "player", location)
        position_name = normalise_text(str(record["position"]), report, "position", location)
        nationality = normalise_text(str(record["nationality"]), report, "nationality", location)
        advanced_source = normalise_text(
            str(record["advanced_source"]), report, "advanced_source", location
        )

        if not player_id:
            report.error("players.player_id", "player_id is empty", f"row {position}")
            continue
        if not player_name:
            report.error("players.player", "player name is empty", location)
        if not position_name:
            report.error("players.position", "position is empty", location)

        values: dict[str, int | None] = {}
        for column in config.PLAYER_COUNT_COLUMNS:
            values[column] = parse_source_int(str(record[column]), report, column, location)

        if season_id is None or competition is None:
            continue

        key = (season_id, competition.competition_id, player_id)
        if key in seen:
            report.error(
                "players.duplicate",
                f"{player_id} appears twice for {season_id} / {competition.competition_name}",
                location,
            )
            continue
        seen.add(key)

        appearances = values["appearances"]
        in_squad = values["in_squad"]
        subs_on = values["subs_on"]

        if appearances is None:
            report.error("players.appearances", "appearances is empty", location)
        if in_squad is not None and appearances is not None and in_squad < appearances:
            report.error(
                "players.in-squad",
                f"in_squad ({in_squad}) is smaller than appearances ({appearances})",
                location,
            )
        if subs_on is not None and appearances is not None and subs_on > appearances:
            report.error(
                "players.subs-on",
                f"subs_on ({subs_on}) exceeds appearances ({appearances})",
                location,
            )

        advanced_values = {c: values[c] for c in config.ADVANCED_COLUMNS}
        filled = [c for c, v in advanced_values.items() if v is not None]
        if filled and len(filled) != len(config.ADVANCED_COLUMNS):
            empty = sorted(set(config.ADVANCED_COLUMNS) - set(filled))
            report.error(
                "players.advanced-partial",
                f"advanced block is half filled; missing {', '.join(empty)}",
                location,
            )
        for column in config.ADVANCED_EMPTY_COLUMNS:
            if values[column] is not None:
                report.warn(
                    "players.expected-empty",
                    f"{column} was expected to be empty but holds {values[column]}",
                    location,
                )
        if filled and not advanced_source:
            report.error(
                "players.advanced-source",
                "advanced stats are filled but advanced_source is empty",
                location,
            )
        if advanced_source and not filled:
            report.error(
                "players.advanced-source",
                f"advanced_source is {advanced_source!r} but the advanced columns are empty",
                location,
            )

        clean_sheets = values["clean_sheets"]
        if clean_sheets is not None and position_name != "Goalkeeper":
            report.error(
                "players.clean-sheets-position",
                f"clean sheets recorded for a {position_name}; only goalkeepers carry them",
                location,
            )

        row: dict[str, object] = {
            "season_id": season_id,
            "competition_id": competition.competition_id,
            "player_id": player_id,
            "player_name": player_name,
            "position": position_name,
            "nationality": nationality,
            "squad_appearances": values["in_squad"],
            "appearances": appearances,
            "minutes": values["minutes"],
            "goals": values["goals"],
            "assists": values["assists"],
            "yellow_cards": values["yellow_cards"],
            "second_yellow_cards": values["second_yellow_cards"],
            "red_cards": values["red_cards"],
            "subs_on": subs_on,
            "subs_off": values["subs_off"],
        }
        row.update(advanced_values)
        for column in config.ADVANCED_EMPTY_COLUMNS:
            row[column] = values[column]
        row["clean_sheets"] = clean_sheets
        row["advanced_source"] = advanced_source
        rows.append(row)
        report.count("players.row-clean", 1)

    frame_out = pd.DataFrame(rows)
    if frame_out.empty:
        return frame_out

    for column in config.PLAYER_COUNT_COLUMNS + ["squad_appearances"]:
        if column in frame_out.columns:
            frame_out[column] = frame_out[column].astype("Int64")
    frame_out["competition_id"] = frame_out["competition_id"].astype("Int64")
    frame_out = frame_out.sort_values(
        ["season_id", "competition_id", "player_id"], kind="mergesort"
    ).reset_index(drop=True)

    covered = int(frame_out["advanced_source"].ne("").sum())
    report.note(
        "advanced-coverage",
        f"{covered} of {len(frame_out)} player-season rows carry advanced stats "
        f"({covered / len(frame_out):.1%})",
    )
    for column in config.CONSTANT_ZERO_COLUMNS:
        values = frame_out[column].dropna()
        if not values.empty and (values == 0).all():
            report.note(
                "constant-column",
                f"{column} is 0 on every covered row; the report does not use it",
            )
    keepers = int(frame_out["clean_sheets"].notna().sum())
    report.note(
        "clean-sheet-coverage",
        f"per-keeper clean sheets are recorded on {keepers} of {len(frame_out)} rows "
        "(goalkeepers only, and only from 2022-23 on); the team figure comes from the "
        "match log instead",
    )
    return frame_out
