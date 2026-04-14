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


# Claude model used across the pipeline (scoring, newsletter extraction, setup wizard)
CLAUDE_MODEL = "claude-sonnet-4-5-20250929"

# Score thresholds for the filtering pipeline
MIN_SCORE = 6
HIGH_PRIORITY_SCORE = 8

# Max tokens for Claude API calls
MAX_TOKENS = 4096


def anthropic_api_key() -> str:
    return get_env("ANTHROPIC_API_KEY")


def google_credentials_json() -> str | None:
    return os.environ.get("GOOGLE_CREDENTIALS_JSON")


def google_credentials_file() -> str:
    return os.environ.get("GOOGLE_CREDENTIALS_FILE", "service_account.json")


def google_sheet_id() -> str:
    return get_env("GOOGLE_SHEET_ID")


def gmail_address() -> str:
    return os.environ.get("GMAIL_ADDRESS", "")


def gmail_app_password() -> str:
    return os.environ.get("GMAIL_APP_PASSWORD", "")


def load_sources_config(path: Path | None = None) -> dict:
    """Load source configuration from config.yaml.

    Returns a dict with keys: meetup_groups, newsletter_senders, newsletter_sender_rules.
    Missing file or missing keys return empty defaults — never crashes.
    """
    path = path or _CONFIG_PATH
    defaults = {
        "city": "",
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
