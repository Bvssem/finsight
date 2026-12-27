/**
 * ExpenseReportFormScreen tests: transaction picker, live total, validation,
 * create + edit (with the rejected-reopen hint) and the two-press delete.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import {
  createExpenseReport,
  deleteExpenseReport,
  fetchExpenseReport,
  updateExpenseReport,
} from "../api/expenseReports";
import { fetchTransactions } from "../api/transactions";
import type { ExpenseReportItem, Transaction, TransactionList } from "../api/types";
import type { ExpenseReportFormScreenProps } from "../navigation/types";
import { ExpenseReportFormScreen } from "../screens/expenseReports/ExpenseReportFormScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("expo-file-system", () => ({
  File: jest.fn().mockImplementation(() => ({ write: jest.fn(async () => undefined) })),
  Paths: { cache: "/mock-cache" },
}));

jest.mock("../api/expenseReports", () => ({
  fetchExpenseReports: jest.fn(),
  fetchExpenseReport: jest.fn(),
  createExpenseReport: jest.fn(),
  updateExpenseReport: jest.fn(),
  deleteExpenseReport: jest.fn(),
  submitExpenseReport: jest.fn(),
  downloadExpenseReportPdf: jest.fn(),
}));

jest.mock("../api/transactions", () => ({
  fetchTransactions: jest.fn(),
  fetchTransaction: jest.fn(),
  createTransaction: jest.fn(),
  updateTransaction: jest.fn(),
  deleteTransaction: jest.fn(),
}));

const mockedFetchReport = jest.mocked(fetchExpenseReport);
const mockedCreate = jest.mocked(createExpenseReport);
const mockedUpdate = jest.mocked(updateExpenseReport);
const mockedDelete = jest.mocked(deleteExpenseReport);
const mockedFetchTransactions = jest.mocked(fetchTransactions);

const navigation = {
  navigate: jest.fn(),
  goBack: jest.fn(),
} as unknown as ExpenseReportFormScreenProps["navigation"];

function transaction(overrides: Partial<Transaction> = {}): Transaction {
  return {
    id: "tx-1",
    type: "expense",
    amount: "45.505",
    currency: "TND",
    category: {
      id: "cat-1",
      name: "Alimentation",
      kind: "expense",
      color: "#F59E0B",
      createdAt: "2026-11-01T00:00:00Z",
      version: 1,
    },
    account: null,
    note: "Déjeuner client",
    date: "2026-12-03T00:00:00Z",
    createdAt: "2026-12-03T00:00:00Z",
    version: 1,
    scope: null,
    latitude: null,
    longitude: null,
    ...overrides,
  };
}

function transactionsList(items: Transaction[]): TransactionList {
  return { items, page: 1, pageSize: 20, total: items.length, totalPages: 1 };
}

function detail(overrides: Partial<ExpenseReportItem> = {}): ExpenseReportItem {
  return {
    id: "rep-1",
    title: "Déplacements Tunis",
    period: "2026-12",
    status: "draft",
    transactionCount: 1,
    total: "45.505",
    createdAt: "2026-12-10T09:00:00Z",
    updatedAt: "2026-12-10T09:00:00Z",
    version: 1,
    submittedAt: null,
    decidedAt: null,
    decidedBy: null,
    rejectionReason: null,
    transactions: [
      {
        id: "tx-1",
        date: "2026-12-03T00:00:00Z",
        amount: "45.505",
        note: "Déjeuner client",
        category: "Alimentation",
        categoryColor: "#F59E0B",
        missing: false,
      },
    ],
    ...overrides,
  };
}

async function renderScreen(props: Partial<ExpenseReportFormScreenProps> = {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const screenProps = {
    navigation,
    route: { params: undefined } as ExpenseReportFormScreenProps["route"],
    ...props,
  };
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ExpenseReportFormScreen {...screenProps} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("ExpenseReportFormScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    jest.mocked(navigation.goBack).mockReset();
    mockedFetchTransactions.mockResolvedValue(
      transactionsList([
        transaction(),
        transaction({ id: "tx-2", amount: "5.000", note: "Métro", date: "2026-12-04T00:00:00Z" }),
      ]),
    );
  });

  it("renders the expense picker and updates the live total on selection", async () => {
    const user = userEvent.setup();
    const { getByText, getByRole, getAllByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Déjeuner client")).toBeOnTheScreen();
    });
    expect(getByText("Métro")).toBeOnTheScreen();
    // Nothing selected yet.
    expect(getByText(/0 transaction\(s\)/)).toBeOnTheScreen();

    await user.press(getByRole("button", { name: "Déjeuner client" }));
    await waitFor(() => {
      expect(getByText(/1 transaction\(s\)/)).toBeOnTheScreen();
    });
    // The picker row shows the amount too, so the selected total matches
    // alongside it.
    expect(getAllByText(/45,505 TND/).length).toBeGreaterThanOrEqual(2);

    await user.press(getByRole("button", { name: "Métro" }));
    await waitFor(() => {
      expect(getByText(/50,505 TND/)).toBeOnTheScreen();
    });
    await waitFor(() => {
      expect(getByText(/2 transaction\(s\)/)).toBeOnTheScreen();
    });
  });

  it("refuses to submit without a transaction", async () => {
    const user = userEvent.setup();
    const { getByRole, getByLabelText, getByText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Déjeuner client")).toBeOnTheScreen();
    });

    await user.type(getByLabelText("Titre"), "Note sans dépense");
    await user.press(getByRole("button", { name: "Créer le brouillon" }));

    await waitFor(() => {
      expect(getByText("Sélectionnez au moins une dépense")).toBeOnTheScreen();
    });
    expect(mockedCreate).not.toHaveBeenCalled();
  });

  it("creates a draft with the selected transactions and the period", async () => {
    mockedCreate.mockResolvedValue(detail());
    const user = userEvent.setup();
    const { getByRole, getByText, getByLabelText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Déjeuner client")).toBeOnTheScreen();
    });

    await user.type(getByLabelText("Titre"), "Déplacements Tunis");
    await user.press(getByRole("button", { name: "Déjeuner client" }));
    await user.press(getByRole("button", { name: "Ajouter une période" }));
    await user.press(getByRole("button", { name: "Créer le brouillon" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith({
        title: "Déplacements Tunis",
        period: expect.any(String),
        transactionIds: ["tx-1"],
      });
    });
    await waitFor(() => {
      expect(navigation.goBack).toHaveBeenCalled();
    });
    expect(getByText(/Total sélectionné/)).toBeOnTheScreen();
  });

  it("pre-selects the report's transactions in edit mode and updates", async () => {
    mockedFetchReport.mockResolvedValue(detail());
    mockedUpdate.mockResolvedValue(detail({ title: "Renommée", version: 2 }));
    const user = userEvent.setup();
    const { getByRole, getByDisplayValue, getByText } = await renderScreen({
      route: { params: { reportId: "rep-1" } } as ExpenseReportFormScreenProps["route"],
    });

    // Wait for the pre-filled form.
    await waitFor(() => {
      expect(getByDisplayValue("Déplacements Tunis")).toBeOnTheScreen();
    });
    await waitFor(() => {
      expect(getByText(/1 transaction\(s\)/)).toBeOnTheScreen();
    });

    await user.press(getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith("rep-1", {
        title: "Déplacements Tunis",
        period: "2026-12",
        transactionIds: ["tx-1"],
      });
    });
    await waitFor(() => {
      expect(navigation.goBack).toHaveBeenCalled();
    });
  });

  it("shows the reopen hint when editing a rejected report", async () => {
    mockedFetchReport.mockResolvedValue(
      detail({ status: "rejected", rejectionReason: "Justificatif manquant" }),
    );
    const { getByText, queryByRole } = await renderScreen({
      route: { params: { reportId: "rep-1" } } as ExpenseReportFormScreenProps["route"],
    });

    await waitFor(() => {
      expect(getByText("Modifier cette note rejetée la rouvrira en brouillon.")).toBeOnTheScreen();
    });
    // A rejected report cannot be deleted directly (only drafts can).
    expect(queryByRole("button", { name: "Supprimer la note" })).toBeNull();
  });

  it("deletes a draft after a two-press confirmation", async () => {
    mockedFetchReport.mockResolvedValue(detail());
    mockedDelete.mockResolvedValue(undefined);
    const user = userEvent.setup();
    const { getByRole } = await renderScreen({
      route: { params: { reportId: "rep-1" } } as ExpenseReportFormScreenProps["route"],
    });

    await waitFor(() => {
      expect(getByRole("button", { name: "Supprimer la note" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Supprimer la note" }));
    // First press only arms.
    expect(mockedDelete).not.toHaveBeenCalled();
    await user.press(getByRole("button", { name: "Confirmer la suppression" }));

    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("rep-1");
    });
    await waitFor(() => {
      expect(navigation.goBack).toHaveBeenCalled();
    });
  });
});
