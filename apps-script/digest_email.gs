/**
 * Digest Email — sends a weekly HTML email with upcoming events.
 *
 * Set up a weekly time-driven trigger (Monday 8 AM) to run sendDigest().
 *
 * SETUP: Set your email address below.
 */

const DIGEST_EMAIL = ""; // your email address
const FILTERED_TAB_NAME = "Filtered Events";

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

function sendDigest() {
  if (!DIGEST_EMAIL) {
    Logger.log("No DIGEST_EMAIL configured");
    return;
  }

  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(FILTERED_TAB_NAME);
  if (!sheet) {
    Logger.log("No Filtered Events tab found");
    return;
  }

  const data = sheet.getDataRange().getValues();
  if (data.length <= 1) {
    Logger.log("No events to digest");
    return;
  }

  const today = new Date();
  today.setHours(0, 0, 0, 0);

  const endOfThisWeek = new Date(today);
  endOfThisWeek.setDate(today.getDate() + (7 - today.getDay())); // end of this Sun

  const endOfNextWeek = new Date(endOfThisWeek);
  endOfNextWeek.setDate(endOfNextWeek.getDate() + 7);

  const thisWeek = [];
  const nextWeek = [];
  let totalScanned = 0;

  for (let i = 1; i < data.length; i++) {
    const row = data[i];
    const dateStr = String(row[COL.DATE]);
    const score = parseInt(row[COL.AI_SCORE], 10);

    if (!dateStr || isNaN(score)) continue;
    totalScanned++;

    const eventDate = new Date(dateStr + "T00:00:00");
    if (eventDate < today) continue;

    const event = {
      title: String(row[COL.TITLE]),
      date: dateStr,
      time: String(row[COL.TIME]),
      endTime: String(row[COL.END_TIME]),
      location: String(row[COL.LOCATION]),
      address: String(row[COL.ADDRESS]),
      url: String(row[COL.URL]),
      score: score,
      pitch: String(row[COL.AI_PITCH]),
      tags: String(row[COL.TAGS]),
      needsRsvp: String(row[COL.NEEDS_RSVP]).toLowerCase() === "true",
      warnings: String(row[COL.WARNINGS]),
      cost: String(row[COL.COST]),
    };

    if (eventDate < endOfThisWeek) {
      thisWeek.push(event);
    } else if (eventDate < endOfNextWeek) {
      nextWeek.push(event);
    }
  }

  // Sort by score descending
  thisWeek.sort((a, b) => b.score - a.score);
  nextWeek.sort((a, b) => b.score - a.score);

  const highPriority = thisWeek.filter(e => e.score >= 8).length +
                       nextWeek.filter(e => e.score >= 8).length;
  const totalEvents = thisWeek.length + nextWeek.length;

  // Build email
  const mondayDate = formatDateShort(today);
  const subject = "\uD83D\uDCC5 Events \u2014 Week of " + mondayDate +
                  " (" + totalEvents + " events, " + highPriority + " high-priority)";

  let html = '<div style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 0 auto; color: #333;">';

  if (thisWeek.length > 0) {
    html += '<h2 style="border-bottom: 2px solid #333; padding-bottom: 4px;">THIS WEEK</h2>';
    html += renderEventList(thisWeek);
  } else {
    html += '<h2 style="border-bottom: 2px solid #333; padding-bottom: 4px;">THIS WEEK</h2>';
    html += '<p style="color: #888;">No events this week.</p>';
  }

  if (nextWeek.length > 0) {
    html += '<h2 style="border-bottom: 2px solid #333; padding-bottom: 4px; margin-top: 32px;">NEXT WEEK (PREVIEW)</h2>';
    html += renderEventList(nextWeek);
  }

  // Footer
  html += '<hr style="margin-top: 32px; border: none; border-top: 1px solid #ddd;">';
  html += '<p style="color: #888; font-size: 13px;">';
  html += '\uD83D\uDCCA ' + totalScanned + ' events in database, ' +
          totalEvents + ' upcoming, ' + highPriority + ' high-priority (8+)<br>';
  html += '\u2699\uFE0F <a href="' + SpreadsheetApp.getActiveSpreadsheet().getUrl() +
          '">Adjust preferences in Google Sheet</a>';
  html += '</p></div>';

  MailApp.sendEmail({
    to: DIGEST_EMAIL,
    subject: subject,
    htmlBody: html,
  });

  Logger.log("Digest sent: " + totalEvents + " events, " + highPriority + " high-priority");
}

function renderEventList(events) {
  let html = "";
  for (const e of events) {
    const isHighPriority = e.score >= 8;
    const star = isHighPriority ? "\u2B50 " : "";
    const scoreColor = isHighPriority ? "#c0392b" : "#7f8c8d";

    html += '<div style="margin-bottom: 24px; padding: 12px; background: ' +
            (isHighPriority ? "#fef9f9" : "#f9f9f9") +
            '; border-left: 4px solid ' +
            (isHighPriority ? "#c0392b" : "#bdc3c7") +
            '; border-radius: 4px;">';

    // Title line
    html += '<div style="font-size: 16px; font-weight: bold;">';
    html += star + '<span style="color: ' + scoreColor + ';">' + e.score + '/10</span> \u2014 ';
    html += escapeHtml(e.title);
    html += '</div>';

    // Date/time/location
    html += '<div style="color: #555; margin-top: 4px; font-size: 14px;">';
    html += formatEventDateTime(e.date, e.time, e.endTime);
    if (e.location) html += ' | ' + escapeHtml(e.location);
    html += '</div>';

    // Pitch
    if (e.pitch) {
      html += '<div style="margin-top: 8px; font-style: italic; color: #444; font-size: 14px;">';
      html += '"' + escapeHtml(e.pitch) + '"';
      html += '</div>';
    }

    // Badges
    const badges = [];
    if (e.needsRsvp) badges.push("\uD83C\uDFAB RSVP required");
    if (e.cost) badges.push("\uD83D\uDCB0 " + e.cost);
    if (e.warnings) badges.push("\u26A0\uFE0F " + e.warnings);

    if (badges.length > 0) {
      html += '<div style="margin-top: 6px; font-size: 13px; color: #888;">';
      html += badges.join(" &nbsp;\u00B7&nbsp; ");
      html += '</div>';
    }

    // Links
    html += '<div style="margin-top: 8px; font-size: 13px;">';
    if (e.url) {
      html += '<a href="' + e.url + '" style="color: #2980b9;">Event Page</a>';
    }
    html += '</div>';

    html += '</div>';
  }
  return html;
}

function formatEventDateTime(dateStr, timeStr, endTimeStr) {
  const date = new Date(dateStr + "T00:00:00");
  const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  let result = days[date.getDay()] + " " + months[date.getMonth()] + " " + date.getDate();

  if (timeStr) {
    result += ", " + formatTime12h(timeStr);
    if (endTimeStr) {
      result += "\u2013" + formatTime12h(endTimeStr);
    }
  }

  return result;
}

function formatTime12h(timeStr) {
  const parts = timeStr.split(":");
  let h = parseInt(parts[0], 10);
  const m = parts[1] || "00";
  const ampm = h >= 12 ? "PM" : "AM";
  if (h > 12) h -= 12;
  if (h === 0) h = 12;
  return h + ":" + m + " " + ampm;
}

function formatDateShort(date) {
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return months[date.getMonth()] + " " + date.getDate();
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
