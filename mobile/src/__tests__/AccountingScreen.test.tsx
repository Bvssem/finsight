/** AccountingScreen tests: statements rendering, year nav, Excel exports. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import {
  downloadAccountingXlsx,
  fetchBalanceSheet,
  fetchIncomeStatement,
  fetchVatSummary,
} from "../api/accounting";
import type { BalanceSheet, IncomeStatement, VatSummary } from "../api/types";
import { AccountingScreen } from "../screens/accounting/AccountingScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("expo-file-system", () => ({
  File: jest.fn().mockImplementation(() => ({ write: jest.fn(async () => undefined) })),
  Paths: { cache: "/mock-cache" },
}));

jest.mock("../api/accounting", () => ({
  fetchLedgerAccounts: jest.fn(),
  createJournalEntry: jest.fn(),
  fetchJournalEntries: jest.fn(),
  fetchBalanceSheet: jest.fn(),
  fetchIncomeStatement: jest.fn(),
  fetchVatSummary: jest.fn(),
  downloadAccountingXlsx: jest.fn(),
}));

const mockedBalance = jest.mocked(fetchBalanceSheet);
const mockedIncome = jest.mocked(fetchIncomeStatement);
const mockedVat = jest.mocked(fetchVatSummary);
const mockedDownload = jest.mocked(downloadAccountingXlsx);

function balance(): BalanceSheet {
  return {
    month: "2026-12",
    monthTitle: "décembre 2026",
    currency: "TND",
    period: { dateFrom: "2026-12-01T00:00:00Z", dateTo: "2027-01-01T00:00:00Z" },
    assets: [{ code: "532", name: "Banques", balance: "1119.000" }],
    liabilities: [{ code: "401", name: "Fournisseurs", balance: "226.000" }],
    equity: [{ code: "101", name: "Capital", balance: "1000.000" }],
    result: { income: "100.000", expenses: "200.000", net: "-100.000" },
    totals: {
      assets: "1119.000",
      liabilities: "226.000",
      equity: "1000.000",
      liabilitiesAndEquity: "1119.000",
    },
    balanced: true,
  };
}

function income(): IncomeStatement {
  return {
    year: new Date().getFullYear(),
    currency: "TND",
    period: { dateFrom: "2026-01-01T00:00:00Z", dateTo: "2027-01-01T00:00:00Z" },
    income: [{ code: "706", name: "Ventes et prestations", balance: "100.000" }],
    expenses: [{ code: "601", name: "Achats", balance: "200.000" }],
    totals: { income: "100.000", expenses: "200.000", net: "-100.000" },
  };
}

function vat(): VatSummary {
  return {
    year: new Date().getFullYear(),
    currency: "TND",
    period: { dateFrom: "2026-01-01T00:00:00Z", dateTo: "2027-01-01T00:00:00Z" },
    rates: [
      {
        rate: 19,
        baseCollected: "100.000",
        vatCollected: "19.000",
        baseDeductible: "0.000",
        vatDeductible: "0.000",
      },
    ],
    quarters: [
      { quarter: 1, collected: "19.000", deductible: "0.000", payable: "19.000" },
      { quarter: 2, collected: "0.000", deductible: "26.000", payable: "-26.000" },
      { quarter: 3, collected: "0.000", deductible: "0.000", payable: "0.000" },
      { quarter: 4, collected: "0.000", deductible: "0.000", payable: "0.000" },
    ],
    totals: { collected: "19.000", deductible: "26.000", payable: "-7.000" },
  };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <AccountingScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("AccountingScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedBalance.mockResolvedValue(balance());
    mockedIncome.mockResolvedValue(income());
    mockedVat.mockResolvedValue(vat());
  });

  it("renders the statements of the current year", async () => {
    const { getByText, getAllByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("100,000 TND")).toBeOnTheScreen();
    });
    expect(getByText("200,000 TND")).toBeOnTheScreen();
    expect(getByText("-100,000 TND")).toBeOnTheScreen();
    expect(getAllByText("1\u00A0119,000 TND").length).toBe(2); // actif + passif
    expect(getByText("Équilibre vérifié : actif = passif")).toBeOnTheScreen();
    expect(getByText("T1")).toBeOnTheScreen();
    expect(getByText("19,000 TND")).toBeOnTheScreen();
  });

  it("navigates to the previous year and reloads the income statement", async () => {
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Année précédente" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Année précédente" }));

    await waitFor(() => {
      const years = mockedIncome.mock.calls.map((call) => call[0]);
      expect(years).toContain(new Date().getFullYear() - 1);
    });
  });

  it("exports the balance sheet as Excel", async () => {
    mockedDownload.mockResolvedValue({
      bytes: new ArrayBuffer(8),
      filename: "bilan-2026-12.xlsx",
    });
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Exporter le bilan (Excel)" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Exporter le bilan (Excel)" }));

    await waitFor(() => {
      expect(mockedDownload).toHaveBeenCalledWith(
        "bilan",
        new Date().getFullYear(),
        expect.any(String),
      );
    });
    await waitFor(() => {
      expect(getByText(/Excel enregistré/)).toBeOnTheScreen();
    });
  });
});
