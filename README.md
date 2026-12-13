# Zamalek SC, six seasons in data

A data engineering and analysis project on Zamalek SC's last six seasons
(2020-21 to 2025-26), built from public match and player data, ending in a
nine-page Power BI report.

The point of the repo is not the dashboard on its own. It is the pipeline
behind it: raw extracts in, validated star schema out, a written set of
findings, and a Power BI model that imports exactly what the pipeline built.

![Overview page of the Power BI report](docs/images/dashboard_overview.png)

> The image above is generated from the report definition and the pipeline
> tables by `python -m analysis.render_report` (Power BI Desktop cannot run
> headless). The real thing is `report/Zamalek.pbip`.

## Headline numbers

| | |
| --- | --- |
| Matches | **293** |
| Wins / draws / losses | **165 / 72 / 56** |
| Win rate | **56.3%** |
| Goals for / against | **459 / 256** |
| Clean sheets | **125** (42.7% of matches) |

Every one of those numbers is produced by the pipeline and asserted by the test
suite. None of them are typed into a visual by hand.

## What is in here

```
.
├── pipeline/               raw data -> star schema, with validation
│   ├── config.py           seasons, competitions, aliases, raw file contracts
│   ├── cleaning.py         parsers and row-level cleaning
│   ├── model.py            dimensions, facts, team-season aggregation
│   ├── validation.py       error/warning collection and reporting
│   └── pipeline.py         the run: read, clean, build, check, write
├── analysis/               numbers and findings on top of the tables
│   ├── metrics.py          headline metrics + the written findings
│   ├── measures.py         Python versions of the report's DAX measures
│   ├── report_model.py     reads the PBIP page/visual definition
│   └── render_report.py    draws report pages to PNG
├── data/
│   ├── raw/                the archived source extracts (committed)
│   └── processed/          the tables the pipeline builds (generated)
├── report/                 the Power BI project, opens in Desktop
├── tests/                  unit, end-to-end and model-parity tests
├── docs/images/            rendered report pages
└── reports/                summary.json and findings.md (generated)
```

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m pipeline                 # clean + build + validate -> data/processed
python -m analysis                 # metrics + findings -> reports/
python -m analysis.render_report --all   # page previews -> docs/images
```

Optional, to run the tests:

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Everything runs from the repository root with no configuration, no database and
no network access. `data/raw` is committed, so the pipeline is reproducible from
a fresh clone.

## Architecture

```mermaid
flowchart LR
    A["data/raw<br/>matches, player seasons, photos"] --> B["pipeline/cleaning.py<br/>parse dates, scores, notes<br/>map competition aliases<br/>type every column"]
    B -->|"errors stop the run"| C["pipeline/validation.py<br/>errors vs warnings"]
    B --> D["pipeline/model.py<br/>5 dimensions, 3 facts<br/>derived columns, reconciliation"]
    D --> E["data/processed/*.csv<br/>8 tables"]
    D --> F["analysis/metrics.py<br/>headline metrics + findings"]
    E --> G["report/Zamalek.pbip<br/>semantic model + 9 pages"]
    F --> H["reports/summary.json<br/>reports/findings.md"]
    G --> I["analysis/render_report.py<br/>page previews"]
