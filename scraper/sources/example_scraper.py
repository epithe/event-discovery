"""Example custom scraper — copy this file to create your own event source.

To use:
1. Copy this file and rename it (e.g., local_venue.py)
2. Implement the scrape() function to return a list of RawEvent objects
3. Add it to the scrapers list in scraper/main.py:
       from scraper.sources import local_venue
       ...
       scrapers = [
           ("meetup", meetup.scrape),
           ("newsletter", newsletter.scrape),
           ("local_venue", local_venue.scrape),
       ]
"""

from __future__ import annotations

from scraper.models import RawEvent


def scrape() -> list[RawEvent]:
    """Scrape events from your source and return them as RawEvent objects.

    Each RawEvent needs at minimum: source, title, date, time, location, url.
    The description field is important — Claude uses it for scoring.
    """
    # Example:
    #
    # return [
    #     RawEvent(
    #         source="my_source",
    #         title="Weekly Trivia Night",
    #         date="2026-04-21",
    #         time="19:00",
    #         end_time="21:00",
    #         location="The Local Pub",
    #         address="123 Main St",
    #         url="https://example.com/trivia",
    #         description="Weekly pub trivia. Teams of up to 6. Free to play.",
    #     ),
    # ]
    return []
