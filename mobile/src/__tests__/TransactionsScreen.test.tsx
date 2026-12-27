/** TransactionsScreen tests: rendering, filters, pagination, error/empty states. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { fetchTransactions } from "../api/transactions";
import type { TransactionList } from "../api/types";
import type { TransactionsNavigationProp } from "../navigation/types";
import { TransactionsScreen } from "../screens/transactions/TransactionsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/transactions", () => ({
  fetchTransactions: jest.fn(),
  fetchTransaction: jest.fn(),
  createTransaction: jest.fn(),
  updateTransaction: jest.fn(),
  deleteTransaction: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchTransactions);
const navigation = {
  navigate: jest.fn(),
  goBack: jest.fn(),
} as unknown as TransactionsNavigationProp;

const NBSP = "\u00A0";

function page(overrides: Partial<TransactionList> = {}): TransactionList {
  return { items: [], page: 1, pageSize: 20, total: 0, totalPages: 0, ...overrides };
}

const sampleTransaction: TransactionList["items"][number] = {
  id: "tx-1",
  type: "expense",
  amount: "125.500",
  currency: "TND",
  category: {
    id: "cat-1",
    name: "Alimentation",
    kind: "expense",
    color: "#F59E0B",
    createdAt: "2026-11-01T00:00:00Z",
    version: 1,
  },
  note: "Courses Monoprix",
  account: null,
  date: "2026-12-01T00:00:00Z",
  createdAt: "2026-12-01T10:00:00Z",
  version: 1,
  scope: null,

  latitude: null,
  longitude: null,
};

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <TransactionsScreen navigation={navigation} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("TransactionsScreen", () => {
  beforeEach(() => {
    mockedFetch.mockReset();
    jest.mocked(navigation.navigate).mockReset();
  });

  it("renders the French filters, add button and empty state", async () => {
    mockedFetch.mockResolvedValue(page());
    const { getByText, getByRole } = await renderScreen();

    expect(getByText("Toutes")).toBeOnTheScreen();
    expect(getByText("Dépenses")).toBeOnTheScreen();
    expect(getByText("Revenus")).toBeOnTheScreen();
    expect(getByRole("button", { name: "Ajouter" })).toBeOnTheScreen();
    await waitFor(() => {
      expect(getByText("Aucune transaction")).toBeOnTheScreen();
    });
  });

  it("renders transaction rows with French amount formatting", async () => {
    mockedFetch.mockResolvedValue(page({ items: [sampleTransaction], total: 1, totalPages: 1 }));
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Courses Monoprix")).toBeOnTheScreen();
    });
    expect(getByText("1 déc. 2026 · Alimentation")).toBeOnTheScreen();
    expect(getByText(`-${NBSP}125,500 TND`)).toBeOnTheScreen();
  });

  it("loads the next page when 'Charger plus' is pressed", async () => {
    mockedFetch.mockResolvedValueOnce(
      page({
        items: [sampleTransaction, { ...sampleTransaction, id: "tx-2" }],
        page: 1,
        total: 25,
        totalPages: 2,
      }),
    );
    const user = userEvent.setup();
    const { findByRole } = await renderScreen();

    const loadMore = await findByRole("button", { name: "Charger plus" });
    mockedFetch.mockResolvedValueOnce(page({ page: 2, total: 25, totalPages: 2 }));
    await user.press(loadMore);

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith({ page: 2 });
    });
  });

  it("applies the type filter when a chip is pressed", async () => {
    mockedFetch.mockResolvedValue(page());
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledWith({ page: 1 });
    });
    await user.press(getByRole("button", { name: "Dépenses" }));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith({ type: "expense", page: 1 });
    });
  });

  it("applies the note search when 'Rechercher' is pressed (Task 11)", async () => {
    mockedFetch.mockResolvedValue(page());
    const user = userEvent.setup();
    const { getByLabelText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledWith({ page: 1 });
    });
    await user.type(getByLabelText("Rechercher dans les notes…"), "Monoprix");
    await user.press(getByRole("button", { name: "Rechercher" }));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith({ q: "Monoprix", page: 1 });
    });

    // Clearing the search goes back to the unfiltered list.
    await user.press(getByRole("button", { name: "Effacer la recherche · Monoprix" }));
    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith({ page: 1 });
    });
  });

  it("shows an error state with a retry button on failure", async () => {
    mockedFetch.mockRejectedValue(new Error("network down"));
    const { getByText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Une erreur est survenue")).toBeOnTheScreen();
    });
    expect(getByRole("button", { name: "Réessayer" })).toBeOnTheScreen();
  });

  it("navigates to the transaction form", async () => {
    mockedFetch.mockResolvedValue(page());
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await user.press(getByRole("button", { name: "Ajouter" }));
    expect(navigation.navigate).toHaveBeenCalledWith("TransactionForm");
  });
});

describe("TransactionsScreen (scope badge, task 9)", () => {
  it("shows the Pro badge on professional rows and Perso on personal ones", async () => {
    mockedFetch.mockResolvedValue(
      page({
        items: [
          { ...sampleTransaction, id: "tx-pro", scope: "professional" },
          { ...sampleTransaction, id: "tx-perso", scope: "personal" },
          { ...sampleTransaction, id: "tx-none", scope: null },
        ],
      }),
    );
    const { getByText, queryAllByText } = await renderScreen();

    await waitFor(() => {
      expect(queryAllByText(/Pro/).length).toBeGreaterThanOrEqual(1);
    });
    expect(getByText(/Perso/)).toBeOnTheScreen();
    // The unscoped row shows no badge: exactly one "Pro" and one "Perso".
    expect(queryAllByText(/Pro/).length).toBe(1);
    expect(queryAllByText(/Perso/).length).toBe(1);
  });
});
