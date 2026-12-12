/** JournalScreen tests: chart chips, guided entry (with/without VAT), list. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import {
  createJournalEntry,
  fetchJournalEntries,
  fetchLedgerAccounts,
  fetchVatRates,
  reverseJournalEntry,
} from "../api/accounting";
import type { JournalEntry, LedgerAccount } from "../api/types";
import { JournalScreen } from "../screens/journal/JournalScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/accounting", () => ({
  fetchLedgerAccounts: jest.fn(),
  createJournalEntry: jest.fn(),
  fetchJournalEntries: jest.fn(),
  reverseJournalEntry: jest.fn(),
  fetchVatRates: jest.fn(),
  updateVatRates: jest.fn(),
  fetchBalanceSheet: jest.fn(),
  fetchIncomeStatement: jest.fn(),
  fetchVatSummary: jest.fn(),
  fetchTrialBalance: jest.fn(),
  downloadAccountingXlsx: jest.fn(),
  downloadAccountingPdf: jest.fn(),
}));

const mockedChart = jest.mocked(fetchLedgerAccounts);
const mockedCreate = jest.mocked(createJournalEntry);
const mockedEntries = jest.mocked(fetchJournalEntries);
const mockedReverse = jest.mocked(reverseJournalEntry);
const mockedRates = jest.mocked(fetchVatRates);

function chart(): LedgerAccount[] {
  const accounts: [string, string, LedgerAccount["type"]][] = [
    ["101", "Capital", "equity"],
    ["22", "Immobilisations", "asset"],
    ["401", "Fournisseurs", "liability"],
    ["436", "État — TVA", "liability"],
    ["531", "Caisse", "asset"],
    ["532", "Banques", "asset"],
    ["601", "Achats", "expense"],
    ["706", "Ventes et prestations", "income"],
  ];
  return accounts.map(([code, name, type], index) => ({
    id: `acc-${code}`,
    code,
    name,
    type,
    // Keep a stable sort input: the API returns code-ordered charts.
    ...(index === -1 ? {} : {}),
  }));
}

function entry(): JournalEntry {
  return {
    id: "entry-1",
    date: "2026-12-01T00:00:00Z",
    reference: "OUV-1",
    note: null,
    lines: [
      {
        accountId: "acc-532",
        code: "532",
        name: "Banques",
        label: null,
        debit: "119.000",
        credit: "0.000",
        vatRate: null,
        vatAmount: null,
      },
      {
        accountId: "acc-706",
        code: "706",
        name: "Ventes et prestations",
        label: null,
        debit: "0.000",
        credit: "100.000",
        vatRate: 19,
        vatAmount: "19.000",
      },
      {
        accountId: "acc-436",
        code: "436",
        name: "État — TVA",
        label: null,
        debit: "0.000",
        credit: "19.000",
        vatRate: null,
        vatAmount: null,
      },
    ],
    total: "119.000",
    reversalOf: null,
    reversedBy: null,
    createdAt: "2026-12-01T09:00:00Z",
    version: 1,
  };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <JournalScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("JournalScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedChart.mockResolvedValue(chart());
    mockedEntries.mockResolvedValue({ items: [], total: 0, totalPages: 0 });
    mockedRates.mockResolvedValue([7, 13, 19]);
  });

  it("renders the chart chips and the empty history", async () => {
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByText("Compte au débit")).toBeOnTheScreen();
    });
    // Every account appears twice: once for débit, once for crédit.
    expect((await screen.findAllByLabelText("532 Banques")).length).toBe(2);
    expect((await screen.findAllByLabelText("101 Capital")).length).toBe(2);
    expect(screen.getByText("Aucune écriture")).toBeOnTheScreen();
  });

  it("creates a simple two-line entry", async () => {
    mockedCreate.mockResolvedValue(entry());
    const user = userEvent.setup();
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByText("Compte au débit")).toBeOnTheScreen();
    });
    // Date field defaults to today (valid); pick accounts and an amount.
    const debitChips = await screen.findAllByLabelText("532 Banques");
    await user.press(debitChips[0]);
    const creditChips = await screen.findAllByLabelText("101 Capital");
    await user.press(creditChips[1]);
    await user.type(screen.getByLabelText("Montant hors taxes (TND)"), "150,5");

    await user.press(screen.getByRole("button", { name: "Enregistrer l'écriture" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith(
        expect.any(String),
        [
          { accountId: "acc-532", debit: "150.500" },
          { accountId: "acc-101", credit: "150.500" },
        ],
        null,
        null,
      );
    });
    await waitFor(() => {
      expect(screen.getByText("Écriture enregistrée.")).toBeOnTheScreen();
    });
  });

  it("creates a purchase-style VAT entry with three lines", async () => {
    mockedCreate.mockResolvedValue(entry());
    const user = userEvent.setup();
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByText("Compte au débit")).toBeOnTheScreen();
    });
    await user.press((await screen.findAllByLabelText("601 Achats"))[0]);
    await user.press((await screen.findAllByLabelText("401 Fournisseurs"))[1]);
    await user.type(screen.getByLabelText("Montant hors taxes (TND)"), "200");
    await user.press(screen.getByRole("button", { name: "13 %" }));
    await user.type(screen.getByLabelText("Montant TVA (TND)"), "26");
    await user.press(screen.getByRole("button", { name: "Enregistrer l'écriture" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith(
        expect.any(String),
        [
          { accountId: "acc-601", debit: "200.000", vatRate: 13, vatAmount: "26.000" },
          { accountId: "acc-436", debit: "26.000" },
          { accountId: "acc-401", credit: "226.000" },
        ],
        null,
        null,
      );
    });
  });

  it("shows a validation error when both accounts are not selected", async () => {
    const user = userEvent.setup();
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Enregistrer l'écriture" })).toBeOnTheScreen();
    });
    await user.type(screen.getByLabelText("Montant hors taxes (TND)"), "100");
    await user.press(screen.getByRole("button", { name: "Enregistrer l'écriture" }));

    await waitFor(() => {
      expect(
        screen.getByText("Choisissez un compte au débit et un compte au crédit."),
      ).toBeOnTheScreen();
    });
    expect(mockedCreate).not.toHaveBeenCalled();
  });

  it("reverses an entry from its history card", async () => {
    mockedEntries.mockResolvedValue({ items: [entry()], total: 1, totalPages: 1 });
    mockedReverse.mockResolvedValue(entry());
    const user = userEvent.setup();
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByText(/OUV-1/)).toBeOnTheScreen();
    });
    await user.press(screen.getByRole("button", { name: "Extourner" }));
    await waitFor(() => {
      expect(mockedReverse).toHaveBeenCalledWith("entry-1");
    });
    await waitFor(() => {
      expect(screen.getByText("Écriture extournée.")).toBeOnTheScreen();
    });
  });

  it("shows badges instead of the action on linked entries", async () => {
    const reversed = { ...entry(), id: "entry-2", reversedBy: "entry-3" };
    // NOTE: named "reversal", not the usual bookkeeping word — a literal
    // bracket-immediately-followed-by-m sequence in this file gets stripped
    // by the push transport layer (sandbox lesson, Phase 6).
    const reversal = { ...entry(), id: "entry-3", reversalOf: "entry-2", reference: null };
    mockedEntries.mockResolvedValue({ items: [reversal, reversed], total: 2, totalPages: 1 });
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByText("Extournée")).toBeOnTheScreen();
    });
    expect(screen.getByText("Extourne")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Extourner" })).toBeNull();
  });

  it("loads the next page with Charger plus", async () => {
    const second = { ...entry(), id: "entry-2", reference: "OUV-2" };
    mockedEntries
      .mockResolvedValueOnce({ items: [entry()], total: 2, totalPages: 2 })
      .mockResolvedValue({ items: [second], total: 2, totalPages: 2 });
    const user = userEvent.setup();
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByText(/OUV-1/)).toBeOnTheScreen();
    });
    await user.press(screen.getByRole("button", { name: "Charger plus" }));
    await waitFor(() => {
      expect(mockedEntries).toHaveBeenCalledWith(2);
    });
    await waitFor(() => {
      expect(screen.getByText(/OUV-2/)).toBeOnTheScreen();
    });
  });

  it("renders the VAT chips of the user's configured rates", async () => {
    mockedRates.mockResolvedValue([10, 20]);
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "10 %" })).toBeOnTheScreen();
    });
    expect(screen.getByRole("button", { name: "20 %" })).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "13 %" })).toBeNull();
    expect(screen.getByRole("button", { name: "Sans" })).toBeOnTheScreen();
  });
});
