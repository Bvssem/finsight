/**
 * ExpenseReportDetailScreen tests: report card with status badge, embedded
 * lines (incl. deleted transactions), owner workflow actions and the PDF
 * download.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import {
  deleteExpenseReport,
  downloadExpenseReportPdf,
  fetchExpenseReport,
  submitExpenseReport,
} from "../api/expenseReports";
import type { ExpenseReportItem } from "../api/types";
import type { ExpenseReportDetailScreenProps } from "../navigation/types";
import { ExpenseReportDetailScreen } from "../screens/expenseReports/ExpenseReportDetailScreen";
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

const mockedFetch = jest.mocked(fetchExpenseReport);
const mockedSubmit = jest.mocked(submitExpenseReport);
const mockedDelete = jest.mocked(deleteExpenseReport);
const mockedDownload = jest.mocked(downloadExpenseReportPdf);

const navigation = {
  navigate: jest.fn(),
  goBack: jest.fn(),
} as unknown as ExpenseReportDetailScreenProps["navigation"];

function report(overrides: Partial<ExpenseReportItem> = {}): ExpenseReportItem {
  return {
    id: "rep-1",
    title: "Déplacements Tunis — décembre",
    period: "2026-12",
    status: "draft",
    transactionCount: 2,
    total: "50.505",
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
      {
        id: "tx-2",
        date: "2026-12-04T00:00:00Z",
        amount: "5.000",
        note: "Métro",
        category: "Transport",
        categoryColor: "#0EA5E9",
        missing: false,
      },
    ],
    ...overrides,
  };
}

async function renderScreen(report: ExpenseReportItem) {
  mockedFetch.mockResolvedValue(report);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ExpenseReportDetailScreen
          navigation={navigation}
          route={{ params: { reportId: report.id } } as ExpenseReportDetailScreenProps["route"]}
        />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("ExpenseReportDetailScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    jest.mocked(navigation.navigate).mockReset();
    jest.mocked(navigation.goBack).mockReset();
  });

  it("renders the report card and the embedded transactions", async () => {
    const { getByText } = await renderScreen(report());

    await waitFor(() => {
      expect(getByText("Déplacements Tunis — décembre")).toBeOnTheScreen();
    });
    expect(getByText("Brouillon")).toBeOnTheScreen();
    expect(getByText("50,505 TND")).toBeOnTheScreen();
    expect(getByText(/décembre 2026/)).toBeOnTheScreen();
    expect(getByText("Déjeuner client")).toBeOnTheScreen();
    expect(getByText("Métro")).toBeOnTheScreen();
    expect(getByText("45,505 TND")).toBeOnTheScreen();
  });

  it("submits a draft for validation", async () => {
    mockedSubmit.mockResolvedValue(
      report({ status: "submitted", submittedAt: "2026-12-11T08:00:00Z" }),
    );
    const user = userEvent.setup();
    const { getByRole } = await renderScreen(report());

    await waitFor(() => {
      expect(getByRole("button", { name: "Soumettre pour validation" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Soumettre pour validation" }));

    await waitFor(() => {
      expect(mockedSubmit).toHaveBeenCalledWith("rep-1");
    });
  });

  it("deletes a draft after a two-press confirmation and goes back", async () => {
    mockedDelete.mockResolvedValue(undefined);
    const user = userEvent.setup();
    const { getByRole } = await renderScreen(report());

    await waitFor(() => {
      expect(getByRole("button", { name: "Supprimer" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Supprimer" }));
    expect(mockedDelete).not.toHaveBeenCalled();
    await user.press(getByRole("button", { name: "Confirmer la suppression" }));

    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("rep-1");
    });
    await waitFor(() => {
      expect(navigation.goBack).toHaveBeenCalled();
    });
  });

  it("edits a draft through the form screen", async () => {
    const user = userEvent.setup();
    const { getByRole } = await renderScreen(report());

    await waitFor(() => {
      expect(getByRole("button", { name: "Modifier" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Modifier" }));
    expect(navigation.navigate).toHaveBeenCalledWith("ExpenseReportForm", { reportId: "rep-1" });
  });

  it("shows the waiting hint and no owner actions once submitted", async () => {
    const { getByText, queryByRole } = await renderScreen(
      report({ status: "submitted", submittedAt: "2026-12-11T08:00:00Z" }),
    );

    await waitFor(() => {
      expect(getByText("Soumise")).toBeOnTheScreen();
    });
    expect(getByText("En attente de décision d'un administrateur.")).toBeOnTheScreen();
    expect(getByText(/Soumise le 11\/12\/2026/)).toBeOnTheScreen();
    expect(queryByRole("button", { name: "Soumettre pour validation" })).toBeNull();
    expect(queryByRole("button", { name: "Supprimer" })).toBeNull();
  });

  it("shows the rejection reason and the reopen action on a rejected report", async () => {
    const user = userEvent.setup();
    const { getByText, getByRole } = await renderScreen(
      report({
        status: "rejected",
        decidedAt: "2026-12-12T08:00:00Z",
        decidedBy: "admin-1",
        rejectionReason: "Justificatif manquant",
      }),
    );

    await waitFor(() => {
      expect(getByText("Rejetée")).toBeOnTheScreen();
    });
    expect(getByText(/Motif du rejet : Justificatif manquant/)).toBeOnTheScreen();
    await user.press(getByRole("button", { name: "Modifier" }));
    expect(navigation.navigate).toHaveBeenCalledWith("ExpenseReportForm", { reportId: "rep-1" });
  });

  it("marks a deleted transaction line instead of hiding it", async () => {
    const { getByText } = await renderScreen(
      report({
        status: "rejected",
        transactions: [
          {
            id: "tx-gone",
            date: null,
            amount: null,
            note: null,
            category: null,
            categoryColor: null,
            missing: true,
          },
        ],
      }),
    );

    await waitFor(() => {
      expect(getByText("Transaction supprimée")).toBeOnTheScreen();
    });
  });

  it("downloads the PDF and confirms the saved file", async () => {
    mockedDownload.mockResolvedValue({
      bytes: new ArrayBuffer(8),
      filename: "note-de-frais-rep-1.pdf",
    });
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen(report());

    await waitFor(() => {
      expect(getByRole("button", { name: "Télécharger le PDF" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Télécharger le PDF" }));

    await waitFor(() => {
      expect(mockedDownload).toHaveBeenCalledWith("rep-1");
    });
    await waitFor(() => {
      expect(getByText("PDF enregistré : note-de-frais-rep-1.pdf")).toBeOnTheScreen();
    });
  });
});
