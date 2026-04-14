from __future__ import annotations

import json
import logging
import re
import time

import requests
from bs4 import BeautifulSoup

from scraper import config
from scraper.models import RawEvent

logger = logging.getLogger(__name__)


def scrape(groups: list[str] | None = None) -> list[RawEvent]:
    """Scrape upcoming events from Meetup group pages (no auth required)."""
    if groups is None:
        sources_config = config.load_sources_config()
        groups = sources_config["meetup_groups"]

    if not groups:
        logger.warning("No Meetup groups configured in config.yaml")
        return []

    events: list[RawEvent] = []

    for urlname in groups:
        try:
            group_events = _fetch_group_events(urlname)
            events.extend(group_events)
            logger.info("Fetched %d events from %s", len(group_events), urlname)
        except Exception:
            logger.exception("Failed to scrape Meetup group: %s", urlname)

        # Be polite — space out requests
        time.sleep(2)

    return events


def _fetch_group_events(urlname: str) -> list[RawEvent]:
    """Fetch upcoming events by parsing the Apollo state JSON embedded in the group's events page."""
    url = f"https://www.meetup.com/{urlname}/events/"
    resp = requests.get(url, timeout=30, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    })
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    # Meetup embeds Apollo GraphQL state in a <script> tag
    apollo_state = _extract_apollo_state(soup)
    if not apollo_state:
        logger.warning("Could not find Apollo state in page for %s", urlname)
        return []

    # Build venue lookup: "Venue:123" -> {name, address, city, state}
    venues: dict[str, dict] = {}
    for key, val in apollo_state.items():
        if key.startswith("Venue:") and isinstance(val, dict):
            venues[key] = val

    # Extract events
    events: list[RawEvent] = []
    for key, val in apollo_state.items():
        if not key.startswith("Event:") or not isinstance(val, dict):
            continue

        title = val.get("title", "")
        event_url = val.get("eventUrl", "")
        dt = val.get("dateTime", "")
        end_dt = val.get("endTime", "")
        description = val.get("description", "") or ""

        event_date = dt[:10] if dt else ""
        event_time = dt[11:16] if dt else ""
        end_time = end_dt[11:16] if end_dt else ""

        # Resolve venue reference
        venue_ref = val.get("venue")
        venue_name = ""
        address = ""
        if isinstance(venue_ref, dict) and "__ref" in venue_ref:
            venue_data = venues.get(venue_ref["__ref"], {})
            venue_name = venue_data.get("name", "")
            address_parts = [
                venue_data.get("address", ""),
                venue_data.get("city", ""),
                venue_data.get("state", ""),
            ]
            address = ", ".join(p for p in address_parts if p)

        location = venue_name or f"{urlname} (venue TBD)"

        events.append(RawEvent(
            source="meetup",
            title=title,
            date=event_date,
            time=event_time,
            end_time=end_time,
            location=location,
            address=address,
            url=event_url,
            description=description[:2000],
        ))

    return events


def _extract_apollo_state(soup: BeautifulSoup) -> dict | None:
    """Find and parse the Apollo state JSON from the page's script tags."""
    for script in soup.find_all("script"):
        text = script.string or ""
        # Look for Apollo state pattern — typically window.__APOLLO_STATE__ or similar
        match = re.search(r'"ROOT_QUERY"', text)
        if match:
            # Try to parse the whole script content as JSON
            # Meetup typically wraps it in: window.__NEXT_DATA__ = {...}
            next_data_match = re.search(r'window\.__NEXT_DATA__\s*=\s*({.+?})\s*;?\s*$', text, re.DOTALL)
            if next_data_match:
                try:
                    next_data = json.loads(next_data_match.group(1))
                    return next_data.get("props", {}).get("pageProps", {}).get("__APOLLO_STATE__", {})
                except json.JSONDecodeError:
                    pass

            # Fallback: try to find any JSON object containing ROOT_QUERY
            for candidate in re.finditer(r'\{[^{}]*"ROOT_QUERY"[^{}]*\}', text):
                pass  # The above won't work for nested JSON

            # Broader fallback: find the largest JSON blob in the script
            try:
                # Sometimes the script tag IS the JSON (inside type="application/json")
                data = json.loads(text)
                apollo = _find_apollo_state(data)
                if apollo:
                    return apollo
            except json.JSONDecodeError:
                pass

    # Also check for <script id="__NEXT_DATA__"> which Next.js apps use
    next_data_tag = soup.find("script", id="__NEXT_DATA__")
    if next_data_tag and next_data_tag.string:
        try:
            data = json.loads(next_data_tag.string)
            return _find_apollo_state(data)
        except json.JSONDecodeError:
            pass

    return None


def _find_apollo_state(data: dict) -> dict | None:
    """Recursively search for Apollo state in a nested dict."""
    if "__APOLLO_STATE__" in data:
        return data["__APOLLO_STATE__"]
    if "APOLLO_STATE" in data:
        return data["APOLLO_STATE"]
    for val in data.values():
        if isinstance(val, dict):
            result = _find_apollo_state(val)
            if result:
                return result
    return None
