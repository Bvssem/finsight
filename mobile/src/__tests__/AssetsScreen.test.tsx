/** AssetsScreen tests: list with depreciation, registration form, errors. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { createAsset, fetchAssets } from "../api/assets";
import type { Asset } from "../api/types";
import { AssetsScreen } from "../screens/assets/AssetsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/assets", () => ({
  createAsset: jest.fn(),
  fetchAssets: jest.fn(),
  deleteAsset: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchAssets);
const mockedCreate = jest.mocked(createAsset);

function asset(overrides: Partial<Asset> = {}): Asset {
  return {
    id: "asset-1",
    name: "Ordinateur portable",
    description: "MacBook pour le développement",
    purchaseValue: "900.000",
    salvageValue: "100.000",
    purchaseDate: "2024-12-15T00:00:00Z",
    usefulYears: 5,
    annualDepreciation: "180.000",
    accumulatedDepreciation: "360.000",
    bookValue: "640.000",
    createdAt: "2026-12-01T10:00:00Z",
    version: 1,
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
        <AssetsScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("AssetsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedFetch.mockResolvedValue([]);
  });

  it("shows the empty state", async () => {
    const screen = await renderScreen();
    await waitFor(() => {
      expect(screen.getByText("Aucun actif")).toBeOnTheScreen();
    });
  });

  it("lists assets with their depreciation summary", async () => {
    mockedFetch.mockResolvedValue([
      asset(),
      asset({
        id: "asset-2",
        name: "Serveur",
        purchaseValue: "5000.000",
        salvageValue: "500.000",
        usefulYears: 5,
        annualDepreciation: "900.000",
        accumulatedDepreciation: "1800.000",
        bookValue: "3200.000",
      }),
    ]);
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByText("Ordinateur portable")).toBeOnTheScreen();
    });
    expect(screen.getByText("Serveur")).toBeOnTheScreen();
    expect(screen.getByText("640,000 TND")).toBeOnTheScreen();
    expect(screen.getByText(/Achat : 900,000 TND/)).toBeOnTheScreen();
    expect(screen.getByText(/Amortissement : 180,000 TND \/ an/)).toBeOnTheScreen();
    expect(screen.getByText(/Cumulé : 360,000 TND/)).toBeOnTheScreen();
  });

  it("registers a new asset from the form", async () => {
    mockedCreate.mockResolvedValue(asset());
    const user = userEvent.setup();
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Enregistrer l'actif" })).toBeOnTheScreen();
    });
    await user.type(screen.getByLabelText("Nom"), "Serveur");
    await user.type(screen.getByLabelText("Valeur d'achat (TND)"), "2500");
    await user.press(screen.getByRole("button", { name: "Enregistrer l'actif" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith({
        name: "Serveur",
        description: null,
        purchaseValue: "2500.000",
        salvageValue: null,
        purchaseDate: expect.stringMatching(/^\d{4}-\d{2}-\d{2}T00:00:00Z$/),
        usefulYears: 5,
      });
    });
  });

  it("rejects an invalid purchase value", async () => {
    const user = userEvent.setup();
    const screen = await renderScreen();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Enregistrer l'actif" })).toBeOnTheScreen();
    });
    await user.type(screen.getByLabelText("Nom"), "Serveur");
    await user.type(screen.getByLabelText("Valeur d'achat (TND)"), "abc");
    await user.press(screen.getByRole("button", { name: "Enregistrer l'actif" }));

    await waitFor(() => {
      expect(screen.getByText("Montant invalide (maximum 3 décimales)")).toBeOnTheScreen();
    });
    expect(mockedCreate).not.toHaveBeenCalled();
  });
});
