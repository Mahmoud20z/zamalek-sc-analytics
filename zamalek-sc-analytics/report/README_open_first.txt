Zamalek SC Power BI report - how to open it
===========================================

1. UNZIP FIRST
   Right-click the zip, Extract All. Keep the folder structure: Zamalek.pbip
   sits next to the folders Zamalek.Report and Zamalek.SemanticModel.
   Do not open the .pbip from inside the zip.
   After extracting you should see, in one single folder:
     Zamalek.pbip
     Zamalek.Report\definition.pbir
     Zamalek.Report\definition\ (report.json, version.json, pages\)
     Zamalek.SemanticModel\definition.pbism
     Zamalek.SemanticModel\definition\ (database.tmdl, model.tmdl, relationships.tmdl, tables\)
     sources.csv, README_open_first.txt
   If Windows made a folder inside a folder (Zamalek_PBIP\Zamalek_PBIP), open
   the inner one; the .pbip must sit beside the two folders, not inside them.

2. OPEN
   Double-click Zamalek.pbip (or File > Open in Power BI Desktop).
   If Desktop says it cannot open .pbip files, turn the preview feature on:
   File > Options and settings > Options > Preview features > tick the
   Power BI Project (.pbip) option, then restart Desktop and open it again.

3. DATA - NOTHING TO SET
   All seven tables are built into the model, so there is no file path to
   point at and no refresh needed. Open it and the visuals fill.

4. WHAT IS IN IT
   - Model: 9 tables, 9 relationships, dim_date marked as the date table,
     key columns hidden, season / competition / month sorted correctly.
   - 59 DAX measures in a hidden measure table (_Measures), grouped into
     Overview, Season trend, Player performance and Advanced stats.
   - Seven pages: Overview, Season Trend, Player Performance, Advanced Stats,
     Season by season (new), Player detail (hidden, drill-through) and Player tooltip
     (hidden, custom tooltip).
   - One theme for all four pages: ZamalekPortfolio.json in
     Zamalek.Report > StaticResources > RegisteredResources.

5. ADVANCED STATS - READ THIS BEFORE PRESENTING
   Tackles, interceptions, duels won, key passes, big chances, clearances,
   blocks, dribbles and offsides exist for the Egyptian Premier League only,
   from 2022-23 to 2025-26: 115 of the 637 player-season rows.
   Earlier seasons and the cup, league cup, super cup and CAF competitions
   have no advanced data. They are left blank on purpose, not zero, so a
   filtered view that has no coverage reads as empty rather than as a bad
   performance. Clean sheets in the player table are recorded for
   goalkeepers only (9 rows).

6. THINGS TO CHECK ON YOUR MACHINE
   - The KPI cards on pages 1 and 2 use the card "trend axis" (sparkline),
     which is a preview feature in Desktop. If no sparkline appears, the
     numbers are still correct; turn the Card trend axis preview on or ignore it.
   - The theme is a custom JSON file. If Desktop ever says the theme could not
     be loaded, go to View > Themes > Browse for themes and pick
     ZamalekPortfolio.json; the visuals keep their own colours either way.
   - Slicers are set to Dropdown style. Change to Tile/List in Format if you
     prefer.
   - "Top scorers", "Most assists", "Most tackles" and "Key passes" each carry
     a visual Top N filter of 10. If one does not apply, set Top N 10 in the
     filter pane.
   - Page 2's three change cards always compare the latest season with the one
     before it (2025-26 vs 2024-25), whatever any slicer says. That is by design,
     so the page always shows the most recent movement rather than a total.

7. ONE THING TO LEAVE ALONE
   Do not add a relationship between dim_date[season_id] and dim_season[season_id].
   Desktop's "auto-detect new relationships" can suggest it after a refresh; if it
   does, delete that one relationship. Two paths from the facts to the season table
   make the model ambiguous. dim_date[season_id] exists only for calendar slicing.

DATA SOURCES
   sources.csv in this folder lists every source the dataset was checked against
   (Transfermarkt, Wikipedia season articles, RSSSF, CAF, Reuters). Advanced
   metrics come from Sofascore and are marked per row in the advanced_source
   column of fact_player_season.

DATA NOTES
   One correction is applied when the model is built: match M227 (11 Mar 2025,
   home to Al Ahly, 3-0) is stored as match_type = awarded, because Al Ahly did
   not appear and the result was awarded. The workbook still carries it as
   played, and fact_team_season[matches_awarded] for 2024-25 still reads 0, so
   the two places disagree by that one match.


