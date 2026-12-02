/**
 * Date helpers for the French UI. Transaction dates are "date-only" semantics
 * carried as ISO strings at UTC midnight ("2026-12-01T00:00:00Z"); all
 * formatting below is UTC-based so display is deterministic on any device.
 */

const MONTHS_FR = [
  "janv.",
  "févr.",
  "mars",
  "avr.",
  "mai",
  "juin",
  "juil.",
  "août",
  "sept.",
  "oct.",
  "nov.",
  "déc.",
] as const;

/** Formats an ISO date for a list row: "1 déc. 2026". */
export function formatDateFr(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return `${date.getUTCDate()} ${MONTHS_FR[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
}

/** True when `raw` is a real calendar date in DD/MM/YYYY form. */
export function isValidFrDate(raw: string): boolean {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(raw.trim());
  if (match === null) {
    return false;
  }
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  if (month < 1 || month > 12 || year < 1900 || year > 2999) {
    return false;
  }
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
  return day >= 1 && day <= daysInMonth;
}

/** Converts DD/MM/YYYY input to the API wire format (UTC midnight). */
export function frDateToIso(raw: string): string {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(raw.trim());
  if (match === null) {
    throw new Error(`Invalid French date: ${raw}`);
  }
  const day = match[1];
  const month = match[2];
  const year = match[3];
  return `${year}-${month}-${day}T00:00:00Z`;
}

/** Today's date on the device, preformatted for the date field: DD/MM/YYYY. */
export function todayFrDate(): string {
  const now = new Date();
  const day = String(now.getDate()).padStart(2, "0");
  const month = String(now.getMonth() + 1).padStart(2, "0");
  return `${day}/${month}/${now.getFullYear()}`;
}

/**
 * Short French label for a "YYYY-MM" month key (as returned by the stats
 * endpoint): "juil. 26". The two-digit year disambiguates 12-month windows
 * that span a year boundary.
 */
export function monthLabelFr(monthKey: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(monthKey);
  if (match === null) {
    return monthKey;
  }
  const year = match[1];
  const monthIndex = Number(match[2]) - 1;
  if (monthIndex < 0 || monthIndex > 11) {
    return monthKey;
  }
  return `${MONTHS_FR[monthIndex]} ${year.slice(2)}`;
}
