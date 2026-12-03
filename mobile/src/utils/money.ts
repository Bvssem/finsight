/**
 * TND money helpers — the dinar divides into 1000 millimes, so amounts carry
 * exactly 3 decimal places everywhere (input, wire format, display).
 *
 * Wire format with the API is a plain string like "125.500" (dot separator);
 * the French UI uses a comma ("125,500") and non-breaking thousands spaces.
 */

/** Maximum single amount accepted by the API. */
export const MAX_AMOUNT = 999999999.999;

/**
 * Parses user input into a number, accepting the French decimal comma or a
 * dot. Returns `null` when the input is not a valid amount with at most 3
 * decimals (never rounds silently).
 */
export function parseAmountInput(raw: string): number | null {
  const cleaned = raw.trim().replace(",", ".");
  if (cleaned === "") {
    return null;
  }
  if (!/^\d{1,9}(\.\d{1,3})?$/.test(cleaned)) {
    return null;
  }
  const value = Number(cleaned);
  if (!Number.isFinite(value) || value <= 0 || value > MAX_AMOUNT) {
    return null;
  }
  return value;
}

/** Formats a numeric amount for the API wire: exactly 3 decimals, dot separator. */
export function toApiAmount(value: number): string {
  return value.toFixed(3);
}

/**
 * Parses a SIGNED user input (opening balances) into a number, accepting the
 * French decimal comma or a dot. Unlike `parseAmountInput`, zero and negative
 * values are valid (overdrafts); at most 3 decimals, never rounded silently.
 */
export function parseSignedAmountInput(raw: string): number | null {
  const cleaned = raw.trim().replace(",", ".");
  if (cleaned === "") {
    return null;
  }
  if (!/^-?\d{1,9}(\.\d{1,3})?$/.test(cleaned)) {
    return null;
  }
  const value = Number(cleaned);
  if (!Number.isFinite(value) || Math.abs(value) > MAX_AMOUNT) {
    return null;
  }
  return value;
}

/** Non-breaking space used as the French thousands separator. */
const NBSP = "\u00A0";

/**
 * Formats an amount (API string or number) for the French UI:
 * `"1 250,500 TND"` (non-breaking space between thousands groups).
 */
export function formatTnd(amount: string | number): string {
  const value = typeof amount === "number" ? amount : Number(amount);
  if (!Number.isFinite(value)) {
    return "—";
  }
  const fixed = value.toFixed(3);
  const [intPart, decimals] = fixed.split(".");
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  return `${grouped},${decimals} TND`;
}

/** Signed French display for a transaction row: `- 125,500 TND` / `+ 1 800,000 TND`. */
export function formatSignedTnd(amount: string | number, type: "income" | "expense"): string {
  const sign = type === "expense" ? "-" : "+";
  return `${sign}\u00A0${formatTnd(amount)}`;
}

/**
 * Formats a ratio (0-1) as a French percentage with one decimal:
 * 0.5882 -> "58,8 %" (comma separator, space before the % sign).
 */
export function formatPercentFr(ratio: number): string {
  if (!Number.isFinite(ratio)) {
    return "—";
  }
  return `${(ratio * 100).toFixed(1).replace(".", ",")}\u00A0%`;
}

/**
 * Formats a balance (income minus expense) for the dashboard, prefixing a
 * minus sign and a non-breaking space when negative: "- 35,751 TND".
 */
export function formatBalanceTnd(amount: string | number): string {
  const value = typeof amount === "number" ? amount : Number(amount);
  if (!Number.isFinite(value)) {
    return "—";
  }
  if (value < 0) {
    return `-\u00A0${formatTnd(-value)}`;
  }
  return formatTnd(value);
}
