/**
 * Expenses map screen tests (Task 10): Leaflet/OpenStreetMap html inside the
 * WebView (no API keys anywhere), period and category filters applied to the
 * geolocated-expenses query, automatic pagination, pin-selection detail card
 * and the empty state.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, userEvent, waitFor } from "@testing-library/react-native";
import { fetchCategories } from "../api/categories";
import { fetchTransactions } from "../api/transactions";
import type { Category, Transaction, TransactionList } from "../api/types";
import { t } from "../i18n/fr";
import { ExpensesMapScreen } from "../screens/expenses/ExpensesMapScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/categories", () => ({
  fetchCategories: jest.fn(),
  createCategory: jest.fn(),
  updateCategory: jest.fn(),
  deleteCategory: jest.fn(),
}));

jest.mock("../api/transactions", () => ({
  fetchTransactions: jest.fn(),
  fetchTransaction: jest.fn(),
  createTransaction: jest.fn(),
  updateTransaction: jest.fn(),
  deleteTransaction: jest.fn(),
}));

/** Shared state captured from the mocked WebView (mock-prefixed for jest hoisting). */
const mockWebViewState: {
  html: string;
  onMessage: ((event: { nativeEvent: { data: string } }) => void) | null;
} = { html: "", onMessage: null };

jest.mock("react-native-webview", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const React = require("react");
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { View } = require("react-native");
  return {
    WebView: (props: {
      source?: { html?: string };
      onMessage?: (event: { nativeEvent: { data: string } }) => void;
      testID?: string;
    }) => {
      mockWebViewState.html = props.source?.html ?? "";
      mockWebViewState.onMessage = props.onMessage ?? null;
      return React.createElement(View, { testID: props.testID });
    },
  };
});

const mockedFetch = jest.mocked(fetchTransactions);
const mockedCategories = jest.mocked(fetchCategories);

const categories: Category[] = [
  {
    id: "cat-food",
    name: "Alimentation",
    kind: "expense",
    color: "#F59E0B",
    createdAt: "2026-11-01T00:00:00Z",
    version: 1,
  },
  {
    id: "cat-transport",
    name: "Transport",
    kind: "expense",
    color: "#3B82F6",
    createdAt: "2026-11-01T00:00:00Z",
    version: 1,
  },
];

function geoTransaction(overrides: Partial<Transaction> = {}): Transaction {
  return {
    id: "tx-geo-1",
    type: "expense",
    amount: "125.500",
    currency: "TND",
    category: categories[0],
    account: null,
    note: "Courses Monoprix",
    date: "2026-12-01T00:00:00Z",
    createdAt: "2026-12-01T09:00:00Z",
    version: 1,
    latitude: 36.8065,
    longitude: 10.1815,
    scope: null,
    ...overrides,
  };
}

function onePage(items: Transaction[], totalPages = 1): TransactionList {
  return { items, page: 1, pageSize: 100, total: items.length, totalPages };
}

function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ExpensesMapScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const sqlite = require("expo-sqlite") as { __resetReadCache: () => void };
  sqlite.__resetReadCache();
  mockedFetch.mockReset();
  mockedCategories.mockReset();
  mockedCategories.mockResolvedValue(categories);
  mockWebViewState.html = "";
  mockWebViewState.onMessage = null;
});

describe("ExpensesMapScreen", () => {
  it("queries only geolocated expenses and renders Leaflet + OSM pins", async () => {
    mockedFetch.mockResolvedValue(onePage([geoTransaction()]));

    await renderScreen();
    await waitFor(() => {
      expect(screen.getByTestId("expenses-map-webview")).toBeTruthy();
    });

    expect(mockedFetch).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "expense",
        hasLocation: true,
        page: 1,
      }),
    );
    // Leaflet from its public CDN, OSM raster tiles, the pin coordinates.
    expect(mockWebViewState.html).toContain("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js");
    expect(mockWebViewState.html).toContain("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css");
    expect(mockWebViewState.html).toContain("https://tile.openstreetmap.org");
    expect(mockWebViewState.html).toContain("36.8065");
    expect(mockWebViewState.html).toContain("10.1815");
    // No API keys in the bundle: no key/token parameter anywhere in the document.
    expect(mockWebViewState.html).not.toMatch(/[?&](key|apikey|api_key|token|access_token)=/i);
  });

  it("walks every page so the canvas shows the full filtered set", async () => {
    mockedFetch.mockResolvedValueOnce(onePage([geoTransaction()], 2));
    mockedFetch.mockResolvedValueOnce({
      items: [geoTransaction({ id: "tx-geo-2", note: "Taxi", latitude: 35.8256 })],
      page: 2,
      pageSize: 100,
      total: 2,
      totalPages: 2,
    } as TransactionList);

    await renderScreen();
    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledWith(expect.objectContaining({ page: 2 }));
    });
    await waitFor(() => {
      expect(mockWebViewState.html).toContain("tx-geo-2");
    });
  });

  it("applies the period filter to the query", async () => {
    mockedFetch.mockResolvedValue(onePage([]));
    const user = userEvent.setup();
    await renderScreen();

    await user.press(await screen.findByText(t("expensesMap.period.month")));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith(
        expect.objectContaining({
          type: "expense",
          hasLocation: true,
          dateFrom: expect.any(String),
          page: 1,
        }),
      );
    });
  });

  it("applies the category filter to the query", async () => {
    mockedFetch.mockResolvedValue(onePage([geoTransaction()]));
    const user = userEvent.setup();
    await renderScreen();

    await user.press(await screen.findByText("Transport"));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith(
        expect.objectContaining({ categoryId: "cat-transport" }),
      );
    });
  });

  it("shows the detail card when a pin posts a selection", async () => {
    mockedFetch.mockResolvedValue(onePage([geoTransaction()]));
    await renderScreen();
    await waitFor(() => {
      expect(screen.getByTestId("expenses-map-webview")).toBeTruthy();
    });

    expect(screen.queryByText("Courses Monoprix")).toBeNull();
    await act(async () => {
      mockWebViewState.onMessage?.({
        nativeEvent: { data: JSON.stringify({ type: "select", id: "tx-geo-1" }) },
      });
    });

    expect(await screen.findByText("Courses Monoprix")).toBeTruthy();
    expect(screen.getByText("125,500 TND")).toBeTruthy();
    expect(screen.getByText("36.8065, 10.1815")).toBeTruthy();
  });

  it("shows the empty hint when no expense is geolocated", async () => {
    mockedFetch.mockResolvedValue(onePage([]));

    await renderScreen();

    expect(await screen.findByText(t("expensesMap.empty"))).toBeTruthy();
    expect(screen.getByText(t("expensesMap.hint"))).toBeTruthy();
  });
});