```

The report carries its own copy of the data (the tables are embedded in the
semantic model), so it opens and renders with no refresh and no file paths. The
pipeline output is kept byte-identical to what is in the model, and
`tests/test_golden.py` proves it.

## The pipeline

**Reading.** The raw files are read as text with no type inference, so nothing
is silently coerced. The header is checked before any row is parsed: a missing
column stops the run immediately.

**Cleaning.** The extracts keep the sources' own formatting, so the cleaning
layer does real work:

| Problem in the raw data | What the pipeline does |
| --- | --- |
| `12/12/2020` | parsed as a date, `dd/mm/yyyy` only; anything else is an error |
| `2-0` | split into goals for/against; the result is derived from it, never stored twice |
| `8-7 pens`, `a.e.t.`, `awarded` in one free-text notes cell | split into `decided_by`, `pens_for`, `pens_against`, `match_type` |
| `Premier League`, `Egyptian Premier League`, `EPL` | mapped through one alias table; an unknown spelling is an error, not a silent drop |
| `Round 5` on league matches, `Semi-Finals` on cups | league rounds become numbers, cup rounds stay text |
| `1.234` minutes | read as 1234 (the source uses dots as thousands separators) |
| `-` in a numeric cell | `NULL`, not `0` - the difference matters for the advanced stats |
| `"Smouha "`, `"  Zizo "` | whitespace trimmed and counted in the run report |

**Validation.** Errors stop the run and are all reported together, not one at a
time. Warnings are counted and printed. Examples of each:

- error: a score that will not parse, an unknown competition, a duplicate
  `match_no`, a match dated four years outside its season, a shootout that ends
  level, a half-filled advanced-stat block, clean sheets recorded for an
  outfield player, more substitute appearances than appearances.
- warning: a fixture played outside its season's nominal window (28 of them -
  Egyptian seasons overrun into August and cup ties get played a year late), a
  value that needed whitespace trimming, a column that is always zero.

**Model.** Dimensions and facts are built from the cleaned frames. Derived
columns are explicit: `starts_derived` is appearances minus substitutions on;
`points` exists only for league matches; `clean_sheets` in the team fact is
counted from the match log rather than from the per-keeper column, which only
exists for nine rows. `fact_team_season` is an aggregation of `fact_matches`,
and the run re-derives it and compares the two as a check.

**Determinism.** Two runs produce identical tables and identical CSVs; a test
asserts it.

## Data dictionary

### `fact_matches` - one row per competitive match (293)

| Column | Type | Notes |
| --- | --- | --- |
| `match_id` | text | `M001` to `M293`, in date order |
| `date_key` | date | joins to `dim_date` |
| `season_id` | text | joins to `dim_season`; the competition edition, not the calendar year |
| `competition_id` | integer | joins to `dim_competition` |
| `stage` | text | league round number, or the cup round |
| `venue` | text | `H` or `A` |
| `opponent` | text | |
| `goals_for`, `goals_against` | integer | regulation and extra time; shootout kicks are excluded |
| `result` | text | `W`, `D` or `L`, derived from the score |
| `points` | integer | 3/1/0 for league matches only, blank otherwise |
| `decided_by` | text | `regulation`, `extra_time` or `penalties` |
| `pens_for`, `pens_against` | integer | only on the nine shootouts |
| `match_type` | text | `played` or `awarded` (two matches were awarded) |

### `fact_player_season` - one row per player, season and competition (637)

| Column | Type | Notes |
| --- | --- | --- |
| `season_id`, `competition_id` | | joins to the dimensions |
| `player_id`, `player_name`, `position`, `nationality` | | player identity, kept denormalised for the table visuals |
| `squad_appearances` | integer | matches in the squad, not played |
| `appearances` | integer | matches played |
| `starts_derived` | integer | appearances minus `subs_on` |
| `minutes` | integer | |
| `goals`, `assists` | integer | |
| `yellow_cards`, `second_yellow_cards`, `red_cards` | integer | |
| `subs_on`, `subs_off` | integer | |
| `key_passes`, `tackles`, `interceptions`, `duels_won`, `clearances`, `blocks`, `dribbles_successful`, `offsides`, `big_chances_created` | integer | advanced block: filled for 115 rows, blank elsewhere |
| `chances_created` | integer | in the source schema, never filled by the provider |
| `clean_sheets` | integer | goalkeepers only, 2022-23 onward, nine rows |
| `advanced_source` | text | `Sofascore` where the advanced block is filled |

### `fact_team_season` - one row per season and competition (26)

`matches`, `wins`, `draws`, `losses`, `goals_for`, `goals_against`,
`clean_sheets`, `points`, `penalty_shootouts_won`, `penalty_shootouts_lost`,
`matches_awarded`, `player_goals_sum`, `team_minus_player_goals`. The last two
reconcile the match log against the player table and are explained in the
findings.

### Dimensions

| Table | Rows | Grain |
| --- | --- | --- |
| `dim_competition` | 7 | one row per competition, with short code, type and governing body |
| `dim_season` | 6 | season label plus nominal start and end date |
| `dim_player` | 91 | one row per player, with first and last season |
| `dim_player_photo` | 28 | verified photo URL per player, with its source |
| `dim_date` | 2557 | every calendar day 2020-01-01 to 2026-12-31, with the season it falls in |

## Findings

The full list is written to `reports/findings.md` on every run; this is the
short version.

- **Six seasons, 293 matches, 165 wins.** 56.3% win rate, 72 draws, 56 defeats.
  459 goals scored (1.57 per match), 256 conceded (0.87 per match).
- **The record was built on clean sheets.** 125 of them, 42.7% of all matches.
  The most in one season was 24, in 2021-22 and again in 2025-26. 2020-21
  conceded least (0.64 per match), 2022-23 most (1.16).
- **Home advantage was worth nearly eleven points of win rate.** 61.1% at home
  (99 wins, 25 defeats in 162 matches) against 50.4% away (66 wins, 31 defeats
  in 131). That is 10.7 percentage points.
- **2020-21 was the peak, 2024-25 the trough.** 2020-21 won 68.9% of 45
  matches. 2024-25 won 51.1% of 47 but lost only six: it drew seventeen. The
  dip was draws, not defeats.
- **The League Cup is the one competition they never solved.** 4 wins, 4 draws
  and 8 defeats in 16 Egyptian League Cup matches, 13 scored and 22 conceded,
  against a 59.9% league win rate over 187 matches.
- **Better in the Confederation Cup than in the Champions League.** 59.5% wins
  in 37 Confederation Cup matches (52-21) against 41.7% in 24 Champions League
  matches (32-21).
- **The Egyptian Super Cup is the blank spot.** Five matches, one goal, no win
  in normal time: 0W 3D 2L, 1-5. Three of those draws went to penalties and two
  were won.
- **The attack ran through one player.** Zizo: 66 goals and 53 assists in 160
  appearances, 119 goal involvements. The top five scorers are 48.9% of the 421
  goals credited to players.
- **Penalty shootouts were close to a coin flip.** Nine shootouts, five won.
  They are kept out of the win/loss record: a level match stays a draw even
  when it is decided on penalties.
- **Most of the detail only exists for recent league seasons.** 115 of 637
  player-season rows (18.1%) carry tackles, interceptions, duels and the other
  advanced metrics: Egyptian Premier League only, 2022-23 onward.
- **Team goals and player goals do not add up, and that is expected.** The
  match log has 459 Zamalek goals; players are credited with 421. The 38-goal
  gap is own goals, the two awarded results, and players whose season page was
  captured after they left.

## The Power BI report

`report/Zamalek.pbip` opens in Power BI Desktop (Preview features > Power BI
Project). The tables are embedded in the semantic model, so there is no file
path to point at and no refresh needed. Nine pages: Overview, Season Trend,
Player Performance, Advanced Stats, Season by season, Player detail, Defence,
Attack and a hidden player tooltip page. 59 DAX measures in a hidden measure
table, a star schema with nine relationships, and a custom Zamalek theme.

`report/README_open_first.txt` is the hand-off note written for the original
hand-in; its page list predates the last two pages.

Other pages, rendered the same way:

| | |
| --- | --- |
| ![Season trend](docs/images/dashboard_seasontrend.png) | ![Player performance](docs/images/dashboard_playerperformance.png) |
| ![Defence](docs/images/dashboard_defence.png) | ![Attack](docs/images/dashboard_attack.png) |

## Verification

The numbers in this README are checked three ways.

1. **Clean-room run.** The repository was copied to an empty directory, a fresh
   virtual environment was created, `pip install -r requirements.txt` was run,
   and `python -m pipeline` was executed from there:

   ```
   matches         293
   wins            165
   goals_for       459
   goals_against   256
   clean_sheets    125
   win_rate_pct    56.3
   ```

2. **Tests.** `python -m pytest -q` covers the parsers, the failure paths (a
   level shootout, an unknown competition, a half-filled advanced block), the
   end-to-end numbers, referential integrity, determinism and model parity.

3. **Model parity.** `tests/golden/` holds an export of the eight tables as they
   sit inside the Power BI semantic model. The pipeline output is compared cell
   by cell against it. One difference is expected and asserted explicitly, see
   below.

## Known differences and honest notes

- **`matches_awarded` for the 2024-25 league.** The shipped model records `0`,
  but the same model stores match M227 (11 March 2025, home to Al Ahly, 3-0) as
  `match_type = 'awarded'`. The pipeline derives the column from the match log,
  so it says `1`. The pipeline is right and the model's column is stale; this is
  the only cell where the two disagree, and `tests/test_golden.py` asserts that.
- **The previews are re-renders, not screenshots.** Power BI Desktop cannot run
  headless, so the images in this README are drawn from the report definition
  (layout, titles, measures, sort order, Top N filters) plus the pipeline
  tables. Visual types the renderer does not implement are drawn as labelled
  placeholders rather than faked; at the moment every visual on every rendered
  page is implemented.
- **Tables show the first screenful.** A Power BI table scrolls; a PNG cannot.
  Each table render says how many rows are shown of how many.
- **Advanced stats are partial by nature.** They exist for the Egyptian Premier
  League from 2022-23, 115 of 637 player-season rows. Blank means not recorded,
  not zero, and the report says so on its own pages.
- **Two matches were awarded rather than played** (M181 and M227). They are kept
  in the record, flagged, and explained wherever they affect a total.

## Data sources

| ID | Source | What it verified |
| --- | --- | --- |
| S1 | Transfermarkt club schedule | match-level fixtures, dates, venues, scores, competition sections |
| S2 | Transfermarkt squad stats by competition | appearances, goals, assists, cards, minutes |
| S3 | Wikipedia season articles | per-competition record, league tables, goalscorers |
| S4 | RSSSF Egypt season pages | independent match-by-match check, regulation and shootout scores |
| S5 | Wikipedia 2024 CAF Super Cup | Al Ahly 1-1 Zamalek, Zamalek won 4-3 on penalties |
| S6 | CAF Online, Confed Cup final report | 2025-26 final second leg and shootout |
| S7 | Reuters | independent confirmation of the 2025-26 final |
| S8 | Wikipedia 2025 Egyptian Super Cup | semi-final and final results |
| S9 | Wikipedia 2025-26 CAF Confederation Cup | group table and knockout results |
| S10 | Wikipedia 2023-24 CAF Confederation Cup knockout stage | quarter-final and semi-final scores |
| S11 | Wikipedia Egyptian League Cup | competition identity and finals history |

`report/sources.csv` carries the same list with the exact URLs. The raw files
in `data/raw` are the project's consolidated extracts, rebuilt from the dataset
the report was built on, not a fresh download. They are kept in the sources'
own formatting. The pipeline validates their shape and internal consistency,
not that each score is the true score.

## Built with AI assistance

The pipeline, the analysis code and the report were built with an AI assistant.
That is deliberate: the work being shown is the data engineering and the
checking, not typing Python from memory. Nothing here asks you to take a number
on trust: the sources table above records what each source was used to check
when the dataset was assembled, the pipeline prints its own numbers, and the
test suite asserts them, so you can run it and check them yourself.

## License

MIT, see [LICENSE](LICENSE).