INTERACTIVE LAYER ADDED IN THIS BUILD
=====================================
1. PLAYER DETAIL (drill-through, hidden page)
   On Player Performance, right-click any name in the "Player record" table and choose
   Drill through > Player detail. You land on that player's own page: name, position,
   nationality, photo where one exists, appearances, minutes, goals, assists,
   goals per 90, his goals season by season, and a table of his seasons and
   competitions. The red "Back" button returns you to Player Performance.
   The page does not appear as a tab: it only opens through a player.

2. PLAYER TOOLTIP (custom tooltip, hidden page)
   Hover a bar on "Top 10 players" or "Most assists" and the tooltip now shows that
   player's goals, assists and minutes instead of a single number.

3. METRIC SWITCH
   Top right of Player Performance, the "Show on the chart" dropdown flips the
   "Top 10 players" chart between Goals, Assists and Minutes. It defaults to Goals.
   This is a slicer on a small two-column table ("Metric Switch") feeding a SWITCH
   measure, not a Power BI field parameter, so the chart's axis label stays the same
   whichever metric is picked. If you want the axis label to change too:
   Modeling > New parameter > Fields, tick Player Goals / Player Assists /
   Player Minutes, then put that parameter field in the chart's Y well and the
   parameter slicer on the page.

4. SEASON BY SEASON (page 5)
   A scatter of minutes against goals with a play axis over the six seasons.
   Press play at the bottom of the chart, or drag the slider, to step through
   2020-21 to 2025-26. Hover a bubble for the player's name and numbers.

5. PHOTOS
   28 of the 91 players have a public photo: 15 from Wikipedia/Wikimedia and 13 from
   Transfermarkt. Each URL was downloaded and checked to be a real image, and each is
   tied to that player's own page, not a namesake. The other 63 have no public photo
   that could be verified (Wikipedia has a page for many of them but no picture;
   Transfermarkt stopped serving requests after 14 profiles). The 8 players with
   internal ids (nm-...) never had a public id to look up. For those, the photo frame
   on the player page is simply empty - no placeholder face and no wrong photo.
   Photos load from the internet, so they need a connection when you open the file.

MODEL CHANGES (no existing measure, column or visual was changed)
   - New table dim_player_photo (player_id, photo_url, photo_source), related to
     dim_player. photo_url is marked as an image URL so tables render it.
   - New table "Metric Switch" (Metric, MetricOrder), not related to anything: it only
     feeds the dropdown.
   - New measure "Selected Metric" in _Measures, folder 3. Player performance.
   - "Top scorers" on Player Performance now reads "Top 10 players" and plots
     Selected Metric, so the switch drives it.

ADDED IN v2 - TWO ANALYSIS PAGES (nothing existing was changed)
===============================================================
Two pages are added at the end of the page tabs. The original seven pages and
the 59 existing measures are untouched. One measure is added (see 4).

1. DEFENCE
   Cards: clean sheet %, conceded per match, goal difference, clean sheets.
   Charts: conceded per match by season; the ten players with the most
   clearances; clean sheets by season.
   Table: player defensive record - clearances, tackles per 90, interceptions
   per 90, discipline points, minutes per appearance.
   Slicers: season, competition, venue (H = home, A = away).

2. ATTACK
   Cards: top contributor (the player with the most goals plus assists), top
   scorer goals, dribbles completed.
   Charts: goal contributions by season; the ten players with the most goal
   contributions; the ten with the most big chances created.
   Table: player attacking record - goals, assists, goal contributions, big
   chances, dribbles, offsides, minutes per appearance.
   Slicers: season, competition, position.

3. COVERAGE ON THE TWO NEW PAGES
   Clearances, tackles, interceptions, dribbles, offsides and big chances exist
   for the Egyptian Premier League only, 2022-23 to 2025-26 (115 of 637
   player-seasons). Venue covers all 293 matches and six seasons. Blank cells
   mean no data, not zero.
   Big chances are shown per player only. The column is filled for 48 of the 115
   covered player-seasons, so a blank means not recorded, not zero, and no squad
   total is shown: the scraped total would understate the real figure.
   Blocks is deliberately not on the new pages: the blocks column is 0 in every
   row of the source, so a blocks visual would read as empty.

4. ONE NEW MEASURE
   "Top Contributor" in _Measures, folder 3. Player performance: the player with
   the highest goals plus assists, built the same way as the existing
   "Top Scorer" measure. It feeds the "Top contributor" card on Attack.
   No existing measure, column, relationship or page was changed.

5. PENALTY SHOOTOUTS ON THE SEASON BY SEASON PAGE
   The shootout card and chart sit bottom right of Season by season, under the
   "How to read this page" explainer. They cover all 293 matches and six
   seasons, so they are not a 2022-26 figure. The explainer box itself was not
   moved; its frame simply extends behind the two new visuals, and its text ends
   well above them.
