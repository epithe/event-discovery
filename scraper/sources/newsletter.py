from __future__ import annotations

import email
import imaplib
import json
import logging
import re
from datetime import datetime, timedelta
from email.header import decode_header
from html.parser import HTMLParser

import anthropic

from scraper import config
from scraper.config import CLAUDE_MODEL, MAX_TOKENS
from scraper.models import RawEvent

logger = logging.getLogger(__name__)

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993

# Max chars of email body to send to Claude (controls token usage)
MAX_BODY_CHARS = 100_000

# Loaded from config.yaml at scrape time — see config.example.yaml for format.
# Emails not in the config are still processed; the source name is derived from the address.

EXTRACTION_PROMPT = """\
You are an event data extractor. Given the HTML content of a newsletter email, \
extract all upcoming events mentioned. For each event, return a JSON object with:
- title (string)
- date (YYYY-MM-DD)
- time (HH:MM in 24h format, or empty string if unknown)
- end_time (HH:MM in 24h format, or empty string if unknown)
- location (venue name, or empty string if unknown)
- address (street address, or empty string if unknown)
- url (link to event page, or empty string if none)
- description (1-2 sentence summary)

Only extract events that are in-person and in the {city} area. Skip past events (today is {today}).
If no events are found, return an empty array [].
Return ONLY a valid JSON array, no other text."""


class _HTMLTextExtractor(HTMLParser):
    """Fallback: strip HTML tags to get plain text."""

    def __init__(self):
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        return " ".join(self._parts)


def _strip_html(html: str) -> str:
    """Strip non-content HTML to reduce size while keeping structure."""
    # Remove style/script blocks
    html = re.sub(r"<(style|script|head)[^>]*>.*?</\1>", "", html, flags=re.DOTALL | re.IGNORECASE)
    # Remove HTML comments
    html = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
    # Remove inline style attributes
    html = re.sub(r'\s+style="[^"]*"', "", html, flags=re.IGNORECASE)
    html = re.sub(r"\s+style='[^']*'", "", html, flags=re.IGNORECASE)
    # Remove class attributes
    html = re.sub(r'\s+class="[^"]*"', "", html, flags=re.IGNORECASE)
    # Remove tracking pixels (1x1 images)
    html = re.sub(r'<img[^>]*(width="1"|height="1")[^>]*>', "", html, flags=re.IGNORECASE)
    # Collapse whitespace
    html = re.sub(r"\s+", " ", html)
    return html.strip()


def _get_email_body(msg: email.message.Message) -> str:
    """Extract the best body content from a MIME email message."""
    html_body = ""
    text_body = ""

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type == "text/html" and not html_body:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    html_body = payload.decode(charset, errors="replace")
            elif content_type == "text/plain" and not text_body:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    text_body = payload.decode(charset, errors="replace")
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            content = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                html_body = content
            else:
                text_body = content

    # Prefer HTML (Claude handles it well), fall back to plain text
    body = html_body or text_body
    if not body:
        return ""

    # Clean up HTML to reduce size
    if html_body:
        body = _strip_html(body)

    return body[:MAX_BODY_CHARS]


def _decode_header_value(value: str | None) -> str:
    if not value:
        return ""
    decoded_parts = decode_header(value)
    parts = []
    for part, charset in decoded_parts:
        if isinstance(part, bytes):
            parts.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(part)
    return " ".join(parts)


def _extract_sender_email(from_header: str) -> str:
    """Extract bare email address from a From header like 'Name <addr@example.com>'."""
    match = re.search(r"<([^>]+)>", from_header)
    if match:
        return match.group(1).lower()
    return from_header.strip().lower()


