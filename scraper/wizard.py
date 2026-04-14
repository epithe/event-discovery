"""Interactive setup wizard — run with: python -m scraper.setup"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import anthropic
import yaml

from scraper.config import CLAUDE_MODEL, MAX_TOKENS

_ROOT = Path(__file__).resolve().parent.parent


def _ask(prompt: str, default: str = "") -> str:
    """Prompt user for input with an optional default."""
    suffix = f" [{default}]" if default else ""
    response = input(f"{prompt}{suffix}: ").strip()
    return response or default


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    response = input(f"{prompt} [{hint}]: ").strip().lower()
    if not response:
        return default
    return response in ("y", "yes")


def _ask_list(prompt: str) -> list[str]:
    """Ask for a list of items, one per line. Empty line to finish."""
    print(f"{prompt} (one per line, empty line to finish):")
    items = []
    while True:
        item = input("  > ").strip()
        if not item:
            break
        items.append(item)
    return items


def _ask_multi_choice(prompt: str, options: list[str]) -> list[str]:
    """Ask user to pick multiple options by number."""
    print(f"\n{prompt}")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    response = input("Enter numbers separated by commas (or 'skip'): ").strip()
    if response.lower() == "skip" or not response:
        return []
    chosen = []
    for part in response.split(","):
        part = part.strip()
        if part.isdigit() and 1 <= int(part) <= len(options):
            chosen.append(options[int(part) - 1])
    return chosen


def collect_profile() -> dict:
    """Collect user profile through interactive questions."""
    print("\n" + "=" * 60)
    print("  Event Discovery — Setup Wizard")
    print("=" * 60)
    print("\nI'll ask you some questions to set up your event preferences.")
    print("You can skip any question by pressing Enter.\n")

    profile = {}

    # --- Basics ---
    print("── BASICS ──\n")
    profile["name"] = _ask("What should I call you?", "")
    profile["city"] = _ask("What city do you live in?", "")
    profile["neighborhood"] = _ask("What neighborhood? (for walkability scoring)", "")
    profile["age"] = _ask("Age (optional, helps calibrate event style)", "")
    profile["pronouns"] = _ask("Pronouns (optional)", "")

    # --- Interests ---
    print("\n── INTERESTS ──\n")
    interest_categories = [
        "Arts & culture (galleries, museums, theater)",
        "Music (live shows, open mics, jam sessions)",
        "Tech & maker (hackathons, meetups, workshops)",
        "Outdoors (hiking, running, sports)",
        "Gaming (board games, RPGs, video games)",
        "Social & dating (mixers, speed dating, singles events)",
        "Food & drink (tastings, cooking, food tours)",
        "Books & writing (book clubs, author talks, write-ins)",
        "Comedy & improv",
        "Philosophy, science & ideas (lectures, discussions)",
        "Community & activism (civic engagement, volunteering)",
        "Spiritual & wellness (meditation, yoga, retreats)",
    ]
    profile["interest_categories"] = _ask_multi_choice(
        "Which categories interest you?", interest_categories
    )
    profile["specific_interests"] = _ask(
        "\nAnything more specific? (e.g., 'narrative RPGs, analytic philosophy, klezmer music')",
        "",
    )

    # --- Social preferences ---
    print("\n── SOCIAL STYLE ──\n")
    profile["group_size"] = _ask(
        "Preferred group size? (small: 5-15, medium: 15-40, large: 40+)", "small to medium"
    )
    profile["structure"] = _ask(
        "Do you prefer structured events (assigned seating, discussion prompts) or casual/unstructured?",
        "structured",
    )
    profile["social_goal"] = _ask(
        "Main social goal? (meet new people / deepen existing friendships / find a partner / just have fun)",
        "meet new people",
    )
    profile["energy"] = _ask(
        "Introvert, extrovert, or somewhere in between?", "introvert"
    )

    # --- Schedule ---
    print("\n── SCHEDULE ──\n")
    profile["best_times"] = _ask(
        "Best times for events? (e.g., 'weeknight evenings, weekend afternoons')",
        "weeknight evenings, weekend afternoons",
    )
    profile["blocked_times"] = _ask(
        "Times that never work? (e.g., 'Sunday evenings, before 9am')", ""
    )
    profile["morning_tolerance"] = _ask(
        "How do you feel about morning events? (never / rarely / fine)", "rarely"
    )

    # --- Logistics ---
    print("\n── LOGISTICS ──\n")
    profile["transit_mode"] = _ask(
        "How do you usually get to events? (walk / transit / drive / bike)", "transit"
    )
    profile["max_travel"] = _ask(
        "Max travel time to an event on a weeknight? (e.g., '20 minutes')", "20 minutes"
    )
    profile["cost_sensitivity"] = _ask(
        "Cost preference? (free only / free preferred / don't care)", "free preferred"
    )

    # --- Dealbreakers ---
    print("\n── DEALBREAKERS ──\n")
    profile["dealbreakers"] = _ask(
        "Anything you always want to exclude? (e.g., 'MLM events, fitness groups, religious services')",
        "",
    )

    # --- Identity (for eligibility filtering) ---
    print("\n── IDENTITY (optional, for event eligibility) ──\n")
    print("Some events are restricted to specific identity groups.")
    print("This helps score those events accurately. Skip if you prefer.\n")
    profile["identity_notes"] = _ask(
        "Any relevant identity info? (e.g., 'queer, Jewish, veteran, neurodivergent')", ""
    )

    return profile


def collect_sources() -> dict:
    """Collect source configuration."""
    sources = {}

    print("\n── MEETUP GROUPS ──\n")
    print("Paste Meetup group URLs or slugs. The slug is the part after meetup.com/")
    print("Example: for https://meetup.com/local-book-club/events/, enter 'local-book-club'\n")
    groups = _ask_list("Meetup groups")
    # Clean up: extract slug from full URLs
    cleaned = []
    for g in groups:
        g = g.strip().rstrip("/")
        if "meetup.com/" in g:
            g = g.split("meetup.com/")[-1].split("/")[0]
        cleaned.append(g)
    sources["meetup_groups"] = cleaned

    print("\n── NEWSLETTER SENDERS ──\n")
    print("If you get event newsletters by email, list the sender addresses.")
    print("This is optional — all unread emails are checked regardless.\n")
    senders = _ask_list("Newsletter sender emails")
    sources["newsletter_senders"] = {}
    for s in senders:
        name = s.split("@")[0].replace("-", "_").replace(".", "_")
        sources["newsletter_senders"][s] = name

    sources["newsletter_sender_rules"] = []

    return sources


def collect_credentials() -> dict:
    """Collect API keys and credentials."""
    creds = {}

    print("\n── API KEYS ──\n")
    print("You can skip these now and add them to .env later.\n")

    creds["ANTHROPIC_API_KEY"] = _ask(
        "Anthropic API key (from console.anthropic.com)", ""
    )
    creds["GOOGLE_SHEET_ID"] = _ask(
        "Google Sheet ID (from the sheet URL)", ""
    )
    creds["GOOGLE_CREDENTIALS_FILE"] = _ask(
        "Path to Google service account JSON file", "service_account.json"
    )
    creds["GMAIL_ADDRESS"] = _ask(
        "Gmail address for newsletter scraping (optional)", ""
    )
    if creds["GMAIL_ADDRESS"]:
        creds["GMAIL_APP_PASSWORD"] = _ask("Gmail app password", "")
    else:
        creds["GMAIL_APP_PASSWORD"] = ""

    return creds


def generate_prompt_with_claude(profile: dict, api_key: str) -> str:
    """Send profile to Claude to generate a well-written scoring prompt."""
    client = anthropic.Anthropic(api_key=api_key)

    profile_summary = "\n".join(
        f"- {k}: {v}" for k, v in profile.items() if v
    )

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        messages=[{
            "role": "user",
            "content": f"""Generate an event scoring prompt for a personal event discovery tool.

