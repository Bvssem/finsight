/** ReportsScreen tests: month navigation, totals, category lines, PDF export. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { downloadExpenseReportPdf, fetchExpenseReport } from "../api/reports";
import type { ExpenseReport } from "../api/types";
import { ReportsScreen } from "../screens/reports/ReportsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";
import { currentMonthKey, monthTitleFr } from "../utils/dates";

jest.mock("expo-file-system", () => ({
  File: jest.fn().mockImplementation(() => ({ write: jest.fn(async () => undefined) })),
  Paths: { cache: "/mock-cache" },
}));

jest.mock("../api/reports", () => ({
  fetchExpenseReport: jest.fn(),
  downloadExpenseReportPdf: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchExpenseReport);
const mockedDownload = jest.mocked(downloadExpenseReportPdf);

function report(overrides: Partial<ExpenseReport> = {}): ExpenseReport {
  return {
    month: "2026-12",
    monthTitle: "décembre 2026",
    currency: "TND",
    period: { dateFrom: "2026-12-01T00:00:00Z", dateTo: "2027-01-01T00:00:00Z" },
    total: "175.500",
    count: 4,
    categories: [
      {
        categoryId: "cat-1",
        name: "Alimentation",
        color: "#1E90FF",
        count: 2,
        total: "100.500",
        share: 0.5726,
      },
      {
        categoryId: "cat-2",
        name: "Transport",
        color: "#10B981",
        count: 1,
        total: "45.000",
        share: 0.2564,
      },
      {
        categoryId: null,
        name: "Sans catégorie",
        color: "#64748B",
        count: 1,
        total: "30.000",
        share: 0.1709,
      },
    ],
    generatedAt: "2026-12-03T12:00:00Z",
    ...overrides,
  };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ReportsScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("ReportsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders the monthly totals and category lines", async () => {
    const month = currentMonthKey();
    mockedFetch.mockResolvedValue(report({ month, monthTitle: monthTitleFr(month) }));
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("175,500 TND")).toBeOnTheScreen();
    });
    expect(getByText("4 transaction(s)")).toBeOnTheScreen();
    expect(getByText("Alimentation")).toBeOnTheScreen();
    expect(getByText("57,3 %")).toBeOnTheScreen();
    expect(getByText("Sans catégorie")).toBeOnTheScreen();
    expect(mockedFetch).toHaveBeenCalledWith(month);
  });

  it("shows the empty state for a month without expenses", async () => {
    const month = currentMonthKey();
    mockedFetch.mockResolvedValue(
      report({
        month,
        monthTitle: monthTitleFr(month),
        total: "0.000",
        count: 0,
        categories: [],
      }),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Aucune dépense")).toBeOnTheScreen();
    });
    expect(getByText("Aucune dépense enregistrée sur ce mois.")).toBeOnTheScreen();
  });

  it("navigates to the previous month and reloads the report", async () => {
    mockedFetch.mockResolvedValue(report());
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Mois précédent" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Mois précédent" }));

    await waitFor(() => {
      const calls = mockedFetch.mock.calls.map((call) => call[0]);
      // Second call is for the previous month of the (mocked) current one.
      expect(calls.length).toBeGreaterThanOrEqual(2);
    });
    expect(getByRole("button", { name: "Mois suivant" })).toBeOnTheScreen();
  });

  it("exports the PDF and confirms the saved file", async () => {
    const month = currentMonthKey();
    mockedFetch.mockResolvedValue(report({ month, monthTitle: monthTitleFr(month) }));
    mockedDownload.mockResolvedValue({
      bytes: new ArrayBuffer(8),
      filename: `rapport-depenses-${month}.pdf`,
    });
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Exporter en PDF" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Exporter en PDF" }));

    await waitFor(() => {
      expect(mockedDownload).toHaveBeenCalledWith(month);
    });
    await waitFor(() => {
      expect(getByText(`PDF enregistré : rapport-depenses-${month}.pdf`)).toBeOnTheScreen();
    });
  });
});
