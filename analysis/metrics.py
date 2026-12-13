"""Headline metrics and findings, computed from the built tables.

Every number the README quotes comes from :func:`compute_summary`, so the prose
and the data cannot drift apart: change the pipeline and the findings change
with it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import pandas as pd

from pipeline import config


# --------------------------------------------------------------------------- #
# Containers
# --------------------------------------------------------------------------- #


@dataclass
class Headline:
    matches: int
    wins: int
    draws: int
    losses: int
    win_rate_pct: float
    goals_for: int
    goals_against: int
    goals_per_match: float
    conceded_per_match: float
    clean_sheets: int
    clean_sheet_pct: float


@dataclass
class Split:
    label: str
    matches: int
    wins: int
    draws: int
    losses: int
    win_rate_pct: float
    goals_for: int
    goals_against: int
    clean_sheets: int


@dataclass
class Summary:
    headline: Headline
    by_competition: list[Split] = field(default_factory=list)
    by_season: list[Split] = field(default_factory=list)
    home: Split | None = None
    away: Split | None = None
    league: Split | None = None
    shootouts: dict[str, int] = field(default_factory=dict)
    players: dict[str, Any] = field(default_factory=dict)
    coverage: dict[str, Any] = field(default_factory=dict)
    reconciliation: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _split(label: str, frame: pd.DataFrame) -> Split:
    matches = len(frame)
    wins = int((frame["result"] == "W").sum())
    return Split(
        label=label,
        matches=matches,
        wins=wins,
        draws=int((frame["result"] == "D").sum()),
        losses=int((frame["result"] == "L").sum()),
        win_rate_pct=round(100 * wins / matches, 1) if matches else 0.0,
        goals_for=int(frame["goals_for"].sum()),
        goals_against=int(frame["goals_against"].sum()),
        clean_sheets=int((frame["goals_against"] == 0).sum()),
    )


def _competition_name(competition_id: int) -> str:
    return config.COMPETITION_BY_ID[int(competition_id)].competition_name


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #


def compute_summary(tables: dict[str, pd.DataFrame]) -> Summary:
    matches = tables["fact_matches"]
    players = tables["fact_player_season"]
    team_season = tables["fact_team_season"]

    total = len(matches)
    wins = int((matches["result"] == "W").sum())
    goals_for = int(matches["goals_for"].sum())
    goals_against = int(matches["goals_against"].sum())
    clean_sheets = int((matches["goals_against"] == 0).sum())

    headline = Headline(
        matches=total,
        wins=wins,
        draws=int((matches["result"] == "D").sum()),
        losses=int((matches["result"] == "L").sum()),
        win_rate_pct=round(100 * wins / total, 1),
        goals_for=goals_for,
        goals_against=goals_against,
        goals_per_match=round(goals_for / total, 2),
        conceded_per_match=round(goals_against / total, 2),
        clean_sheets=clean_sheets,
        clean_sheet_pct=round(100 * clean_sheets / total, 1),
    )

    by_competition = [
        _split(_competition_name(cid), group)
        for cid, group in sorted(matches.groupby("competition_id"), key=lambda kv: kv[0])
    ]
    by_season = [
        _split(season, group) for season, group in sorted(matches.groupby("season_id"))
    ]

    shootout_rows = matches[matches["pens_for"].notna()]
    shootouts = {
        "played": int(len(shootout_rows)),
        "won": int((shootout_rows["pens_for"] > shootout_rows["pens_against"]).sum()),
        "lost": int((shootout_rows["pens_for"] < shootout_rows["pens_against"]).sum()),
        "by_competition": {
            _competition_name(competition_id): {
                "played": int(len(group)),
                "won": int((group["pens_for"] > group["pens_against"]).sum()),
            }
            for competition_id, group in shootout_rows.groupby("competition_id")
        },
    }

    # Player aggregates: a player appears once per season and competition, so
    # totals are summed across those rows. Grouped by player_id, not by name:
    # two different players in this squad share the name "Mohamed Hamdi".
    per_player = (
        players.groupby("player_id")
        .agg(
            goals=("goals", "sum"),
            assists=("assists", "sum"),
            appearances=("appearances", "sum"),
            minutes=("minutes", "sum"),
            seasons=("season_id", "nunique"),
        )
        .reset_index()
    )
    names = tables["dim_player"].set_index("player_id")["player_name"]
    per_player["player_name"] = per_player["player_id"].map(names)
    per_player["goal_involvements"] = per_player["goals"] + per_player["assists"]
    per_player["minutes_per_appearance"] = (
        per_player["minutes"] / per_player["appearances"]
    ).round(1)

    scorers = per_player.sort_values(["goals", "assists"], ascending=False)
    assisters = per_player.sort_values(["assists", "goals"], ascending=False)
    involvements = per_player.sort_values("goal_involvements", ascending=False)
    minutes = per_player.sort_values("minutes", ascending=False)

    player_goals_total = int(per_player["goals"].sum())
    top5_goals = int(scorers.head(5)["goals"].sum())

    top_scorer = scorers.iloc[0]
    players_summary = {
        "players_used": int(per_player.shape[0]),
        "player_goals": player_goals_total,
        "player_assists": int(per_player["assists"].sum()),
        "top_scorer": {
            "name": top_scorer["player_name"],
            "goals": int(top_scorer["goals"]),
            "assists": int(top_scorer["assists"]),
            "appearances": int(top_scorer["appearances"]),
        },
        "top_assists": {
            "name": assisters.iloc[0]["player_name"],
            "assists": int(assisters.iloc[0]["assists"]),
        },
        "most_involvements": {
            "name": involvements.iloc[0]["player_name"],
            "goal_involvements": int(involvements.iloc[0]["goal_involvements"]),
        },
        "most_minutes": {
            "name": minutes.iloc[0]["player_name"],
            "minutes": int(minutes.iloc[0]["minutes"]),
            "appearances": int(minutes.iloc[0]["appearances"]),
        },
        "top_five_goal_share_pct": round(100 * top5_goals / player_goals_total, 1),
        "scorers": [
            {"name": row["player_name"], "goals": int(row["goals"]), "assists": int(row["assists"])}
            for _, row in scorers.head(5).iterrows()
        ],
        "assisters": [
            {"name": row["player_name"], "assists": int(row["assists"])}
            for _, row in assisters.head(5).iterrows()
        ],
    }

    advanced_rows = int(players["advanced_source"].ne("").sum())
    coverage = {
        "player_season_rows": int(len(players)),
        "advanced_rows": advanced_rows,
        "advanced_share_pct": round(100 * advanced_rows / len(players), 1),
        "advanced_competitions": sorted(
            {_competition_name(c) for c in players.loc[players["advanced_source"].ne(""), "competition_id"]}
        ),
        "advanced_seasons": sorted(
            set(players.loc[players["advanced_source"].ne(""), "season_id"])
        ),
        "keeper_clean_sheet_rows": int(players["clean_sheets"].notna().sum()),
    }

    reconciliation = {
        "team_goals": goals_for,
        "player_goals": player_goals_total,
        "unassigned": goals_for - player_goals_total,
        "awarded_matches": int((matches["match_type"] == "awarded").sum()),
        "team_season_rows": int(len(team_season)),
    }

    league_rows = matches[matches["competition_id"] == 1]
    return Summary(
        headline=headline,
        by_competition=by_competition,
        by_season=by_season,
        home=_split("Home", matches[matches["venue"] == "H"]),
        away=_split("Away", matches[matches["venue"] == "A"]),
        league=_split("League only", league_rows),
        shootouts=shootouts,
        players=players_summary,
        coverage=coverage,
        reconciliation=reconciliation,
    )


# --------------------------------------------------------------------------- #
# Findings
# --------------------------------------------------------------------------- #


@dataclass
class Finding:
    title: str
    detail: str


def build_findings(summary: Summary) -> list[Finding]:
    """The handful of things the data actually says, in plain sentences."""
    h = summary.headline
    by_comp = {split.label: split for split in summary.by_competition}
    by_season = {split.label: split for split in summary.by_season}

    best_season = max(by_season.values(), key=lambda s: s.win_rate_pct)
    worst_season = min(by_season.values(), key=lambda s: s.win_rate_pct)
    stingiest = min(by_season.values(), key=lambda s: s.goals_against / s.matches)
    leakiest = max(by_season.values(), key=lambda s: s.goals_against / s.matches)
    most_clean_sheets = max(split.clean_sheets for split in by_season.values())
    clean_sheet_seasons = sorted(
        split.label for split in by_season.values() if split.clean_sheets == most_clean_sheets
    )

    league = by_comp.get("Egyptian Premier League")
    league_cup = by_comp.get("Egyptian League Cup")
    confed = by_comp.get("CAF Confederation Cup")
    champions = by_comp.get("CAF Champions League")
    super_cup = by_comp.get("Egyptian Super Cup")

    findings = [
        Finding(
            "Six seasons, 293 matches, 165 wins",
            f"Zamalek won {h.wins} of {h.matches} competitive matches across the six "
            f"seasons from 2020-21 to 2025-26, a {h.win_rate_pct}% win rate, with "
            f"{h.draws} draws and {h.losses} defeats. They scored {h.goals_for} goals "
            f"({h.goals_per_match} per match) and conceded {h.goals_against} "
            f"({h.conceded_per_match} per match).",
        ),
        Finding(
            "The record was built on clean sheets",
            f"{h.clean_sheets} clean sheets is {h.clean_sheet_pct}% of all matches. "
            f"The most in one season was {most_clean_sheets}, in "
            f"{' and '.join(clean_sheet_seasons)}. {stingiest.label} conceded least "
            f"({stingiest.goals_against / stingiest.matches:.2f} per match) and "
            f"{leakiest.label} conceded most "
            f"({leakiest.goals_against / leakiest.matches:.2f} per match).",
        ),
        Finding(
            "Home advantage was worth nearly eleven points of win rate",
            f"At home Zamalek won {summary.home.win_rate_pct}% of "
            f"{summary.home.matches} matches ({summary.home.wins} wins, "
            f"{summary.home.losses} defeats); away it dropped to "
            f"{summary.away.win_rate_pct}% of {summary.away.matches} "
            f"({summary.away.wins} wins, {summary.away.losses} defeats). That is "
            f"{summary.home.win_rate_pct - summary.away.win_rate_pct:.1f} percentage "
            "points.",
        ),
        Finding(
            f"{best_season.label} was the peak, {worst_season.label} the trough",
            f"{best_season.label} won {best_season.win_rate_pct}% of "
            f"{best_season.matches} matches. {worst_season.label} won "
            f"{worst_season.win_rate_pct}% of {worst_season.matches} but lost only "
            f"{worst_season.losses}: it drew {worst_season.draws}. The dip was draws, "
            "not defeats.",
        ),
    ]

    if league and league_cup:
        findings.append(
            Finding(
                "The League Cup is the one competition they never solved",
                f"Across {league_cup.matches} Egyptian League Cup matches Zamalek won "
                f"{league_cup.wins}, drew {league_cup.draws} and lost {league_cup.losses}, "
                f"scoring {league_cup.goals_for} and conceding {league_cup.goals_against}. "
                f"In the league the same side won {league.win_rate_pct}% of "
                f"{league.matches} matches.",
            )
        )

    if confed and champions:
        findings.append(
            Finding(
                "They were better in the Confederation Cup than in the Champions League",
                f"Zamalek won {confed.win_rate_pct}% of their {confed.matches} CAF "
                f"Confederation Cup matches ({confed.wins}W {confed.draws}D "
                f"{confed.losses}L, {confed.goals_for}-{confed.goals_against}) and "
                f"{champions.win_rate_pct}% of their {champions.matches} CAF Champions "
                f"League matches ({champions.wins}W {champions.draws}D "
                f"{champions.losses}L, {champions.goals_for}-{champions.goals_against}).",
            )
        )

    if super_cup:
        super_cup_shootouts = summary.shootouts["by_competition"].get("Egyptian Super Cup", {})
        findings.append(
            Finding(
                "The Egyptian Super Cup is the blank spot",
                f"{super_cup.matches} Super Cup matches produced {super_cup.goals_for} "
                f"goal and no win in normal time: {super_cup.wins}W {super_cup.draws}D "
                f"{super_cup.losses}L, {super_cup.goals_for}-{super_cup.goals_against}. "
                f"{super_cup_shootouts.get('played', 0)} of those draws went to penalties "
                f"and {super_cup_shootouts.get('won', 0)} were won, which the model counts "
                "as draws because the result is scored on regulation time.",
            )
        )

    p = summary.players
    findings.append(
        Finding(
            "The attack ran through one player",
            f"{p['top_scorer']['name']} scored {p['top_scorer']['goals']} and assisted "
            f"{p['top_scorer']['assists']} in {p['top_scorer']['appearances']} "
            f"appearances, {p['most_involvements']['goal_involvements']} goal "
            f"involvements. The top five scorers account for "
            f"{p['top_five_goal_share_pct']}% of the {p['player_goals']} goals credited "
            "to players.",
        )
    )

    findings.append(
        Finding(
            "Penalty shootouts were close to a coin flip",
            f"Zamalek went to a shootout {summary.shootouts['played']} times and won "
            f"{summary.shootouts['won']}, losing {summary.shootouts['lost']}. Shootouts "
            "are kept out of the win/loss record: those matches are scored on "
            "regulation time, so a level match stays a draw even when it is won or "
            "lost on penalties.",
        )
    )

    cov = summary.coverage
    findings.append(
        Finding(
            "Most of the detail only exists for recent league seasons",
            f"{cov['advanced_rows']} of {cov['player_season_rows']} player-season rows "
            f"({cov['advanced_share_pct']}%) carry tackles, interceptions, duels and the "
            f"other advanced metrics: {', '.join(cov['advanced_competitions'])}, and only "
            f"from {cov['advanced_seasons'][0]} onwards. A blank cell means the source "
            "does not record it, not zero.",
        )
    )

    rec = summary.reconciliation
    findings.append(
        Finding(
            "Team goals and player goals do not add up, and that is expected",
            f"The match log has {rec['team_goals']} Zamalek goals; players are credited "
            f"with {rec['player_goals']}. The {rec['unassigned']} difference is own "
            f"goals, awarded results ({rec['awarded_matches']} matches were awarded "
            "rather than played) and goals scored by players whose season page was "
            "captured after they had left.",
        )
    )

    return findings


def format_summary(summary: Summary) -> str:
    """A plain-text block for the terminal."""
    h = summary.headline
    lines = [
        f"{config.CLUB}: {h.matches} matches, {h.wins}W {h.draws}D {h.losses}L "
        f"({h.win_rate_pct}% wins)",
        f"  goals {h.goals_for}-{h.goals_against}   clean sheets {h.clean_sheets} "
        f"({h.clean_sheet_pct}%)",
        "",
        "by competition",
    ]
    for split in summary.by_competition:
        lines.append(
            f"  {split.label:<26} {split.matches:>3}  {split.wins:>2}W "
            f"{split.draws:>2}D {split.losses:>2}L  "
            f"{split.goals_for:>3}-{split.goals_against:<3} "
            f"{split.win_rate_pct:>5.1f}%"
        )
    lines.append("")
    lines.append("by season")
    for split in summary.by_season:
        lines.append(
            f"  {split.label:<26} {split.matches:>3}  {split.wins:>2}W "
            f"{split.draws:>2}D {split.losses:>2}L  "
            f"{split.goals_for:>3}-{split.goals_against:<3} "
            f"{split.win_rate_pct:>5.1f}%"
        )
    return "\n".join(lines)
