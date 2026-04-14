from __future__ import annotations

import logging
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

# Load .env from the project root
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


def get_env(key: str, default: str | None = None) -> str:
    val = os.environ.get(key, default)
    if val is None:
        raise EnvironmentError(f"Missing required environment variable: {key}")
    return val


# Anthropic
ANTHROPIC_API_KEY = lambda: get_env("ANTHROPIC_API_KEY")

# Google Sheets
GOOGLE_CREDENTIALS_JSON = lambda: os.environ.get("GOOGLE_CREDENTIALS_JSON")
GOOGLE_CREDENTIALS_FILE = lambda: os.environ.get("GOOGLE_CREDENTIALS_FILE", "service_account.json")
GOOGLE_SHEET_ID = lambda: get_env("GOOGLE_SHEET_ID")

# Gmail (for newsletter parsing)
GMAIL_ADDRESS = lambda: os.environ.get("GMAIL_ADDRESS", "")
GMAIL_APP_PASSWORD = lambda: os.environ.get("GMAIL_APP_PASSWORD", "")


def load_sources_config(path: Path | None = None) -> dict:
    """Load source configuration from config.yaml.

    Returns a dict with keys: meetup_groups, newsletter_senders, newsletter_sender_rules.
    Missing file or missing keys return empty defaults — never crashes.
    """
    path = path or _CONFIG_PATH
    defaults = {
        "meetup_groups": [],
        "newsletter_senders": {},
        "newsletter_sender_rules": [],
    }

    if not path.exists():
        logger.warning("No config.yaml found at %s — sources will be empty", path)
        return defaults

    try:
        with open(path) as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        logger.exception("Failed to parse config.yaml at %s", path)
        return defaults

    return {
        "city": data.get("city", ""),
        "meetup_groups": data.get("meetup_groups", []),
        "newsletter_senders": data.get("newsletter_senders", {}),
        "newsletter_sender_rules": data.get("newsletter_sender_rules", []),
    }
