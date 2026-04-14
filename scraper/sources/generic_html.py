from __future__ import annotations

import logging
from typing import Callable

import requests
from bs4 import BeautifulSoup

from scraper.models import RawEvent

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

DEFAULT_TIMEOUT = 30

ParserFn = Callable[[BeautifulSoup], list[RawEvent]]


def scrape_page(
    url: str,
    parser_fn: ParserFn,
    source_name: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    headers: dict[str, str] | None = None,
) -> list[RawEvent]:
    """Fetch a URL and run a parser function over the resulting HTML.

    Returns an empty list (never raises) so that one broken page doesn't
    take down an entire scrape run.
    """
    merged_headers = {**DEFAULT_HEADERS, **(headers or {})}

    try:
        resp = requests.get(url, timeout=timeout, headers=merged_headers)
        resp.raise_for_status()
    except requests.RequestException:
        logger.exception("Failed to fetch %s (%s)", url, source_name)
        return []

    soup = BeautifulSoup(resp.text, "html.parser")

    try:
        events = parser_fn(soup)
    except Exception:
        logger.exception("Parser failed for %s (%s)", url, source_name)
        return []

    logger.info("Parsed %d events from %s (%s)", len(events), url, source_name)
    return events
