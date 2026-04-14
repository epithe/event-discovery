from __future__ import annotations

import json
import logging
from datetime import date

import gspread
from google.oauth2.service_account import Credentials

from scraper.models import RawEvent, ScoredEvent

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

TAB_RAW = "Raw Events"
TAB_FILTERED = "Filtered Events"
TAB_CONFIG = "Config"
TAB_ARCHIVE = "Archive"


class SheetClient:
    """Google Sheets client wrapping four tabs: Raw Events, Filtered Events, Config, and Archive."""

    def __init__(self, credentials_json: str | None = None, credentials_file: str | None = None, sheet_id: str = ""):
        if credentials_json and credentials_json.strip().startswith("{"):
            info = json.loads(credentials_json)
            creds = Credentials.from_service_account_info(info, scopes=SCOPES)
        elif credentials_file:
            creds = Credentials.from_service_account_file(credentials_file, scopes=SCOPES)
        else:
            raise ValueError("Must provide credentials_json or credentials_file")

        self.gc = gspread.authorize(creds)
        self.spreadsheet = self.gc.open_by_key(sheet_id)

    def _get_or_create_tab(self, title: str, headers: list[str] | None = None) -> gspread.Worksheet:
        try:
            ws = self.spreadsheet.worksheet(title)
        except gspread.WorksheetNotFound:
            ws = self.spreadsheet.add_worksheet(title=title, rows=1000, cols=max(len(headers or []), 20))
            if headers:
                ws.update("A1", [headers])
        return ws

    # --- Config ---

    def read_config(self) -> dict:
        """Read the Config tab. Expects key-value pairs in columns A and B."""
        ws = self._get_or_create_tab(TAB_CONFIG)
        rows = ws.get_all_values()
        config = {}
        for row in rows:
            if len(row) >= 2 and row[0].strip():
                config[row[0].strip()] = row[1].strip()
        return config

    # --- Seen Hashes ---

    def read_seen_hashes(self) -> set[str]:
        """Read all dedup hashes from the Raw Events tab (column A)."""
        ws = self._get_or_create_tab(TAB_RAW, headers=RawEvent.sheet_headers())
        hash_col = ws.col_values(1)
        # Skip header row
        return set(hash_col[1:]) if len(hash_col) > 1 else set()

    # --- Write Raw Events ---

    def write_raw_events(self, events: list[RawEvent]) -> None:
        if not events:
            return
        ws = self._get_or_create_tab(TAB_RAW, headers=RawEvent.sheet_headers())
        rows = [e.to_sheet_row() for e in events]
        ws.append_rows(rows, value_input_option="USER_ENTERED")
        logger.info("Wrote %d raw events to sheet", len(rows))

    # --- Write Filtered Events ---

    def write_filtered_events(self, events: list[ScoredEvent]) -> None:
        if not events:
            return
        ws = self._get_or_create_tab(TAB_FILTERED, headers=ScoredEvent.sheet_headers())
        rows = [e.to_sheet_row() for e in events]
        ws.append_rows(rows, value_input_option="USER_ENTERED")
        logger.info("Wrote %d filtered events to sheet", len(rows))

    # --- Archive ---

    def archive_past_events(self) -> int:
        """Move events with date < today from Filtered Events to Archive. Returns count moved."""
        filtered_ws = self._get_or_create_tab(TAB_FILTERED, headers=ScoredEvent.sheet_headers())
        archive_ws = self._get_or_create_tab(TAB_ARCHIVE, headers=ScoredEvent.sheet_headers())

        all_rows = filtered_ws.get_all_values()
        if len(all_rows) <= 1:
            return 0

        headers = all_rows[0]
        try:
            date_col = headers.index("date")
        except ValueError:
            logger.error("No 'date' column found in Filtered Events")
            return 0

        today = date.today().isoformat()
        to_archive = []
        to_keep = [headers]

        for row in all_rows[1:]:
            if len(row) > date_col and row[date_col] < today:
                to_archive.append(row)
            else:
                to_keep.append(row)

        if not to_archive:
            return 0

        # Write archived rows first — if this fails, filtered tab is untouched
        archive_ws.append_rows(to_archive, value_input_option="USER_ENTERED")

        # Only clear+rewrite filtered tab after archive succeeds
        try:
            filtered_ws.clear()
            filtered_ws.update("A1", to_keep)
        except Exception:
            logger.exception(
                "Failed to rewrite Filtered Events after archiving %d rows. "
                "Rows were archived but may still appear in Filtered Events.",
                len(to_archive),
            )
            raise

        logger.info("Archived %d past events", len(to_archive))
        return len(to_archive)
