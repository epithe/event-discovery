# Setup Guide

You can set this up incrementally. Start with Layer 1 to get scored events in a spreadsheet, then add calendar sync, newsletter scraping, digest emails, and automated scheduling as you go.

## Layer 1: Scored events in a spreadsheet

This is the minimum setup. You'll get a Google Sheet with events scored and filtered for your interests.

### 1. Get an Anthropic API key

Sign up at [console.anthropic.com](https://console.anthropic.com/) and create an API key.

### 2. Set up Google Sheets

You need a Google Cloud service account so the scraper can write to a Sheet.

1. Go to [console.cloud.google.com](https://console.cloud.google.com/)
2. Create a new project (or use an existing one)
3. Go to **APIs & Services > Library**, search for "Google Sheets API", and enable it
4. Go to **IAM & Admin > Service Accounts** and click **Create Service Account**
5. Give it a name (e.g., "event-scraper"), skip optional fields, click **Done**
6. Click on the service account, go to the **Keys** tab, click **Add Key > Create new key > JSON**
7. Save the downloaded file as `service_account.json` in this project directory
8. Create a new Google Sheet
9. Share the Sheet with the service account email (it looks like `name@project.iam.gserviceaccount.com`) — give it **Editor** access
10. Copy the Sheet ID from the URL: `https://docs.google.com/spreadsheets/d/{THIS_PART}/edit`

### 3. Configure

Run the setup wizard:

```bash
pip install -r requirements.txt
python -m scraper.wizard
```

The wizard asks about your interests, schedule, and preferences, then generates your config files. If you provide your Anthropic API key during setup, it uses Claude to generate a high-quality scoring prompt tailored to your answers. Without a key, it falls back to a basic template — functional, but much less nuanced. **Getting your API key first is recommended.**

Or configure manually:

- Copy `config.example.yaml` to `config.yaml` and add your city and Meetup group slugs
- Copy `scoring_prompt.example.txt` to `scoring_prompt.txt` and customize it
- Copy `.env.example` to `.env` and fill in your API key, Sheet ID, and credentials path

### 4. Run

```bash
python -m scraper.main
```

The scraper creates four tabs in your Sheet automatically:

- **Raw Events** — everything scraped (for dedup tracking)
- **Filtered Events** — events scoring 6+ with AI pitch, tags, and metadata
- **Archive** — past events (moved automatically)
- **Config** — optional fallback for the scoring prompt

## Layer 2: Add calendar sync

This is the big payoff — matching events show up on your Google Calendar as tentative events, color-coded by score (red for 8+, yellow for 6-7).

1. In Google Calendar, create a new calendar (e.g., "Events to Consider")
2. Go to the calendar's **Settings > Integrate calendar** and copy the Calendar ID
3. In your Google Sheet, go to **Extensions > Apps Script**
4. Copy the contents of `apps-script/calendar_sync.gs` and `apps-script/digest_email.gs` into the script editor (both files go in the same project)
5. In `calendar_sync.gs`, replace `"your-calendar-id-here"` with your Calendar ID
6. Go to **Triggers** (clock icon) and add a trigger: run `syncCalendar` daily (e.g., 7 AM)

New events appear on your calendar within a day of being scraped. Delete or decline the ones you're not interested in.

## Layer 3: Add newsletter scraping

The newsletter scraper connects to a Gmail inbox via IMAP, reads unread emails, and uses Claude to extract events from them.

1. Create a dedicated Gmail address for newsletter subscriptions (recommended) or use an existing one
2. In that Google account, go to [myaccount.google.com](https://myaccount.google.com/) > **Security**
3. Enable **2-Step Verification** if not already on
4. Go to **Security > 2-Step Verification > App passwords** and generate one for "Mail"
5. Add to your `.env`:
   ```
   GMAIL_ADDRESS=your-events-email@gmail.com
   GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx
   ```
6. Subscribe to local event newsletters with this email address
7. Optionally add sender names to `config.yaml` for friendlier source labels in your sheet

## Layer 4: Add digest emails

Get a weekly email summarizing your upcoming events, sorted by score.

1. In the same Apps Script project from Layer 2, set `DIGEST_EMAIL` in `digest_email.gs` to your email address
2. Add another trigger: run `sendDigest` weekly (e.g., Monday 8 AM)

## Layer 5: Deploy with GitHub Actions

Run the scraper automatically on a schedule instead of manually:

1. Fork this repo
2. Go to **Settings > Secrets and variables > Actions** and add these secrets:
   - `ANTHROPIC_API_KEY`
   - `GOOGLE_CREDENTIALS_JSON` (paste the entire contents of your service account JSON file)
   - `GOOGLE_SHEET_ID`
   - `GMAIL_ADDRESS` (optional)
   - `GMAIL_APP_PASSWORD` (optional)
3. The workflow runs Thursday and Sunday at 10 AM ET, or trigger it manually from the **Actions** tab

Note: `config.yaml` and `scoring_prompt.txt` are committed to the repo, so they'll be available in the GitHub Actions environment. If you'd rather keep your scoring prompt private, you can paste it into the Sheet's Config tab instead (key: `scoring_prompt`) and remove the file.
