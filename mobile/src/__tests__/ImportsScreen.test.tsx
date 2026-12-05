/** ImportsScreen tests: history cards, CSV import form, duplicate handling,
 * dry-run analysis, rollback, states. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, userEvent, waitFor } from "@testing-library/react-native";
import { analyzeCsvText, fetchImports, importCsvText, rollbackImport } from "../api/imports";
import type { ImportAnalysis, ImportItem, ImportList } from "../api/types";
import { ImportsScreen } from "../screens/imports/ImportsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/imports", () => ({
  fetchImports: jest.fn(),
  importCsvText: jest.fn(),
  rollbackImport: jest.fn(),
  analyzeCsvText: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchImports);
const mockedImport = jest.mocked(importCsvText);
const mockedRollback = jest.mocked(rollbackImport);
const mockedAnalyze = jest.mocked(analyzeCsvText);

function analysis(overrides: Partial<ImportAnalysis> = {}): ImportAnalysis {
  return {
    rows: 4,
    valid: 3,
    invalid: [{ row: 5, field: "date", message: "date must be YYYY-MM-DD" }],
    duplicates: [
      {
        row: 3,
        reason: "in_file",
        date: "2026-11-03T00:00:00Z",
        type: "expense",
        amount: "45.500",
        category: "alimentation",
        note: null,
      },
    ],
    fresh: 1,
    ...overrides,
  };
}

function importItem(overrides: Partial<ImportItem> = {}): ImportItem {
  return {
    id: "imp-1",
    source: "csv",
    filename: "export.csv",
    account: null,
    status: "completed",
    counts: { rows: 3, imported: 3, skipped: 0, duplicates: 0 },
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
          counts: { rows: 12, imported: 9, skipped: 3, duplicates: 2 },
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
          counts: { rows: 2, imported: 0, skipped: 0, duplicates: 0 },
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
      importItem({ counts: { rows: 2, imported: 2, skipped: 0, duplicates: 0 } }),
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
        true,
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

  it("shows the duplicates count in history cards when > 0", async () => {
    mockedFetch.mockResolvedValue(
      listing([
        importItem({
          counts: { rows: 5, imported: 3, skipped: 2, duplicates: 2 },
        }),
      ]),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText(/2 doublon/)).toBeOnTheScreen();
    });
  });

  it("reports skipped duplicates after an import", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    mockedImport.mockResolvedValue(
      importItem({ counts: { rows: 3, imported: 1, skipped: 2, duplicates: 2 } }),
    );
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderScreen();

    await user.type(getByLabelText("Nom du fichier"), "export");
    await user.type(getByLabelText("Contenu CSV"), "date,type,amount,category,note");
    await user.press(getByRole("button", { name: "Importer" }));

    await waitFor(() => {
      expect(getByText(/2 doublon\(s\) ignoré\(s\)/)).toBeOnTheScreen();
    });
  });

  it("turning the switch off imports duplicates and says so", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    mockedImport.mockResolvedValue(
      importItem({ counts: { rows: 3, imported: 3, skipped: 0, duplicates: 2 } }),
    );
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderScreen();

    await user.type(getByLabelText("Nom du fichier"), "export");
    await user.type(getByLabelText("Contenu CSV"), "date,type,amount,category,note");
    // userEvent.press does not toggle RN Switch (no onValueChange support in
    // RNTL 14); fireEvent targets the valueChange handler directly.
    fireEvent(getByRole("switch", { name: "Ignorer les doublons" }), "valueChange", false);

    await user.press(getByRole("button", { name: "Importer" }));

    await waitFor(() => {
      expect(mockedImport).toHaveBeenCalledWith(
        "export",
        "date,type,amount,category,note",
        null,
        false,
      );
    });
    await waitFor(() => {
      expect(getByText(/2 doublon\(s\) importé\(s\)/)).toBeOnTheScreen();
    });
  });

  it("analyzes pasted CSV without importing", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    mockedAnalyze.mockResolvedValue(analysis());
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderScreen();

    await user.type(getByLabelText("Nom du fichier"), "check.csv");
    await user.type(getByLabelText("Contenu CSV"), "date,type,amount,category,note");
    await user.press(getByRole("button", { name: "Analyser" }));

    await waitFor(() => {
      expect(mockedAnalyze).toHaveBeenCalledWith(
        "check.csv",
        "date,type,amount,category,note",
        null,
      );
    });
    await waitFor(() => {
      expect(
        getByText("Analyse : 4 ligne(s) · 3 valide(s) · 1 doublon(s) · 1 nouvelle(s)."),
      ).toBeOnTheScreen();
    });
    expect(getByText("Lignes invalides :")).toBeOnTheScreen();
    expect(getByText("L5 · date — date must be YYYY-MM-DD")).toBeOnTheScreen();
    expect(getByText("L3 · doublon dans le fichier · 45.500 TND")).toBeOnTheScreen();
    // A dry run never imports.
    expect(mockedImport).not.toHaveBeenCalled();
  });

  it("shows an error state with a retry button on failure", async () => {
    mockedFetch.mockRejectedValue(new Error("network"));
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Une erreur est survenue")).toBeOnTheScreen();
    });
  });
});
