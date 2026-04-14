from __future__ import annotations

from scraper.models import RawEvent


def make_event(**overrides) -> RawEvent:
    """Factory for creating test RawEvent instances with sensible defaults."""
    defaults = {
        "source": "test",
        "title": "Open Mic Night",
        "date": "2026-05-01",
        "time": "19:00",
        "location": "The Blue Note",
        "url": "https://example.com/event",
        "description": "A fun open mic night",
    }
    defaults.update(overrides)
    return RawEvent(**defaults)
