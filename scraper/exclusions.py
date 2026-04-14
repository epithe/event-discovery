"""Event exclusion rules — edit this file to block unwanted events.

Events matching any rule here are dropped *before* Claude scoring,
so they cost zero API tokens. To add a new rule, add a check to
exclusion_reason() and it will automatically be applied.
"""

from __future__ import annotations

import logging
import re
from collections import Counter

from scraper.models import RawEvent

logger = logging.getLogger(__name__)

# ── Title keywords (case-insensitive substring match) ────────────────────
# If any of these appear anywhere in the event title, the event is excluded.
EXCLUDED_TITLE_KEYWORDS: list[str] = [
    # "some organizer you don't like",
]

# ── Title regex patterns (case-insensitive) ──────────────────────────────
# For when you need more precision than a substring match.
EXCLUDED_TITLE_PATTERNS: list[str] = [
    # r"^Weekly Standup",
]

# ── URL keywords (case-insensitive substring match) ──────────────────────
# Matches against the event URL.
EXCLUDED_URL_KEYWORDS: list[str] = [
    # "meetup.com/some-group-you-hate",
]

# ── Compile patterns once at import time ─────────────────────────────────
_compiled_title_patterns = [re.compile(p, re.IGNORECASE) for p in EXCLUDED_TITLE_PATTERNS]


def exclusion_reason(event: RawEvent) -> str | None:
    """Return a reason string if the event should be excluded, or None to keep it.

    Add new rules here — they'll be picked up automatically by filter_excluded().

    Example custom rules you could add:

        # Weekday daytime events (can't attend during work hours)
        if event.date and event.time:
            from datetime import datetime
            try:
                dt = datetime.strptime(f"{event.date} {event.time}", "%Y-%m-%d %H:%M")
                if dt.weekday() < 5 and dt.hour < 18:
                    return "weekday_daytime"
            except ValueError:
                pass

        # Events from a specific source
        if event.source == "meetup" and "some-group" in event.url:
            return "blocked_group"
    """
    # Title keyword match
    title_lower = event.title.lower()
    for kw in EXCLUDED_TITLE_KEYWORDS:
        if kw.lower() in title_lower:
            return "title_keyword"

    # Title regex match
    for pat in _compiled_title_patterns:
        if pat.search(event.title):
            return "title_pattern"

    # URL keyword match
    url_lower = event.url.lower()
    for kw in EXCLUDED_URL_KEYWORDS:
        if kw.lower() in url_lower:
            return "url_keyword"

    # Online events
    if "online" in event.location.lower():
        return "online"

    return None


def filter_excluded(events: list[RawEvent]) -> tuple[list[RawEvent], int]:
    """Remove excluded events. Returns (kept_events, excluded_count).

    Logs a breakdown by reason so you can see exactly what's being filtered.
    """
    kept = []
    reasons: Counter[str] = Counter()
    for e in events:
        reason = exclusion_reason(e)
        if reason:
            reasons[reason] += 1
            logger.debug("Excluded [%s]: %s (%s)", reason, e.title, e.source)
        else:
            kept.append(e)

    if reasons:
        breakdown = ", ".join(f"{count} {reason}" for reason, count in reasons.most_common())
        logger.info("Pre-filtered %d events: %s", sum(reasons.values()), breakdown)

    return kept, sum(reasons.values())
