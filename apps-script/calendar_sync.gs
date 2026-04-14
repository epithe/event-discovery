/**
 * Calendar Sync — reads Filtered Events tab and creates tentative Google Calendar events.
 *
 * Set up a daily time-driven trigger (e.g., 7 AM) to run syncCalendar().
 *
 * SETUP: Set your calendar ID below. Use "primary" for your default calendar,
 * or create a dedicated calendar and paste its ID.
 */

const CALENDAR_ID = "your-calendar-id-here";  // See README for setup instructions
const FILTERED_TAB = "Filtered Events";

// Column indices (0-based) matching ScoredEvent.sheet_headers() in scraper/models.py.
// WARNING: update this if you add, remove, or reorder columns in models.py.
const COL = {
  HASH: 0,
  SOURCE: 1,
  TITLE: 2,
  DATE: 3,
  TIME: 4,
  END_TIME: 5,
  LOCATION: 6,
  ADDRESS: 7,
  URL: 8,
  DESCRIPTION: 9,
  AI_SCORE: 10,
  AI_PITCH: 11,
  TAGS: 12,
  NEEDS_COMPANION: 13,
  NEEDS_RSVP: 14,
  COST: 15,
  WARNINGS: 16,
  CALENDAR_STATUS: 17,
  ADDED_DATE: 18,
};

function syncCalendar() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(FILTERED_TAB);
  if (!sheet) {
    Logger.log("No Filtered Events tab found");
    return;
  }

  const data = sheet.getDataRange().getValues();
  if (data.length <= 1) return; // header only

  const calendar = CalendarApp.getCalendarById(CALENDAR_ID);
  if (!calendar) {
    Logger.log("Calendar not found: " + CALENDAR_ID);
    return;
  }

  let created = 0;
  let skipped = 0;

  for (let i = 1; i < data.length; i++) {
    const row = data[i];
    const status = String(row[COL.CALENDAR_STATUS]).trim().toLowerCase();

    // Only sync events marked "tentative" that haven't been synced yet
    if (status !== "tentative") {
      skipped++;
      continue;
    }

    const title = String(row[COL.TITLE]);
    const dateVal = row[COL.DATE];
    const timeVal = row[COL.TIME];
    const endTimeVal = row[COL.END_TIME];
    const score = row[COL.AI_SCORE];
    const pitch = String(row[COL.AI_PITCH]);
    const location = String(row[COL.LOCATION]);
    const address = String(row[COL.ADDRESS]);
    const url = String(row[COL.URL]);
    const tags = String(row[COL.TAGS]);
    const needsRsvp = String(row[COL.NEEDS_RSVP]).toLowerCase() === "true";
    const warnings = String(row[COL.WARNINGS]);

    if (!dateVal || !title) {
      skipped++;
      continue;
    }

    // Skip rows where score is missing or non-numeric
    const numScoreCheck = parseInt(score, 10);
    if (isNaN(numScoreCheck)) {
      skipped++;
      continue;
    }

    // Parse start time
    const startDate = parseDateTime(dateVal, timeVal || "18:00");
    if (!startDate) {
      Logger.log("Could not parse date for: " + title);
      skipped++;
      continue;
    }

    // Parse end time (default: 2 hours after start)
    let endDate;
    if (endTimeVal) {
      endDate = parseDateTime(dateVal, endTimeVal);
      // Handle overnight events (e.g., 22:00–01:00) by bumping to next day
      if (endDate && endDate <= startDate) {
        endDate = new Date(endDate.getTime() + 24 * 60 * 60 * 1000);
      }
    }
    if (!endDate) {
      endDate = new Date(startDate.getTime() + 2 * 60 * 60 * 1000);
    }

    // Skip past events
    if (endDate < new Date()) {
      skipped++;
      continue;
    }

    // Check for duplicates — look for existing event with same title on same day
    const dayStart = new Date(startDate);
    dayStart.setHours(0, 0, 0, 0);
    const dayEnd = new Date(startDate);
    dayEnd.setHours(23, 59, 59, 999);
    const existing = calendar.getEvents(dayStart, dayEnd, { search: title });
    if (existing.length > 0) {
      // Already synced — mark as synced
      sheet.getRange(i + 1, COL.CALENDAR_STATUS + 1).setValue("synced");
      skipped++;
      continue;
    }

    // Build description
    const descParts = [];
    if (pitch) descParts.push(pitch);
    if (url) descParts.push("Event page: " + url);
    if (tags) descParts.push("Tags: " + tags);
    if (needsRsvp) descParts.push("⚠️ RSVP required");
    if (warnings) descParts.push("⚠️ " + warnings);
    const desc = descParts.join("\n\n");

    // Build calendar title with score
    const calTitle = "[" + score + "] " + title;

    // Create event
    const event = calendar.createEvent(calTitle, startDate, endDate, {
      location: address || location,
      description: desc,
    });

    // Color: red for 8+, yellow for 6-7
    const numScore = parseInt(score, 10);
    if (numScore >= 8) {
      event.setColor(CalendarApp.EventColor.RED);
    } else {
      event.setColor(CalendarApp.EventColor.YELLOW);
    }

    // Mark as synced in sheet
    sheet.getRange(i + 1, COL.CALENDAR_STATUS + 1).setValue("synced");
    created++;
  }

  Logger.log("Calendar sync complete: " + created + " created, " + skipped + " skipped");
}

function parseDateTime(dateVal, timeVal) {
  // Google Sheets may return Date objects or strings
  try {
    let year, month, day, hours, minutes;

    if (dateVal instanceof Date) {
      year = dateVal.getFullYear();
      month = dateVal.getMonth();
      day = dateVal.getDate();
    } else {
      const parts = String(dateVal).split("-");
      year = parseInt(parts[0], 10);
      month = parseInt(parts[1], 10) - 1;
      day = parseInt(parts[2], 10);
    }

    if (timeVal instanceof Date) {
      hours = timeVal.getHours();
      minutes = timeVal.getMinutes();
    } else {
      const timeParts = String(timeVal).split(":");
      hours = parseInt(timeParts[0], 10);
      minutes = parseInt(timeParts[1], 10);
    }

    return new Date(year, month, day, hours, minutes);
  } catch (e) {
    return null;
  }
}