The prompt will be used as a system message for Claude, which scores events 1-10 based on how well they match this person's profile.

Here is the person's profile from a questionnaire:

{profile_summary}

Write the prompt following this exact structure:
1. "Who This Person Is" — 2-3 sentence bio based on their answers
2. "What They Like" — Strong matches (7-10), Moderate matches (5-7), Weak/negative matches (1-4)
3. "Scoring Criteria" — Three factors: enjoyment (40%), social potential (40%), logistics (20%)
4. "Special Scoring Rules" — bonuses for cohort/recurring events (+1), structured conversation (+1), structured dating (+1). Penalties for passive/spectator events (-3), morning events, events requiring excessive travel on weeknights. Hard floor of score 1 for events during blocked times or requiring identity group membership they don't have.
5. "Output Format" — JSON with fields: index, title, score, pitch, tags, needs_companion, needs_rsvp, warnings. Include the full tag vocabulary.
6. "What NOT To Do" — don't score generously, don't recommend just because it's local, don't hallucinate details.

Be specific to this person's answers. Use the person's stated pronouns consistently throughout the prompt. The tone should be direct and practical, not flowery.
Return ONLY the prompt text, no commentary.""",
        }],
    )

    return response.content[0].text.strip()


def generate_prompt_from_template(profile: dict) -> str:
    """Generate a scoring prompt by filling in a template. Fallback if no API key."""
    name = profile.get("name", "the user")
    city = profile.get("city", "their city")
    neighborhood = profile.get("neighborhood", "")
    age = profile.get("age", "")
    pronouns = profile.get("pronouns", "they/them")

    # Derive pronoun forms (subject/object/possessive)
    pronoun_map = {
        "he/him": ("He", "him", "his"),
        "she/her": ("She", "her", "her"),
        "they/them": ("They", "them", "their"),
    }
    subj, obj, poss = pronoun_map.get(pronouns.lower(), ("They", "them", "their"))

    bio_parts = []
    if age:
        bio_parts.append(f"{name} is a {age}-year-old")
    else:
        bio_parts.append(f"{name} is")
    bio_parts.append(f"living in {neighborhood + ', ' if neighborhood else ''}{city}.")
    if pronouns:
        bio_parts.append(f"{subj} use{'s' if subj != 'They' else ''} {pronouns} pronouns.")

    interests = profile.get("specific_interests", "")
    categories = profile.get("interest_categories", [])
    group_size = profile.get("group_size", "small to medium")
    structure = profile.get("structure", "structured")
    energy = profile.get("energy", "introvert")
    social_goal = profile.get("social_goal", "meet new people")
    best_times = profile.get("best_times", "evenings and weekends")
    blocked_times = profile.get("blocked_times", "")
    morning = profile.get("morning_tolerance", "rarely")
    transit = profile.get("transit_mode", "transit")
    max_travel = profile.get("max_travel", "20 minutes")
    cost = profile.get("cost_sensitivity", "free preferred")
    dealbreakers = profile.get("dealbreakers", "")
    identity = profile.get("identity_notes", "")

    prompt = f"""You are an event recommendation engine for a specific person. Your job is to score events on a 1-10 scale based on how well they match this person's profile, and write a one-sentence pitch for each event scoring 6 or above.

