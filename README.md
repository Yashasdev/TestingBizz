# TestingBizz: evolutionary content command center

A loop that breeds short-form video strategies for **Amazon finds under $25**. Strategies that
get real audience results reproduce with small changes; strategies that flop die. It runs on
GitHub Actions for $0/month and never posts without your approval.

```
strategies.csv ──► bandit picks 3 ──► generator writes 5 drafts each ──► judge scores them
      ▲                                                                       │
      │                                                         renders 1 video per strategy
weekly selection                                                              │
(kill bottom 30%,  ◄── metrics.csv ◄── YouTube stats + your TikTok/IG numbers ◄── you approve
 breed top 20%,                                                                  & post
 add immigrants)
```

## How a week runs

| When | What happens | What you do |
| --- | --- | --- |
| Every day, 13:00 UTC | **Daily posts** workflow: pulls YouTube stats, the bandit picks 3 strategies, drafts and renders 3 videos, writes `data/today.md` | Read `data/today.md`, download the `videos-N` artifact from the run |
| Same day | | Run **Approve posts** (Actions tab > Approve posts > Run workflow; `all` or a list of ids). Approved videos upload to YouTube Shorts |
| Same day | | Post the same files on TikTok and Instagram Reels yourself (add a trending sound) |
| 2 days later | | Add a row per post to `data/metrics.csv` for TikTok/Instagram (views, avg watch %, shares, saves, link clicks, sales). Edit the file right on GitHub |
| Sundays, 12:00 UTC | **Weekly selection** workflow: scores, culls, breeds, adds immigrants, appends a report to `data/learnings.md` | Read the report: champion, deaths, children, which genes matter, whether the judge works |

## Setup (about 30 minutes, all free)

1. **Products.** `data/products.csv` holds 31 Amazon best sellers under $25 (prices and ratings as seen on 2026-11-28, Black Friday week, so re-check them monthly). Add your own the same way (see
   `data/products.example.csv`). `category` must match a category in `cc/genome.py`
   (desk setup, kitchen gadgets, car accessories, phone accessories, bathroom organization,
   travel gear, cleaning tools, bedroom upgrades). Only put facts you know in `notes`; the
   generator is told not to invent product claims.
2. **Amazon Associates.** Put your tag in `config.yaml` > `posting.amazon_default_tag`.
   Optional: create extra tracking IDs in Associates Central and list them in
   `amazon_tracking_ids` so each sale is credited to the strategy that earned it.
3. **Free model (optional but recommended).** Get a free API key at Google AI Studio and add it as
   repository secret `GEMINI_API_KEY` (Settings > Secrets and variables > Actions). Without it
   the loop still runs using simple templates.
4. **YouTube (optional).** Follow the steps at the top of `scripts/get_youtube_token.py`, then add
   secrets `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`. Without them, you post
   everything by hand and type in all the numbers.
5. **Turn it on.** Actions tab > enable workflows > Daily posts > Run workflow.

`data/strategies.csv` already has 10 random seed strategies. Re-roll them with
`python -m cc seed --force`.

## Controls

All in `config.yaml`, editable on GitHub:

- `kill_switch: true` stops all drafting and posting.
- `posting.require_approval` stays `true` in v1.
- `judge.shadow_mode: true` for the first 2 weeks: the judge scores drafts but a random one is
  posted, so the weekly **Judge check** can tell whether its scores predict real results. Turn it
  off only once that check says the judge is predicting live results.
- `daily.max_llm_calls` caps model use per run; `guardrails.blocklist` blocks health, safety and
  earnings claims (a blocked draft scores 0 and is never posted); every caption gets the
  `#ad` / Amazon Associates disclosure.

## Files

| Path | What it is |
| --- | --- |
| `data/strategies.csv` | Every strategy ever, alive or dead, with parent and what mutated |
| `data/posts.csv` | Every draft, its judge score and status |
| `data/metrics.csv` | Post results. YouTube rows are automatic; add TikTok/Instagram rows yourself |
| `data/learnings.md` | Weekly generation reports |
| `data/today.md` | Today's posts to approve, with slides, caption and link |
| `cc/genome.py` | Genes and their values, mutation, crossover |
| `cc/fitness.py` | Scoring: 1.0 = account average, small samples shrunk, old results decay |
| `cc/bandit.py` | Thompson sampling: who gets today's post slots |
| `cc/generator.py`, `cc/judge.py` | The two model agents |
| `cc/evolve.py` | Weekly selection, trend scout, gene effects, judge calibration |
| `cc/render.py`, `cc/youtube.py` | FFmpeg slideshow renderer, YouTube upload and stats |

## Run locally

```bash
pip install -r requirements.txt   # plus ffmpeg on your system
python -m cc daily                # drafts + videos in output/videos/
python -m cc approve --ids all
python -m cc status
python -m cc weekly
python -m pytest -q
```

## Rules this project follows

One account per platform, official APIs only, at most 4 posts per platform per day, no bought or
bot engagement, affiliate disclosure on every post, and no agent can spend money. TikTok
auto-posting is left out until TikTok's Content Posting API approves the app.
