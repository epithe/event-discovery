from __future__ import annotations

from datetime import date

from scraper.models import RawEvent


def filter_new_events(events: list[RawEvent], seen_hashes: set[str]) -> list[RawEvent]:
    """Return only events whose dedup hash is not in seen_hashes."""
    new = []
    for event in events:
        if event.dedup_hash() not in seen_hashes:
            new.append(event)
    return new


def collapse_recurring(events: list[RawEvent]) -> list[RawEvent]:
    """Collapse identical recurring events into a single row showing the next occurrence.

    Events are considered "the same recurring event" if they share the same
    lowercased title AND the same lowercased location. When duplicates are found,
    keep only the one with the earliest future date (or earliest overall if all
    are in the past).
    """
    today = date.today().isoformat()

    # Group by (lowered title, lowered location)
    groups: dict[tuple[str, str], list[RawEvent]] = {}
    for event in events:
        key = (event.title.lower().strip(), event.location.lower().strip())
        groups.setdefault(key, []).append(event)

    result: list[RawEvent] = []
    for key, group in groups.items():
        if len(group) == 1:
            result.append(group[0])
            continue

        # Sort by date ascending
        group.sort(key=lambda e: e.date or "9999-99-99")

        # Pick the next future occurrence, or the latest if all are past
        # (ISO date strings sort lexicographically, so >= works here)
        future = [e for e in group if e.date >= today]
        if future:
            result.append(future[0])
        else:
            result.append(group[-1])

    return result
