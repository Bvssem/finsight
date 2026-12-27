/** ExpenseReportsScreen tests: filters, cards, pagination, navigation. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { fetchExpenseReports, type ExpenseReportFilters } from "../api/expenseReports";
import type { ExpenseReportItem, ExpenseReportList } from "../api/types";
import type { ExpenseReportsNavigationProp } from "../navigation/types";
import { ExpenseReportsScreen } from "../screens/expenseReports/ExpenseReportsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/expenseReports", () => ({
  fetchExpenseReports: jest.fn(),
  fetchExpenseReport: jest.fn(),
  createExpenseReport: jest.fn(),
  updateExpenseReport: jest.fn(),
  deleteExpenseReport: jest.fn(),
  submitExpenseReport: jest.fn(),
  downloadExpenseReportPdf: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchExpenseReports);
const navigation = {
  navigate: jest.fn(),
  goBack: jest.fn(),
} as unknown as ExpenseReportsNavigationProp;

function report(overrides: Partial<ExpenseReportItem> = {}): ExpenseReportItem {
  return {
    id: "rep-1",
    title: "Déplacements Tunis — décembre",
    period: "2026-12",
    status: "draft",
    transactionCount: 2,
    total: "56.000",
    createdAt: "2026-12-10T09:00:00Z",
    updatedAt: "2026-12-10T09:00:00Z",
    version: 1,
    submittedAt: null,
    decidedAt: null,
    decidedBy: null,
    rejectionReason: null,
    transactions: null,
    ...overrides,
  };
}

function listing(items: ExpenseReportItem[], totalPages = 1): ExpenseReportList {
  return { items, page: 1, pageSize: 20, total: items.length, totalPages };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ExpenseReportsScreen navigation={navigation} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("ExpenseReportsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    jest.mocked(navigation.navigate).mockReset();
  });

  it("renders the report cards with status badges and totals", async () => {
    mockedFetch.mockResolvedValue(
      listing([
        report(),
        report({
          id: "rep-2",
          title: "Note approuvée",
          status: "approved",
          period: null,
          total: "12.000",
          transactionCount: 1,
        }),
      ]),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Déplacements Tunis — décembre")).toBeOnTheScreen();
    });
    expect(getByText("Brouillon")).toBeOnTheScreen();
    expect(getByText("Approuvée")).toBeOnTheScreen();
    expect(getByText("56,000 TND")).toBeOnTheScreen();
    expect(getByText("12,000 TND")).toBeOnTheScreen();
    expect(getByText(/2 transaction\(s\)/)).toBeOnTheScreen();
    expect(getByText(/Sans période/)).toBeOnTheScreen();
  });

  it("filters by status when a chip is pressed", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledWith({ page: 1 });
    });
    await user.press(getByRole("button", { name: "Rejetées" }));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledWith({ status: "rejected", page: 1 });
    });
  });

  it("shows the empty state", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Aucune note de frais")).toBeOnTheScreen();
    });
    expect(getByText("Regroupez vos dépenses dans une note de frais.")).toBeOnTheScreen();
  });

  it("loads the next page with Charger plus", async () => {
    // Each page returns its own report (a shared mockResolvedValue would
    // duplicate keys in the flat-mapped list).
    mockedFetch.mockImplementation((filters: ExpenseReportFilters | undefined) =>
      Promise.resolve(
        listing(
          filters?.page === 1 ? [report()] : [report({ id: "rep-2", title: "Note page 2" })],
          2,
        ),
      ),
    );
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Charger plus" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Charger plus" }));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledWith({ page: 2 });
    });
    await waitFor(() => {
      expect(getByRole("button", { name: "Note page 2" })).toBeOnTheScreen();
    });
  });

  it("opens the detail on card press and the form on the create button", async () => {
    mockedFetch.mockResolvedValue(listing([report()]));
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Déplacements Tunis — décembre")).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Nouvelle note de frais" }));
    expect(navigation.navigate).toHaveBeenCalledWith("ExpenseReportForm");

    await user.press(getByRole("button", { name: "Déplacements Tunis — décembre" }));
    expect(navigation.navigate).toHaveBeenCalledWith("ExpenseReportDetail", { reportId: "rep-1" });
  });
});