## Who This Person Is

{' '.join(bio_parts)}

{subj} describe{'s' if subj != 'They' else ''} {obj}self as {energy}. {poss.capitalize()} social goal is to {social_goal}. {subj} prefer{'s' if subj != 'They' else ''} {group_size} groups and {structure} events.

## What {name} Likes

**Strong matches (score 7-10 when relevant):**
{chr(10).join('- ' + c for c in categories) if categories else '- (fill in your strong interest categories)'}
{('- ' + interests) if interests else ''}

**Moderate matches (score 5-7):**
- General interest events in the above categories that aren't a perfect fit
- Casual social events with a specific topic or theme

**Weak or negative matches (score 1-4):**
- Online/virtual events (score 1 — the goal is meeting people in person)
{('- ' + dealbreakers) if dealbreakers else '- (fill in your dealbreakers)'}

## Scoring Criteria

Score each event 1-10 based on THREE weighted factors:

### Factor 1: Would {name} enjoy this event? (40% of score)
- Does it match {poss} interests?
- Is the format compatible with being {energy}? ({'structured > unstructured, small > huge' if energy == 'introvert' else 'flexible on format'})
- Is it at a reasonable time? ({best_times} are ideal{'; ' + blocked_times + ' are blocked' if blocked_times else ''})

### Factor 2: Would {name} meet interesting people here? (40% of score)
- Does this event self-select for people with shared interests?
- Is there built-in social structure or is it "mill around and hope"?
- Is the group size conducive to actual conversation?
- Is there repeated exposure (same cohort across sessions)?

