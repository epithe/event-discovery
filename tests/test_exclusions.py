from __future__ import annotations

from unittest.mock import patch

from scraper.exclusions import exclusion_reason, filter_excluded

from tests.conftest import make_event


class TestExclusionReason:
    # ── Title keywords ─────────────────────────────────────────────────
    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam", "mlm"])
    def test_title_keyword_match(self):
        assert exclusion_reason(make_event(title="Free MLM Workshop")) == "title_keyword"

    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam", "mlm"])
    def test_title_keyword_case_insensitive(self):
        assert exclusion_reason(make_event(title="Weekly SPAM Meetup")) == "title_keyword"

    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam"])
    def test_title_keyword_no_match(self):
        assert exclusion_reason(make_event(title="Jazz Night")) is None

    # ── URL keywords ───────────────────────────────────────────────────
    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", ["bad-group"])
    def test_url_keyword_match(self):
        assert exclusion_reason(make_event(url="https://meetup.com/bad-group/events/123")) == "url_keyword"

    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", ["bad-group"])
    def test_url_keyword_no_match(self):
        assert exclusion_reason(make_event(url="https://meetup.com/good-group/events/123")) is None

    # ── Empty rules ────────────────────────────────────────────────────
    @patch("scraper.exclusions._compiled_title_patterns", [])
    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", [])
    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", [])
    def test_empty_rules_exclude_nothing(self):
        assert exclusion_reason(make_event()) is None

    # ── Online ─────────────────────────────────────────────────────────
    def test_online_location(self):
        assert exclusion_reason(make_event(location="Online Event")) == "online"

    def test_online_case_insensitive(self):
        assert exclusion_reason(make_event(location="ONLINE")) == "online"

    def test_online_substring(self):
        assert exclusion_reason(make_event(location="This event is online")) == "online"

    def test_in_person_location(self):
        assert exclusion_reason(make_event(location="The Blue Note")) is None

    def test_empty_location(self):
        assert exclusion_reason(make_event(location="")) is None


class TestFilterExcluded:
    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", ["spam"])
    def test_splits_excluded_and_kept(self):
        events = [
            make_event(title="Jazz Night"),
            make_event(title="Spam Fest"),
            make_event(title="Book Club"),
        ]
        kept, count = filter_excluded(events)
        assert len(kept) == 2
        assert count == 1
        assert all(e.title != "Spam Fest" for e in kept)

    @patch("scraper.exclusions.EXCLUDED_TITLE_KEYWORDS", [])
    @patch("scraper.exclusions._compiled_title_patterns", [])
    @patch("scraper.exclusions.EXCLUDED_URL_KEYWORDS", [])
    def test_nothing_excluded(self):
        events = [make_event(title="A"), make_event(title="B")]
        kept, count = filter_excluded(events)
        assert len(kept) == 2
        assert count == 0

    def test_empty_input(self):
        kept, count = filter_excluded([])
        assert kept == []
        assert count == 0

    def test_mixed_reasons(self):
        events = [
            make_event(title="Jazz Night", location="The Blue Note"),
            make_event(title="Webinar", location="Online"),
            make_event(title="Book Club", location="Library"),
        ]
        kept, count = filter_excluded(events)
        assert len(kept) == 2
        assert count == 1
        assert all(e.title != "Webinar" for e in kept)
