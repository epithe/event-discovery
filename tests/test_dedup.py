from __future__ import annotations

from unittest.mock import patch

from scraper.dedup import collapse_recurring, filter_new_events
from scraper.models import RawEvent


def _make_event(**overrides) -> RawEvent:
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


class TestFilterNewEvents:
    def test_filters_seen_hashes(self):
        e1 = _make_event(title="Event A")
        e2 = _make_event(title="Event B")
        seen = {e1.dedup_hash()}
        result = filter_new_events([e1, e2], seen)
        assert len(result) == 1
        assert result[0].title == "Event B"

    def test_empty_seen_returns_all(self):
        events = [_make_event(title="A"), _make_event(title="B")]
        result = filter_new_events(events, set())
        assert len(result) == 2

    def test_all_seen_returns_empty(self):
        events = [_make_event(title="A"), _make_event(title="B")]
        seen = {e.dedup_hash() for e in events}
        result = filter_new_events(events, seen)
        assert len(result) == 0

    def test_empty_events_returns_empty(self):
        assert filter_new_events([], {"somehash"}) == []


class TestCollapseRecurring:
    @patch("scraper.dedup.date")
    def test_keeps_next_future_occurrence(self, mock_date):
        mock_date.today.return_value = type("D", (), {"isoformat": lambda self: "2026-05-01"})()

        events = [
            _make_event(title="Weekly Trivia", date="2026-04-28"),  # past
            _make_event(title="Weekly Trivia", date="2026-05-05"),  # next future
            _make_event(title="Weekly Trivia", date="2026-05-12"),  # further future
        ]
        result = collapse_recurring(events)
        assert len(result) == 1
        assert result[0].date == "2026-05-05"

    @patch("scraper.dedup.date")
    def test_all_past_keeps_latest(self, mock_date):
        mock_date.today.return_value = type("D", (), {"isoformat": lambda self: "2026-06-01"})()

        events = [
            _make_event(title="Weekly Trivia", date="2026-04-28"),
            _make_event(title="Weekly Trivia", date="2026-05-05"),
            _make_event(title="Weekly Trivia", date="2026-05-12"),
        ]
        result = collapse_recurring(events)
        assert len(result) == 1
        assert result[0].date == "2026-05-12"

    def test_different_locations_not_collapsed(self):
        events = [
            _make_event(title="Open Mic", location="Pub A", date="2026-05-01"),
            _make_event(title="Open Mic", location="Pub B", date="2026-05-01"),
        ]
        result = collapse_recurring(events)
        assert len(result) == 2

    def test_case_insensitive_grouping(self):
        events = [
            _make_event(title="Book Club", location="Library", date="2026-05-01"),
            _make_event(title="book club", location="library", date="2026-05-08"),
        ]
        result = collapse_recurring(events)
        assert len(result) == 1

    def test_single_events_pass_through(self):
        events = [
            _make_event(title="Concert A", date="2026-05-01"),
            _make_event(title="Concert B", date="2026-05-02"),
        ]
        result = collapse_recurring(events)
        assert len(result) == 2

    def test_empty_input(self):
        assert collapse_recurring([]) == []

    def test_missing_date_sorts_last(self):
        events = [
            _make_event(title="Event", date=""),
            _make_event(title="Event", date="2026-05-01"),
        ]
        result = collapse_recurring(events)
        assert len(result) == 1
