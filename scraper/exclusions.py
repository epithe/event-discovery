"""Event exclusion rules — edit these lists to block unwanted events.

Events matching any rule here are dropped *before* Claude scoring,
so they cost zero API tokens.
"""

from __future__ import annotations

import logging
import re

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


def is_excluded(event: RawEvent) -> bool:
    """Return True if the event matches any exclusion rule."""
    title_lower = event.title.lower()

    for kw in EXCLUDED_TITLE_KEYWORDS:
        if kw.lower() in title_lower:
            return True

    for pat in _compiled_title_patterns:
        if pat.search(event.title):
            return True

    url_lower = event.url.lower()
    for kw in EXCLUDED_URL_KEYWORDS:
        if kw.lower() in url_lower:
            return True

    return False


def is_online(event: RawEvent) -> bool:
    """Return True if the event appears to be online/virtual."""
    return "online" in event.location.lower()


def filter_excluded(events: list[RawEvent]) -> tuple[list[RawEvent], int]:
    """Remove excluded events. Returns (kept_events, excluded_count)."""
    kept = []
    excluded_count = 0
    for e in events:
        if is_excluded(e):
            logger.info("Excluded event: %s [%s]", e.title, e.source)
            excluded_count += 1
        else:
            kept.append(e)
    return kept, excluded_count


def filter_online(events: list[RawEvent]) -> tuple[list[RawEvent], list[RawEvent]]:
    """Separate online events from in-person events.

    Returns (in_person_events, online_events).
    """
    in_person = []
    online = []
    for e in events:
        if is_online(e):
            online.append(e)
        else:
            in_person.append(e)
    return in_person, online
