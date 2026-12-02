/** Tests for the French date helpers. */
import { formatDateFr, frDateToIso, isValidFrDate, monthLabelFr } from "../utils/dates";

describe("isValidFrDate", () => {
  it("accepts real calendar dates in DD/MM/YYYY", () => {
    expect(isValidFrDate("01/12/2026")).toBe(true);
    expect(isValidFrDate("29/02/2024")).toBe(true); // leap year
    expect(isValidFrDate("31/01/2026")).toBe(true);
  });

  it("rejects impossible dates", () => {
    expect(isValidFrDate("29/02/2023")).toBe(false); // not a leap year
    expect(isValidFrDate("31/04/2026")).toBe(false); // April has 30 days
    expect(isValidFrDate("32/01/2026")).toBe(false);
    expect(isValidFrDate("00/12/2026")).toBe(false);
    expect(isValidFrDate("10/13/2026")).toBe(false);
  });

  it("rejects malformed input", () => {
    expect(isValidFrDate("2026-12-01")).toBe(false);
    expect(isValidFrDate("1/12/2026")).toBe(false);
    expect(isValidFrDate("")).toBe(false);
    expect(isValidFrDate("01/12/1899")).toBe(false); // below the year range
  });
});

describe("frDateToIso", () => {
  it("converts to UTC-midnight ISO strings", () => {
    expect(frDateToIso("01/12/2026")).toBe("2026-12-01T00:00:00Z");
    expect(frDateToIso("15/02/2027")).toBe("2027-02-15T00:00:00Z");
  });
});

describe("formatDateFr", () => {
  it("formats ISO dates with French month abbreviations", () => {
    expect(formatDateFr("2026-12-01T00:00:00Z")).toBe("1 déc. 2026");
    expect(formatDateFr("2027-02-15T00:00:00Z")).toBe("15 févr. 2027");
    expect(formatDateFr("2026-07-04T00:00:00Z")).toBe("4 juil. 2026");
  });

  it("returns the raw value for unparseable dates", () => {
    expect(formatDateFr("not-a-date")).toBe("not-a-date");
  });
});

describe("round trip", () => {
  it("DD/MM/YYYY -> ISO -> display", () => {
    const iso = frDateToIso("09/11/2026");
    expect(formatDateFr(iso)).toBe("9 nov. 2026");
  });
});

describe("monthLabelFr", () => {
  it("formats YYYY-MM keys with the French month and a two-digit year", () => {
    expect(monthLabelFr("2026-07")).toBe("juil. 26");
    expect(monthLabelFr("2026-01")).toBe("janv. 26");
    expect(monthLabelFr("2027-12")).toBe("déc. 27");
    expect(monthLabelFr("2026-09")).toBe("sept. 26");
  });

  it("returns the raw key for malformed or out-of-range input", () => {
    expect(monthLabelFr("2026-13")).toBe("2026-13");
    expect(monthLabelFr("2026-00")).toBe("2026-00");
    expect(monthLabelFr("juillet")).toBe("juillet");
    expect(monthLabelFr("")).toBe("");
  });
});
