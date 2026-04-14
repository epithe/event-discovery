from __future__ import annotations

from unittest.mock import patch

from scraper.exclusions import is_excluded, filter_excluded
from scraper.models import RawEvent


def _make_event(**overrides) -> RawEvent:
    defaults = {
        "source": "test",
        "title": "Fun Event",
        "date": "2026-05-01",
        "time": "19:00",
        "location": "Venue",
        "url": "https://example.com/event",
        "description": "A fun event",
    }
    defaults.update(overrides)
    return RawEvent(**defaults)


class TestIsExcluded:
    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam", "mlm"])
    def test_title_keyword_match(self):
        assert is_excluded(_make_event(title="Free MLM Workshop"))

    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam", "mlm"])
    def test_title_keyword_case_insensitive(self):
        assert is_excluded(_make_event(title="Weekly SPAM Meetup"))

    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam"])
    def test_title_keyword_no_match(self):
        assert not is_excluded(_make_event(title="Jazz Night"))

    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", ["bad-group"])
    def test_url_keyword_match(self):
        assert is_excluded(_make_event(url="https://meetup.com/bad-group/events/123"))

    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", ["bad-group"])
    def test_url_keyword_no_match(self):
        assert not is_excluded(_make_event(url="https://meetup.com/good-group/events/123"))

    @patch("scraper.exclusions._compiled_title_patterns", [])
    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", [])
    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", [])
    def test_empty_rules_exclude_nothing(self):
        assert not is_excluded(_make_event())


class TestFilterExcluded:
    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam"])
    def test_splits_excluded_and_kept(self):
        events = [
            _make_event(title="Jazz Night"),
            _make_event(title="Spam Fest"),
            _make_event(title="Book Club"),
        ]
        kept, count = filter_excluded(events)
        assert len(kept) == 2
        assert count == 1
        assert all(e.title != "Spam Fest" for e in kept)

    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", [])
    @patch("scraper.exclusions._compiled_title_patterns", [])
    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", [])
    def test_nothing_excluded(self):
        events = [_make_event(title="A"), _make_event(title="B")]
        kept, count = filter_excluded(events)
        assert len(kept) == 2
        assert count == 0

    def test_empty_input(self):
        kept, count = filter_excluded([])
        assert kept == []
        assert count == 0
