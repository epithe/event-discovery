from __future__ import annotations

import logging
import sys
from collections import Counter
from pathlib import Path

from scraper import config
from scraper.dedup import collapse_recurring, filter_new_events
from scraper.exclusions import filter_excluded, filter_online
from scraper.filter import score_events
from scraper.sheets import SheetClient
from scraper.sources import (
    meetup,
    newsletter,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def run() -> None:
    logger.info("Starting event scraper run")

    # --- Init Sheets client ---
    creds_json = config.google_credentials_json()
    creds_file = config.google_credentials_file()
    sheet_id = config.google_sheet_id()

    # Treat empty string same as None
    sheets = SheetClient(
        credentials_json=creds_json if creds_json else None,
        credentials_file=creds_file if not creds_json else None,
        sheet_id=sheet_id,
    )

    # --- Load scoring prompt (file first, then Sheet fallback) ---
    prompt_file = Path(__file__).resolve().parent.parent / "scoring_prompt.txt"
    if prompt_file.exists():
        scoring_prompt = prompt_file.read_text().strip()
        logger.info("Loaded scoring prompt from %s", prompt_file)
    else:
        sheet_config = sheets.read_config()
        scoring_prompt = sheet_config.get("scoring_prompt", "")
        if scoring_prompt:
            logger.info("Loaded scoring prompt from Config tab")

    if not scoring_prompt:
        logger.error(
            "No scoring prompt found. Add scoring_prompt.txt to the repo root "
            "or add a 'scoring_prompt' row to the Config tab."
        )
        sys.exit(1)

    # --- Archive past events ---
    archived = sheets.archive_past_events()
    if archived:
        logger.info("Archived %d past events", archived)

    # --- Read seen hashes for dedup ---
    seen_hashes = sheets.read_seen_hashes()
    logger.info("Loaded %d seen hashes", len(seen_hashes))

    # --- Scrape sources ---
    source_health: dict[str, str] = {}
    all_raw_events = []

    # Run each scraper, logging health
    scrapers = [
        ("meetup", meetup.scrape),
        ("newsletter", newsletter.scrape),
        # Add custom scrapers here:
        # ("my_source", my_scraper.scrape),
    ]

    for name, scrape_fn in scrapers:
        try:
            events = scrape_fn()
            all_raw_events.extend(events)
            source_health[name] = f"ok ({len(events)} events)"
        except Exception:
            logger.exception("%s scraper failed", name)
            source_health[name] = "FAILED"

    logger.info("Scraped %d total raw events", len(all_raw_events))

    # --- Collapse recurring events (same title + location → keep next occurrence) ---
    before_collapse = len(all_raw_events)
    all_raw_events = collapse_recurring(all_raw_events)
    collapsed = before_collapse - len(all_raw_events)
    if collapsed:
        logger.info("Collapsed %d recurring event duplicates (%d → %d)",
                     collapsed, before_collapse, len(all_raw_events))

    # --- Dedup ---
    new_events = filter_new_events(all_raw_events, seen_hashes)
    logger.info("After dedup: %d new events (skipped %d duplicates)",
                len(new_events), len(all_raw_events) - len(new_events))

    if not new_events:
        logger.info("No new events found. Done.")
        _log_health(source_health)
        return

    # --- Pre-filter excluded events (saves API calls) ---
    # Save all new events before filtering — excluded/online events still get written
    # to Raw Events so their hashes persist and they aren't re-processed every run.
    all_new_events = list(new_events)

    new_events, excluded_count = filter_excluded(new_events)
    if excluded_count:
        logger.info("Pre-filtered %d excluded events (see scraper/exclusions.py)", excluded_count)

    # --- Pre-filter online events (saves API calls — these always score 1) ---
    events_to_score, online_events = filter_online(new_events)
    if online_events:
        logger.info("Pre-filtered %d online events (skipping Claude scoring)", len(online_events))

    # --- Score with Claude ---
    api_key = config.anthropic_api_key()
    scored_events, failed_events = score_events(events_to_score, scoring_prompt, api_key)
    logger.info("Scored events: %d passed filter (6+), %d failed (will retry next run)",
                len(scored_events), len(failed_events))

    # --- Write raw events to Sheet (excluding failed — so they get retried next run) ---
    # Use all_new_events (includes excluded + online) so their hashes persist for dedup.
    failed_hashes = {e.dedup_hash() for e in failed_events}
    raw_to_write = [e for e in all_new_events if e.dedup_hash() not in failed_hashes]
    sheets.write_raw_events(raw_to_write)

    # --- Write filtered events to Sheet ---
    sheets.write_filtered_events(scored_events)

    # --- Summary ---
    high_priority = [e for e in scored_events if e.ai_score >= config.HIGH_PRIORITY_SCORE]
    logger.info(
        "Run complete: %d scraped, %d new, %d filtered (6+), %d high-priority (8+), %d failed",
        len(all_raw_events), len(new_events), len(scored_events), len(high_priority), len(failed_events),
    )
    _log_source_stats(raw_to_write, scored_events)
    _log_health(source_health)


def _log_source_stats(raw_events: list, scored_events: list) -> None:
    """Log per-source pass rates for filter diagnostics."""
    raw_counts = Counter(e.source for e in raw_events)
    scored_counts = Counter(e.raw.source for e in scored_events)

    logger.info("Source stats:")
    for source in sorted(raw_counts):
        raw = raw_counts[source]
        passed = scored_counts.get(source, 0)
        rate = f"{passed / raw * 100:.0f}%" if raw > 0 else "n/a"
        logger.info("  %s: %d scraped, %d passed filter (%s)", source, raw, passed, rate)


def _log_health(health: dict[str, str]) -> None:
    logger.info("Source health:")
    for source, status in health.items():
        logger.info("  %s: %s", source, status)


if __name__ == "__main__":
    run()
