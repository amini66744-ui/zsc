# ZSC web app

Static site served from GitHub Pages at https://amini66744-ui.github.io/zsc/ and loaded inside
the ZSC Android WebView. Every screen reads its data from `data/*.json` in this repo. The phone
never calls a third-party source.

## Data refresh (the only moving part)

`scripts/build_data.py` pulls the source, `scripts/refresh.sh` runs it, commits `data/` and
pushes to `main`. Nothing else needs to run.

```sh
# token lives in the vault, never in the repo
tools vault write-file --key password --name "GitHub personal access token" --return-channel telegram --json
# -> prints a path; pass it in, then delete the file afterwards
GIT_PASS_FILE=/home/sandbox/.vault/github-personal-access-token-xxxx/password sh scripts/refresh.sh
```

Run it every 3 hours. It is safe to run at any time: if a fetch comes back empty the previous
file is kept, so a bad run can never blank the app.


### News on a short cadence

`scripts/news_refresh.py` refreshes only `data/news.json` (one request to the Google News feed).
It is not on its own schedule: news refreshes with the three-hour full refresh. It keeps the previous file
when the feed comes back empty or short, doubles the wait between attempts (5 -> 60 minutes) while
the feed stays refused, and drops back to five minutes after two clean runs. It shares
`/tmp/zsc-pipeline.lock` with the full refresh so the two never rewrite the tree at once.
Exit code 3 means the feed has been refused for more than three hours.

Both entry points commit and push through `scripts/push_data.py`, which rebases once when the
remote moved and keeps the freshly generated copy of any `data/` file that conflicts.

### What it writes

| file | contents |
| --- | --- |
| `data/matches.json` | upcoming fixtures: competition, round, date, Cairo kickoff, stadium, channel, commentator, referee, crests |
| `data/results.json` | finished matches with scores |
| `data/details.json` | per-match detail set, keyed by match id |
| `data/standings.json` | league table plus the four CAF groups for both African cups |
| `data/scorers.json` | top scorers: league, CAF Champions League, Confederation Cup |
| `data/news.json` | Zamalek headlines from the Google News feed |

## Source quirks worth knowing

- ysscores.com sends no CORS headers, so the build side reads it through
  `https://www-ysscores-com.translate.goog/ar/...?_x_tr_sl=ar&_x_tr_tl=en&_x_tr_hl=en`.
  That proxy rate-limits after heavy use; the script retries and keeps old data when it fails.
- r.jina.ai is not used by the app any more. It blocks IPs after heavy automated use
  ("blocked from performing anonymous queries"), which is what used to empty the screens.
- The league row's own `.match-date` is US Eastern time, roughly seven hours off Cairo.
  Kickoff times must come from the match page's `#match_datetime` (GMT) converted to Africa/Cairo,
  which is what the generator does.
- CAF group tables are published client-side on the rank page for some competitions; the generator
  only keeps blocks that contain real rows.
- Match ids are ysscores ids. The app links to `pitch.html?m=<id>`.
- Every page carries `?day=YYYY-MM-DD&tab=u|f` through to the match page and back, because the
  WebView reloads with LOAD_NO_CACHE and nothing survives except the URL.

## Stadium photos

`stadiums/` holds free-licence photos only, credits in `stadiums/CREDITS.md`. A ground without a
free photo keeps the placeholder; never substitute an unlicensed image.
