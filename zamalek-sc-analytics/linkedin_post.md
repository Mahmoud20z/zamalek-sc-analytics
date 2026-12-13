# LinkedIn post

Draft for Mahmoud. Post it after the repo is on GitHub, and replace the last
line with the repository link.

---

I finished a Power BI project on Zamalek SC, and this time I wanted the numbers
to be checkable, not just the dashboard to look good.

Six seasons, 2020-21 to 2025-26, every competitive match: Egyptian Premier
League, Egypt Cup, Super Cup, League Cup, CAF Champions League, Confederation
Cup and CAF Super Cup.

293 matches. 165 wins. 459 goals scored, 256 conceded, 125 clean sheets.

What the data actually showed me:

- 56.3% win rate overall, but 61% at home and 50% away.
- The record is built on clean sheets, not on goals.
- The Egyptian League Cup is the one competition they never solved: 4 wins in
  16 matches.
- Zizo has 66 goals and 53 assists. The top five scorers are half of all the
  goals credited to players.

The part I care about most is behind the report. Python reads the raw extracts,
cleans and types them, checks every row and builds the star schema the report
imports. If a row is wrong the pipeline stops and tells me which row, instead of
putting a bad number on a page. Then it prints the findings so I can compare
them with what the dashboard says.

I built it with AI assistance. Every number in the report comes from the same
pipeline, and the tests assert them, so you can run it and check them yourself.

Repo: <link>

---

## Notes on the draft

- Plain and specific on purpose: no hashtags, no "excited to share".
- The numbers are the same ones the pipeline prints and the tests assert, so
  anyone who opens the repo can check them.
- The AI-assistance line is deliberate: it is part of what the project is
  showing, and saying it plainly is better than being asked.
