from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date


@dataclass
class RawEvent:
    source: str
    title: str
    date: str  # YYYY-MM-DD
    time: str  # HH:MM (24h)
    location: str
    url: str
    description: str
    end_time: str = ""
    address: str = ""

    def dedup_hash(self) -> str:
        key = f"{self.title.lower().strip()}|{self.date}|{self.location.lower().strip()}"
        return hashlib.sha256(key.encode()).hexdigest()

    def to_api_dict(self) -> dict:
        """Format for sending to Claude API."""
        return {
            "source": self.source,
            "title": self.title,
            "date": self.date,
            "time": self.time,
            "end_time": self.end_time,
            "location": self.location,
            "address": self.address,
            "url": self.url,
            "description": self.description,
        }

    def to_sheet_row(self) -> list[str]:
        return [
            self.dedup_hash(),
            self.source,
            self.title,
            self.date,
            self.time,
            self.end_time,
            self.location,
            self.address,
            self.url,
            self.description,
        ]

    @staticmethod
    def sheet_headers() -> list[str]:
        # WARNING: column order is coupled to the COL object in
        # apps-script/calendar_sync.gs and apps-script/digest_email.gs.
        # Update both .gs files if you add, remove, or reorder columns.
        return [
            "hash", "source", "title", "date", "time",
            "end_time", "location", "address", "url", "description",
        ]


@dataclass
class ScoredEvent:
    raw: RawEvent
    ai_score: int  # 1-10
    ai_pitch: str = ""
    tags: list[str] = field(default_factory=list)
    needs_companion: bool = False
    needs_rsvp: bool = False
    cost: str = ""
    warnings: list[str] = field(default_factory=list)
    calendar_status: str = "tentative"
    added_date: str = field(default_factory=lambda: date.today().isoformat())

    def to_sheet_row(self) -> list[str]:
        return [
            self.raw.dedup_hash(),
            self.raw.source,
            self.raw.title,
            self.raw.date,
            self.raw.time,
            self.raw.end_time,
            self.raw.location,
            self.raw.address,
            self.raw.url,
            self.raw.description,
            str(self.ai_score),
            self.ai_pitch,
            ", ".join(self.tags),
            str(self.needs_companion),
            str(self.needs_rsvp),
            self.cost,
            ", ".join(self.warnings),
            self.calendar_status,
            self.added_date,
        ]

    @staticmethod
    def sheet_headers() -> list[str]:
        # WARNING: column order is coupled to the COL object in
        # apps-script/calendar_sync.gs and apps-script/digest_email.gs.
        # Update both .gs files if you add, remove, or reorder columns.
        return [
            "hash", "source", "title", "date", "time", "end_time",
            "location", "address", "url", "description",
            "ai_score", "ai_pitch", "tags", "needs_companion", "needs_rsvp",
            "cost", "warnings", "calendar_status", "added_date",
        ]
