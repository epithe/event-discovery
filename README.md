![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

# Event Discovery

An AI-powered tool that finds local events you'd actually want to go to and puts them on your calendar.

You tell it what you're into (live music, book clubs, pickup basketball, whatever), point it at some Meetup groups and event newsletters, and it handles the rest. Twice a week, it scrapes new events, scores them against your interests using Claude, and adds the best matches to your Google Calendar. You also get a weekly digest email so you can plan your week.

## How it works

```
Meetup groups ──┐
                ├─→ Dedup ─→ Claude Scoring ─→ Google Sheet ─→ Google Calendar
Newsletters ────┘                                           ─→ Weekly Digest Email
```

1. **Scrape** — pull upcoming events from Meetup groups and newsletter emails
2. **Dedup** — remove events you've already seen and collapse recurring duplicates
3. **Score** — Claude reads each event and scores it 1-10 against your personal interest profile
4. **Filter** — only events scoring 6+ make the cut
5. **Surface** — matching events land on your calendar as tentative events, color-coded by score. A weekly email digest summarizes what's coming up.

The scoring prompt is the core of the tool — a detailed profile of your interests, schedule, social preferences, and dealbreakers. The setup wizard generates one for you using Claude (recommended), or you can write one by hand using the example as a template.

### Where it runs

The system spans three independent runtimes:

| Component | Runs on | Trigger | What it does |
|-----------|---------|---------|--------------|
| **Python scraper** (`scraper/`) | GitHub Actions (or locally) | Cron (Thu + Sun) or manual | Scrapes → dedupes → scores → writes to Google Sheet |
| **Calendar sync** (`apps-script/calendar_sync.gs`) | Google Apps Script | Daily time-driven trigger | Reads Filtered Events tab → creates Google Calendar events |
| **Digest email** (`apps-script/digest_email.gs`) | Google Apps Script | Weekly time-driven trigger | Reads Filtered Events tab → sends HTML email digest |

The Google Sheet is the only shared state between them. The Python scraper writes to it; the Apps Script components read from it. The Apps Script files are deployed separately inside your Google Sheet's script editor (see [setup guide](docs/setup.md), Layers 2-3).

## Quick Start

```bash
pip install -r requirements.txt
python -m scraper.wizard    # interactive wizard — generates your config
python -m scraper.main     # run the scraper
```

The wizard works best if you have your Anthropic API key ready — it uses Claude to generate a much better scoring prompt than the basic template fallback.

The setup wizard asks about your interests, schedule, and preferences, then uses Claude to generate a personalized scoring prompt. See [docs/setup.md](docs/setup.md) for the full setup guide.

## What you need

- An [Anthropic API key](https://console.anthropic.com/) (for Claude scoring)
- A Google Cloud service account + Google Sheet (the scraper's database and dashboard)
- Optionally: a Gmail address for newsletter scraping, Google Calendar for event sync

Setup takes about 30 minutes the first time. The [setup guide](docs/setup.md) walks through every step.

## How the codebase is structured

```
scraper/
  main.py              — entry point, orchestrates the full pipeline
  config.py            — loads .env and config.yaml
  models.py            — RawEvent and ScoredEvent dataclasses
  dedup.py             — hash-based dedup + recurring event collapse
  filter.py            — sends events to Claude for scoring, parses responses
  sheets.py            — reads/writes Google Sheets (raw, filtered, archive, config tabs)
  exclusions.py        — hard blocklist applied before Claude scoring
  wizard.py            — interactive setup wizard
  sources/
    meetup.py          — scrapes Meetup group pages via embedded Apollo GraphQL state
    newsletter.py      — fetches emails via IMAP, sends body to Claude for extraction
    example_scraper.py — template for writing your own source
    generic_html.py    — helper for fetching + parsing HTML pages
apps-script/
  calendar_sync.gs     — creates Google Calendar events from the Filtered Events tab
  digest_email.gs      — sends a weekly HTML digest email
```

### Pipeline flow

`main.py` runs these steps in order:

1. **Load config** — reads `scoring_prompt.txt` (falls back to Sheet Config tab)
2. **Archive** — moves past events from Filtered Events to Archive tab
3. **Scrape** — runs each source scraper, collects `RawEvent` objects
4. **Collapse recurring** — groups events by (title, location), keeps the next occurrence
5. **Dedup** — compares hashes against Raw Events tab, drops already-seen events
6. **Exclude** — drops events matching hard blocklist rules in `exclusions.py`
7. **Pre-filter** — skips online events (always score 1, saves API calls)
8. **Score** — sends batches of up to 20 events to Claude with the scoring prompt, parses JSON responses
9. **Write** — appends all new events to Raw Events tab, appends scored 6+ to Filtered Events tab
10. **Log stats** — per-source pass rates for diagnostics

### Key design decisions

- **Scoring is the expensive step.** Everything before it (dedup, exclusions, online filter) exists to reduce the number of events Claude has to score.
- **Failed API calls are retried next run.** Events that couldn't be scored aren't written to Raw Events, so they'll appear as "new" on the next run.
- **The Sheet is the database.** Dedup hashes are read from the Raw Events tab. There's no separate database.
- **Sources are independent.** Each scraper returns `list[RawEvent]` and knows nothing about the rest of the pipeline. A scraper failure doesn't affect other sources.

## Adding a custom source

See `scraper/sources/example_scraper.py` for a template. To add your own:

1. Create a new file in `scraper/sources/` (e.g., `local_venue.py`)
2. Implement a `scrape()` function that returns a `list[RawEvent]`
3. Add it to the scrapers list in `scraper/main.py`:

```python
from scraper.sources import local_venue

scrapers = [
    ("meetup", meetup.scrape),
    ("newsletter", newsletter.scrape),
    ("local_venue", local_venue.scrape),
]
```

Each `RawEvent` needs: `source`, `title`, `date` (YYYY-MM-DD), `time` (HH:MM), `location`, `url`, and `description`. The description is important — Claude uses it for scoring.

There's also a `generic_html.py` helper that handles fetching a URL and parsing HTML, useful if you're scraping a website.

## Tuning your scoring prompt

The scoring prompt (`scoring_prompt.txt`) is the core of how the tool decides what you'd like. It has these sections:

- **Who This Person Is** — your bio, used for context
- **What You Like** — strong, moderate, and weak matches with specific examples
- **Scoring Criteria** — three factors weighted 40/40/20: enjoyment, social potential, logistics
- **Special Scoring Rules** — bonuses (recurring events, structured conversation) and penalties (passive events, bad times)
- **Output Format** — JSON structure the scraper expects (don't change this unless you also change `filter.py`)

If too many irrelevant events get through, make your weak/negative matches more specific. If not enough passes, soften your strong match criteria or lower the threshold in `filter.py` (currently score >= 6).

For hard blocks (events you never want to see regardless of score), add keywords to `scraper/exclusions.py` instead of the prompt — this skips them before Claude scoring and saves API costs.

## Inspecting results

**Google Sheet tabs:**

- **Raw Events** — everything scraped, with dedup hashes. Sort by source to see what each scraper found.
- **Filtered Events** — your curated list. Sort by `ai_score` to see the best matches.

**Logs (GitHub Actions or terminal):**

Each run logs per-source stats:

```
Source stats:
  meetup: 24 scraped, 8 passed filter (33%)
  newsletter:local_weekly: 6 scraped, 4 passed (67%)
```

If a source shows 0% pass rate consistently, either the events don't match your profile or the scraper is returning low-quality data. If a source shows very high pass rates, your prompt might be too generous for that category.

## License

MIT — see [LICENSE](LICENSE).