def _extract_events_with_claude(
    body: str, source_name: str, client: anthropic.Anthropic, city: str,
) -> list[RawEvent]:
    """Send email body to Claude for structured event extraction."""
    today = datetime.now().strftime("%Y-%m-%d")
    prompt = EXTRACTION_PROMPT.format(today=today, city=city)

    try:
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=MAX_TOKENS,
            messages=[
                {
                    "role": "user",
                    "content": f"{prompt}\n\n--- EMAIL CONTENT ---\n{body}",
                }
            ],
        )
    except anthropic.APIError as exc:
        logger.warning("Claude API error for %s, retrying once: %s", source_name, exc)
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=MAX_TOKENS,
            messages=[
                {
                    "role": "user",
                    "content": f"{prompt}\n\n--- EMAIL CONTENT ---\n{body}",
                }
            ],
        )

    text = response.content[0].text.strip()

    # Parse JSON — handle markdown code fences if Claude wraps them
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    try:
        events_data = json.loads(text)
    except json.JSONDecodeError:
        logger.warning("Failed to parse Claude response as JSON for %s: %s", source_name, text[:200])
        return []

    if not isinstance(events_data, list):
        logger.warning("Claude returned non-array for %s", source_name)
        return []

    events = []
    for item in events_data:
        if not isinstance(item, dict):
            continue
        title = item.get("title", "").strip()
        date_str = item.get("date", "").strip()
        if not title or not date_str:
            continue
        events.append(
            RawEvent(
                source=f"newsletter:{source_name}",
                title=title,
                date=date_str,
                time=item.get("time", ""),
                end_time=item.get("end_time", ""),
                location=item.get("location", ""),
                address=item.get("address", ""),
                url=item.get("url", ""),
                description=item.get("description", ""),
            )
        )

    return events


def scrape() -> list[RawEvent]:
    """Fetch unread newsletter emails via IMAP and extract events using Claude."""
    gmail_address = config.gmail_address()
    gmail_password = config.gmail_app_password()

    if not gmail_address or not gmail_password:
        logger.info("Newsletter scraper skipped: GMAIL_ADDRESS or GMAIL_APP_PASSWORD not set")
        return []

    client = anthropic.Anthropic(api_key=config.anthropic_api_key())

    # Load sender config from config.yaml
    sources_config = config.load_sources_config()
    sender_names = sources_config["newsletter_senders"]
    sender_domain_rules = sources_config["newsletter_sender_rules"]
    city = sources_config.get("city", "")
    if not city:
        logger.warning("Newsletter scraper skipped: no 'city' set in config.yaml")
        return []

    # Connect to Gmail IMAP
    try:
        imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        imap.login(gmail_address, gmail_password)
    except Exception:
        logger.exception("Failed to connect to Gmail IMAP")
        return []

    all_events: list[RawEvent] = []

    try:
        imap.select("INBOX")

        # Search for unread emails from the last 7 days
        since_date = (datetime.now() - timedelta(days=7)).strftime("%d-%b-%Y")
        _, message_ids = imap.search(None, f'(UNSEEN SINCE {since_date})')

        if not message_ids[0]:
            logger.info("No unread emails found")
            return []

        ids = message_ids[0].split()
        logger.info("Found %d unread emails to check", len(ids))

        for msg_id in ids:
            _, msg_data = imap.fetch(msg_id, "(RFC822)")
            if not msg_data or not msg_data[0]:
                continue

            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)

            from_header = _decode_header_value(msg.get("From", ""))
            sender_email = _extract_sender_email(from_header)

            subject = _decode_header_value(msg.get("Subject", ""))

            # Use friendly name if known, check domain/subject rules, else derive from email
            source_name = sender_names.get(sender_email, "")
            if not source_name:
                sender_domain = sender_email.split("@")[-1] if "@" in sender_email else ""
                for rule in sender_domain_rules:
                    domain_match = rule.get("domain") and sender_domain.endswith(rule["domain"])
                    subject_match = rule.get("subject_pattern") and rule["subject_pattern"].lower() in subject.lower()
                    if domain_match or subject_match:
                        source_name = rule["source_name"]
                        break
            if not source_name:
                source_name = sender_email.split("@")[0].replace("-", "_").replace(".", "_")
            logger.info("Processing newsletter from %s: %s", source_name, subject)

            body = _get_email_body(msg)
            if not body:
                logger.warning("Empty body for email from %s", source_name)
                # Still mark as read
                imap.store(msg_id, "+FLAGS", "\\Seen")
                continue

            try:
                events = _extract_events_with_claude(body, source_name, client, city=city)
                all_events.extend(events)
                logger.info("Extracted %d events from %s", len(events), source_name)
                # Only mark as read after successful extraction so failed emails are retried
                imap.store(msg_id, "+FLAGS", "\\Seen")
            except Exception:
                logger.exception("Claude extraction failed for %s — email left unread for retry", source_name)

    finally:
        try:
            imap.close()
            imap.logout()
        except Exception:
            pass

    logger.info("Newsletter scraper: %d total events extracted", len(all_events))
    return all_events
