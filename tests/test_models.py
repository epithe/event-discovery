from __future__ import annotations

from scraper.models import RawEvent, ScoredEvent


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


class TestDedupHash:
    def test_same_event_same_hash(self):
        a = _make_event()
        b = _make_event()
        assert a.dedup_hash() == b.dedup_hash()

    def test_case_insensitive_title(self):
        a = _make_event(title="Open Mic Night")
        b = _make_event(title="open mic night")
        assert a.dedup_hash() == b.dedup_hash()

    def test_case_insensitive_location(self):
        a = _make_event(location="The Blue Note")
        b = _make_event(location="the blue note")
        assert a.dedup_hash() == b.dedup_hash()

    def test_strips_whitespace(self):
        a = _make_event(title="  Open Mic Night  ", location="  The Blue Note  ")
        b = _make_event(title="Open Mic Night", location="The Blue Note")
        assert a.dedup_hash() == b.dedup_hash()

    def test_different_location_different_hash(self):
        a = _make_event(location="The Blue Note")
        b = _make_event(location="Red Pub")
        assert a.dedup_hash() != b.dedup_hash()

    def test_different_date_different_hash(self):
        a = _make_event(date="2026-05-01")
        b = _make_event(date="2026-05-02")
        assert a.dedup_hash() != b.dedup_hash()

    def test_different_title_different_hash(self):
        a = _make_event(title="Open Mic Night")
        b = _make_event(title="Trivia Night")
        assert a.dedup_hash() != b.dedup_hash()

    def test_hash_is_stable_hex(self):
        h = _make_event().dedup_hash()
        assert isinstance(h, str)
        assert len(h) == 64  # sha256 hex digest


class TestToSheetRow:
    def test_raw_event_row_length_matches_headers(self):
        e = _make_event()
        assert len(e.to_sheet_row()) == len(RawEvent.sheet_headers())

    def test_raw_event_hash_is_first_column(self):
        e = _make_event()
        assert e.to_sheet_row()[0] == e.dedup_hash()

    def test_scored_event_row_length_matches_headers(self):
        raw = _make_event()
        scored = ScoredEvent(raw=raw, ai_score=8, ai_pitch="Great event")
        assert len(scored.to_sheet_row()) == len(ScoredEvent.sheet_headers())

    def test_scored_event_includes_raw_fields(self):
        raw = _make_event(title="Jazz Night", date="2026-06-01")
        scored = ScoredEvent(raw=raw, ai_score=9, ai_pitch="Must see")
        row = scored.to_sheet_row()
        assert row[0] == raw.dedup_hash()
        assert row[2] == "Jazz Night"
        assert row[3] == "2026-06-01"
        assert row[10] == "9"
        assert row[11] == "Must see"


    def test_scored_event_booleans_lowercase(self):
        """Apps Script checks .toLowerCase() === 'true', so we write lowercase."""
        raw = _make_event()
        scored = ScoredEvent(raw=raw, ai_score=8, needs_companion=True, needs_rsvp=False)
        row = scored.to_sheet_row()
        headers = ScoredEvent.sheet_headers()
        companion_idx = headers.index("needs_companion")
        rsvp_idx = headers.index("needs_rsvp")
        assert row[companion_idx] == "true"
        assert row[rsvp_idx] == "false"


class TestToApiDict:
    def test_contains_all_fields(self):
        e = _make_event()
        d = e.to_api_dict()
        for field in ["source", "title", "date", "time", "end_time",
                       "location", "address", "url", "description"]:
            assert field in d

    def test_values_match(self):
        e = _make_event(title="Book Club", date="2026-07-01")
        d = e.to_api_dict()
        assert d["title"] == "Book Club"
        assert d["date"] == "2026-07-01"
