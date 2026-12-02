/** BudgetsScreen tests: month navigation, progress cards, states, empty/error. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { fetchBudgets } from "../api/budgets";
import type { Budget, BudgetList } from "../api/types";
import type { BudgetsNavigationProp } from "../navigation/types";
import { BudgetsScreen } from "../screens/budgets/BudgetsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";
import { currentMonthKey, monthTitleFr, shiftMonthKey } from "../utils/dates";

jest.mock("../api/budgets", () => ({
  fetchBudgets: jest.fn(),
  fetchBudget: jest.fn(),
  createBudget: jest.fn(),
  updateBudget: jest.fn(),
  deleteBudget: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchBudgets);
const navigation = {
  navigate: jest.fn(),
  goBack: jest.fn(),
} as unknown as BudgetsNavigationProp;

const NBSP = "\u00A0";

function budget(overrides: Partial<Budget> = {}): Budget {
  return {
    id: "bud-1",
    month: currentMonthKey(),
    category: {
      id: "cat-1",
      name: "Alimentation",
      kind: "expense",
      color: "#F59E0B",
      createdAt: "2026-11-01T00:00:00Z",
      version: 1,
    },
    amountLimit: "500.000",
    alertThreshold: 80,
    spent: "250.000",
    remaining: "250.000",
    percentage: 0.5,
    state: "ok",
    createdAt: "2026-12-01T10:00:00Z",
    updatedAt: "2026-12-01T10:00:00Z",
    version: 1,
    ...overrides,
  };
}

function listing(items: Budget[]): BudgetList {
  return { month: currentMonthKey(), items };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <BudgetsScreen navigation={navigation} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("BudgetsScreen", () => {
  beforeEach(() => {
    mockedFetch.mockReset();
    jest.mocked(navigation.navigate).mockReset();
  });

  it("renders the current month title, add button and empty state", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const { getByText, getByRole } = await renderScreen();

    expect(getByText(monthTitleFr(currentMonthKey()))).toBeOnTheScreen();
    expect(getByRole("button", { name: "Ajouter" })).toBeOnTheScreen();
    await waitFor(() => {
      expect(getByText("Aucun budget")).toBeOnTheScreen();
    });
    expect(getByText("Fixez une limite de dépenses pour ce mois.")).toBeOnTheScreen();
  });

  it("renders budget cards with French amounts and state badges", async () => {
    mockedFetch.mockResolvedValue(
      listing([
        budget(),
        budget({
          id: "bud-2",
          category: null,
          amountLimit: "1200.000",
          spent: "1100.000",
          remaining: "100.000",
          percentage: 0.9167,
          state: "warning",
        }),
      ]),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Alimentation")).toBeOnTheScreen();
    });
    expect(getByText("OK")).toBeOnTheScreen();
    expect(getByText("Toutes les dépenses")).toBeOnTheScreen();
    expect(getByText("Attention")).toBeOnTheScreen();
    expect(getByText(`Dépensé 250,000 TND / 500,000 TND`)).toBeOnTheScreen();
    expect(getByText(`Restant 250,000 TND`)).toBeOnTheScreen();
  });

  it("shows a negative remaining amount for exceeded budgets", async () => {
    mockedFetch.mockResolvedValue(
      listing([
        budget({
          spent: "600.000",
          remaining: "-100.000",
          percentage: 1.2,
          state: "exceeded",
        }),
      ]),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Dépassé")).toBeOnTheScreen();
    });
    expect(getByText(`Restant -${NBSP}100,000 TND`)).toBeOnTheScreen();
  });

  it("fetches the next month when the › arrow is pressed", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const user = userEvent.setup();
    const { findByRole } = await renderScreen();

    const next = await findByRole("button", { name: "Mois suivant" });
    await user.press(next);

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith(shiftMonthKey(currentMonthKey(), 1));
    });
  });

  it("fetches the previous month when the ‹ arrow is pressed", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const user = userEvent.setup();
    const { findByRole } = await renderScreen();

    const previous = await findByRole("button", { name: "Mois précédent" });
    await user.press(previous);

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith(shiftMonthKey(currentMonthKey(), -1));
    });
  });

  it("shows an error state with a retry button on failure", async () => {
    mockedFetch.mockRejectedValue(new Error("network down"));
    const { getByText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Une erreur est survenue")).toBeOnTheScreen();
    });
    mockedFetch.mockResolvedValue(listing([]));
    await userEvent.setup().press(getByRole("button", { name: "Réessayer" }));
    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledTimes(2);
    });
  });

  it("navigates to the create form with the displayed month", async () => {
    mockedFetch.mockResolvedValue(listing([]));
    const user = userEvent.setup();
    const { findByRole } = await renderScreen();

    await user.press(await findByRole("button", { name: "Ajouter" }));

    expect(navigation.navigate).toHaveBeenCalledWith("BudgetForm", {
      month: currentMonthKey(),
    });
  });

  it("navigates to the edit form when a card is pressed", async () => {
    mockedFetch.mockResolvedValue(listing([budget()]));
    const user = userEvent.setup();
    const { findByRole } = await renderScreen();

    await user.press(await findByRole("button", { name: /Alimentation/ }));

    expect(navigation.navigate).toHaveBeenCalledWith("BudgetForm", { budgetId: "bud-1" });
  });
});
