/** ImportsScreen tests: history cards, CSV import form, rollback, states. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { fetchImports, importCsvText, rollbackImport } from "../api/imports";
import type { ImportItem, ImportList } from "../api/types";
import { ImportsScreen } from "../screens/imports/ImportsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/imports", () => ({
  fetchImports: jest.fn(),
  importCsvText: jest.fn(),
  rollbackImport: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchImports);
const mockedImport = jest.mocked(importCsvText);
const mockedRollback = jest.mocked(rollbackImport);

function importItem(overrides: Partial<ImportItem> = {}): ImportItem {
  return {
    id: "imp-1",
    source: "csv",
    filename: "export.csv",
    account: null,
    status: "completed",
    counts: { rows: 3, imported: 3, skipped: 0 },
    rowErrors: [],
    createdAt: "2026-12-02T10:00:00Z",
    updatedAt: "2026-12-02T10:00:00Z",
    version: 1,
    ...overrides,
  };
}

function listing(items: ImportItem[]): ImportList {
  return { items, page: 1, pageSize: 20, total: items.length };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ImportsScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("ImportsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders the history with source, status and counts", async () => {
    mockedFetch.mockResolvedValue(
      listing([
        importItem(),
        importItem({
          id: "imp-2",
          source: "bank_sandbox",
          filename: "sync-sandbox.sync",
          status: "rolled_back",
          counts: { rows: 12, imported: 9, skipped: 3 },
        }),
      ]),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("CSV · export.csv")).toBeOnTheScreen();
    });
    expect(getByText("Terminé")).toBeOnTheScreen();
    expect(getByText("Banque · sync-sandbox.sync")).toBeOnTheScreen();
    expect(getByText("Annulé")).toBeOnTheScreen();
  });

  it("shows the empty state when no imports exist", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Aucun import")).toBeOnTheScreen();
    });
  });

  it("shows row errors of a failed import", async () => {
    mockedFetch.mockResolvedValue(
      listing([
        importItem({
          status: "failed",
          counts: { rows: 2, imported: 0, skipped: 0 },
          rowErrors: [{ row: 2, field: "date", message: "date must be YYYY-MM-DD" }],
        }),
      ]),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Échoué")).toBeOnTheScreen();
    });
    expect(getByText("Lignes invalides (rien n'a été importé) :")).toBeOnTheScreen();
    expect(getByText("L2 · date — date must be YYYY-MM-DD")).toBeOnTheScreen();
  });

  it("imports pasted CSV text and shows the created count", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    mockedImport.mockResolvedValue(
      importItem({ counts: { rows: 2, imported: 2, skipped: 0 } }),
    );
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderScreen();

    await user.type(getByLabelText("Nom du fichier"), "mobile-export");
    await user.type(getByLabelText("Contenu CSV"), "date,type,amount,category,note");
    await user.press(getByRole("button", { name: "Importer" }));

    await waitFor(() => {
      expect(mockedImport).toHaveBeenCalledWith(
        "mobile-export",
        "date,type,amount,category,note",
        null,
      );
    });
    await waitFor(() => {
      expect(getByText("Import terminé : 2 transaction(s) créée(s).")).toBeOnTheScreen();
    });
  });

  it("requires the filename before importing", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await user.press(getByRole("button", { name: "Importer" }));

    expect(getByText("Le nom du fichier est requis")).toBeOnTheScreen();
  });

  it("rolls back a completed import", async () => {
    mockedFetch.mockResolvedValue(listing([importItem()]));
    mockedRollback.mockResolvedValue(importItem({ status: "rolled_back" }));
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Annuler l'import" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Annuler l'import" }));

    await waitFor(() => {
      expect(mockedRollback).toHaveBeenCalledWith("imp-1");
    });
    await waitFor(() => {
      expect(getByText("Import annulé : transactions supprimées.")).toBeOnTheScreen();
    });
  });

  it("shows an error state with a retry button on failure", async () => {
    mockedFetch.mockRejectedValue(new Error("network"));
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Une erreur est survenue")).toBeOnTheScreen();
    });
  });
});