### Factor 3: Logistics (20% of score)
- Is it accessible via {transit} from {neighborhood or city}? (+1 if walkable)
- Is the time compatible with {name}'s schedule?
- Cost: {cost}
- Drop-in > multi-week commitment (unless it's a high-value cohort)

## Special Scoring Rules

- Events with **repeated cohort exposure** (classes, recurring meetups) get +1 bonus.
- Events with **structured conversation** (discussion prompts, partner rotation) get +1 bonus.
- **Subtract 3 points** for passive/spectator events with no social component.
- **Morning tolerance: {morning}** — {'score 1 for anything before 9 AM, -2 for 9-10 AM, -1 for 10 AM-noon' if morning == 'rarely' else 'no morning penalty' if morning == 'fine' else 'score 1 for anything before noon'}
- **Score 1** for events requiring more than {max_travel} travel on a weeknight.
{('- **Score 1** for events during: ' + blocked_times) if blocked_times else ''}
{('- **Identity eligibility**: ' + name + ' identifies as: ' + identity + '. Score 1 for events restricted to groups ' + subj.lower() + ' do' + ('es' if subj != 'They' else '') + ' not belong to.') if identity else ''}

## Output Format

For each event, return a JSON object with the "index" field matching the event's position in the input array (0-based):

{{
  "index": 0,
  "title": "Event title",
  "score": 8,
  "pitch": "One sentence explaining why this is a good match.",
  "tags": ["interest-tag", "format-tag", "logistics-tag"],
  "needs_companion": false,
  "needs_rsvp": true,
  "warnings": ["optional logistics concern"]
}}

Tag vocabulary:
- Interest tags: music, arts, tech, outdoors, gaming, social, food, books, comedy, improv, philosophy, science, dating, activism
- Format tags: recurring, one-off, class, discussion, performance, workshop, speed-dating, mixer
- Logistics tags: walkable, transit, drive-needed, free, paid, rsvp-required
- Social tags: small-group, large-group, structured-conversation, cohort, drop-in, needs-companion

## What NOT To Do

- Do not score generously out of politeness. A 5 is "maybe." A 7 is "seriously consider this." A 9 is "would regret missing this."
- Do not recommend events just because they're nearby.
- Do not explain reasoning at length. One pitch sentence, max two.
- Do not hallucinate details. If the description is vague, score conservatively and note "description unclear" in warnings."""

    return prompt


def _write_file(path: Path, content: str, description: str) -> None:
    """Write a file with overwrite confirmation."""
    if path.exists():
        if not _ask_yes_no(f"\n{path.name} already exists. Overwrite?", default=False):
            print(f"  Skipped {description}")
            return
    path.write_text(content)
    print(f"  Wrote {description} -> {path.name}")


def main() -> None:
    profile = collect_profile()
    sources = collect_sources()
    creds = collect_credentials()

    # --- Generate scoring prompt ---
    print("\n── GENERATING SCORING PROMPT ──\n")

    api_key = creds.get("ANTHROPIC_API_KEY", "")
    if api_key:
        print("Using Claude to generate your scoring prompt...")
        try:
            prompt_text = generate_prompt_with_claude(profile, api_key)
            print("  Generated successfully.")
        except Exception as e:
            print(f"  Claude generation failed ({e}), using template instead.")
            prompt_text = generate_prompt_from_template(profile)
    else:
        print("No Anthropic API key provided — using template to generate prompt.")
        print("You can re-run setup later with an API key for a better prompt.")
        prompt_text = generate_prompt_from_template(profile)

    # --- Write files ---
    print("\n── WRITING CONFIG FILES ──\n")

    _write_file(
        _ROOT / "scoring_prompt.txt",
        prompt_text,
        "scoring prompt",
    )

    config_data = {
        "city": profile.get("city", ""),
        "meetup_groups": sources["meetup_groups"],
        "newsletter_senders": sources["newsletter_senders"],
        "newsletter_sender_rules": sources["newsletter_sender_rules"],
    }
    _write_file(
        _ROOT / "config.yaml",
        yaml.dump(config_data, default_flow_style=False, sort_keys=False),
        "source config",
    )

    env_lines = []
    for key in ["ANTHROPIC_API_KEY", "GOOGLE_SHEET_ID", "GOOGLE_CREDENTIALS_FILE",
                 "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"]:
        val = creds.get(key, "")
        env_lines.append(f"{key}={val}")
    _write_file(
        _ROOT / ".env",
        "\n".join(env_lines) + "\n",
        "environment variables",
    )

    # --- Done ---
    print("\n" + "=" * 60)
    print("  Setup complete!")
    print("=" * 60)
    print()
    print("Next steps:")
    print("  1. Review scoring_prompt.txt and edit to taste")
    print("  2. Fill in any missing values in .env")
    print("  3. Run: python -m scraper.main")
    print()
    if not creds.get("GOOGLE_SHEET_ID"):
        print("  Note: You still need to set up Google Sheets.")
        print("  See README.md for instructions.")
        print()


if __name__ == "__main__":
    main()
