from __future__ import annotations

import json
import logging

import anthropic

from scraper.config import CLAUDE_MODEL, MAX_TOKENS, MIN_SCORE
from scraper.models import RawEvent, ScoredEvent

logger = logging.getLogger(__name__)

MAX_BATCH_SIZE = 20
MAX_EVENTS_PER_SOURCE = 300


def score_events(
    events: list[RawEvent],
    scoring_prompt: str,
    api_key: str,
) -> tuple[list[ScoredEvent], list[RawEvent]]:
    """Score a list of events using Claude.

    Returns (scored_events, failed_events) where scored_events are ScoredEvents
    scoring 6+ and failed_events are RawEvents that couldn't be scored (API failure
    or unparseable response). Failed events should be retried on the next run.
    """
    if not events:
        return [], []

    if len(events) > MAX_EVENTS_PER_SOURCE:
        logger.warning(
            "Received %d events, truncating to %d to avoid cost surprises",
            len(events), MAX_EVENTS_PER_SOURCE,
        )
        events = events[:MAX_EVENTS_PER_SOURCE]

    client = anthropic.Anthropic(api_key=api_key)

    scored: list[ScoredEvent] = []
    failed: list[RawEvent] = []
    for i in range(0, len(events), MAX_BATCH_SIZE):
        batch = events[i : i + MAX_BATCH_SIZE]
        batch_scored, batch_failed = _score_batch(batch, scoring_prompt, client)
        scored.extend(batch_scored)
        failed.extend(batch_failed)

    return scored, failed


def _score_batch(
    events: list[RawEvent],
    scoring_prompt: str,
    client: anthropic.Anthropic,
) -> tuple[list[ScoredEvent], list[RawEvent]]:
    """Score a single batch of events via Claude API.

    Returns (scored_events, failed_events).
    """
    # Include index in each event so Claude can return it for reliable matching
    indexed_events = []
    for idx, e in enumerate(events):
        d = e.to_api_dict()
        d["index"] = idx
        indexed_events.append(d)
    events_json = json.dumps(indexed_events, indent=2)
    user_message = f"Score the following events:\n\n{events_json}"

    try:
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=MAX_TOKENS,
            system=scoring_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
    except anthropic.APIError as exc:
        logger.warning("Claude API error, retrying once: %s", exc)
        try:
            response = client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=MAX_TOKENS,
                system=scoring_prompt,
                messages=[{"role": "user", "content": user_message}],
            )
        except anthropic.APIError:
            logger.error("Claude API failed on retry, %d events will be retried next run", len(events))
            return [], events

    return _parse_response(response, events)


def _parse_json_permissive(text: str) -> list[dict]:
    """Parse JSON that might be an array, a single object, or multiple objects concatenated."""
    text = text.strip()

    # Try as a proper JSON array or single object first
    try:
        result = json.loads(text)
        if isinstance(result, list):
            return result
        if isinstance(result, dict):
            return [result]
    except json.JSONDecodeError:
        pass

    # Fallback: extract all JSON objects using brace matching
    objects = []
    depth = 0
    start = None
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    obj = json.loads(text[start : i + 1])
                    objects.append(obj)
                except json.JSONDecodeError:
                    pass
                start = None
    return objects


def _match_event(title: str, event_lookup: dict[str, RawEvent]) -> RawEvent | None:
    """Match a title from Claude's response to a RawEvent, with fuzzy matching."""
    # Exact match
    if title in event_lookup:
        return event_lookup[title]

    # Case-insensitive match
    title_lower = title.lower().strip()
    for key, candidate in event_lookup.items():
        if key.lower().strip() == title_lower:
            return candidate

    # Substring match — Claude sometimes truncates or abbreviates titles
    for key, candidate in event_lookup.items():
        key_lower = key.lower().strip()
        if title_lower in key_lower or key_lower in title_lower:
            return candidate

    return None


def _parse_response(
    response: anthropic.types.Message,
    all_events: list[RawEvent],
) -> tuple[list[ScoredEvent], list[RawEvent]]:
    """Parse Claude's response into ScoredEvent objects.

    Returns (scored_events, failed_events) where failed_events are events
    that couldn't be matched in the response.
    """
    text = response.content[0].text

    # Build title lookup as fallback for index-based matching
    title_lookup = {e.title: e for e in all_events}
    title_to_idx = {e.title: i for i, e in enumerate(all_events)}

    scored: list[ScoredEvent] = []
    matched_events: set[int] = set()  # track indices of successfully processed events
    try:
        # Handle cases where Claude wraps JSON in markdown code blocks
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = lines[1:]  # drop opening ```
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines)

        results = _parse_json_permissive(cleaned)

        for item in results:
            # Match by index first (reliable), fall back to title (fuzzy)
            raw = None
            matched_idx = None
            idx = item.get("index")
            if idx is not None and isinstance(idx, int) and 0 <= idx < len(all_events):
                raw = all_events[idx]
                matched_idx = idx
            else:
                title = item.get("title", "")
                raw = _match_event(title, title_lookup)
                if raw is not None:
                    matched_idx = title_to_idx.get(raw.title)
                else:
                    logger.warning("Could not match scored event (no index, title failed): %s", title)
                    continue

            matched_events.add(matched_idx)

            score = item.get("score", 0)
            if isinstance(score, str):
                try:
                    score = int(score)
                except ValueError:
                    score = 0

            if score < MIN_SCORE:
                continue

            scored.append(ScoredEvent(
                raw=raw,
                ai_score=score,
                ai_pitch=item.get("pitch", ""),
                tags=item.get("tags", []),
                needs_companion=item.get("needs_companion", False),
                needs_rsvp=item.get("needs_rsvp", False),
                cost=item.get("cost", ""),
                warnings=item.get("warnings", []),
            ))

    except (json.JSONDecodeError, KeyError, IndexError) as exc:
        logger.error("Failed to parse Claude response: %s\nResponse text: %s", exc, text[:500])
        return [], all_events

    # Events not mentioned in response are failures (will be retried next run)
    failed = [e for i, e in enumerate(all_events) if i not in matched_events]
    if failed:
        logger.warning("%d events unmatched in Claude response, will retry next run", len(failed))

    return scored, failed
