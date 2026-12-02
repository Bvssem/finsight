/** Tests for the TND money helpers. */
import {
  formatBalanceTnd,
  formatPercentFr,
  formatSignedTnd,
  formatTnd,
  parseAmountInput,
  toApiAmount,
} from "../utils/money";

const NBSP = "\u00A0";

describe("parseAmountInput", () => {
  it("accepts dot and French comma decimals", () => {
    expect(parseAmountInput("12.5")).toBe(12.5);
    expect(parseAmountInput("12,5")).toBe(12.5);
    expect(parseAmountInput("125.500")).toBe(125.5);
    expect(parseAmountInput(" 7 ")).toBe(7);
  });

  it("accepts up to three decimals only", () => {
    expect(parseAmountInput("0.001")).toBe(0.001);
    expect(parseAmountInput("1.2345")).toBeNull();
    expect(parseAmountInput("1,2345")).toBeNull();
  });

  it("rejects zero, negatives and non-numeric input", () => {
    expect(parseAmountInput("0")).toBeNull();
    expect(parseAmountInput("0,000")).toBeNull();
    expect(parseAmountInput("-5")).toBeNull();
    expect(parseAmountInput("abc")).toBeNull();
    expect(parseAmountInput("")).toBeNull();
    expect(parseAmountInput("12.5.6")).toBeNull();
  });

  it("rejects amounts above the API maximum", () => {
    expect(parseAmountInput("1000000000")).toBeNull();
    expect(parseAmountInput("999999999.999")).toBe(999999999.999);
  });
});

describe("toApiAmount", () => {
  it("formats with exactly three decimals and a dot", () => {
    expect(toApiAmount(12.5)).toBe("12.500");
    expect(toApiAmount(0.001)).toBe("0.001");
    expect(toApiAmount(1800)).toBe("1800.000");
  });
});

describe("formatTnd", () => {
  it("renders French formatting with non-breaking thousands spaces", () => {
    expect(formatTnd("125.500")).toBe(`125,500 TND`);
    expect(formatTnd(1250.5)).toBe(`1${NBSP}250,500 TND`);
    expect(formatTnd("999999999.999")).toBe(`999${NBSP}999${NBSP}999,999 TND`);
  });

  it("renders a dash for unparseable values", () => {
    expect(formatTnd("oops")).toBe("—");
  });
});

describe("formatSignedTnd", () => {
  it("prefixes expenses with minus and incomes with plus", () => {
    expect(formatSignedTnd("125.500", "expense")).toBe(`-${NBSP}125,500 TND`);
    expect(formatSignedTnd("1800.000", "income")).toBe(`+${NBSP}1${NBSP}800,000 TND`);
  });
});

describe("formatPercentFr", () => {
  it("renders ratios as French percentages with one decimal", () => {
    expect(formatPercentFr(0.7367)).toBe(`73,7${NBSP}%`);
    expect(formatPercentFr(0.2633)).toBe(`26,3${NBSP}%`);
    expect(formatPercentFr(1)).toBe(`100,0${NBSP}%`);
    expect(formatPercentFr(0)).toBe(`0,0${NBSP}%`);
  });

  it("renders a dash for non-finite values", () => {
    expect(formatPercentFr(Number.NaN)).toBe("—");
    expect(formatPercentFr(Number.POSITIVE_INFINITY)).toBe("—");
  });
});

describe("formatBalanceTnd", () => {
  it("renders positive balances like plain amounts", () => {
    expect(formatBalanceTnd("1064.249")).toBe(`1${NBSP}064,249 TND`);
    expect(formatBalanceTnd(0)).toBe(`0,000 TND`);
  });

  it("prefixes negative balances with a minus and a non-breaking space", () => {
    expect(formatBalanceTnd("-35.751")).toBe(`-${NBSP}35,751 TND`);
    expect(formatBalanceTnd(-1250.5)).toBe(`-${NBSP}1${NBSP}250,500 TND`);
  });

  it("renders a dash for unparseable values", () => {
    expect(formatBalanceTnd("oops")).toBe("—");
  });
});
