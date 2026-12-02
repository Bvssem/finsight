/** BudgetFormScreen tests: create/edit validation, chips, delete confirm. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { ApiRequestError } from "../api/client";
import { createBudget, deleteBudget, fetchBudget, updateBudget } from "../api/budgets";
import { fetchCategories } from "../api/categories";
import type { Budget, Category } from "../api/types";
import type { BudgetFormScreenProps } from "../navigation/types";
import { BudgetFormScreen } from "../screens/budgets/BudgetFormScreen";
import { ThemeProvider } from "../theme/ThemeProvider";
import { currentMonthKey, monthTitleFr } from "../utils/dates";

jest.mock("../api/budgets", () => ({
  fetchBudgets: jest.fn(),
  fetchBudget: jest.fn(),
  createBudget: jest.fn(),
  updateBudget: jest.fn(),
  deleteBudget: jest.fn(),
}));

jest.mock("../api/categories", () => ({
  fetchCategories: jest.fn(),
  createCategory: jest.fn(),
  deleteCategory: jest.fn(),
}));

const mockedFetchBudget = jest.mocked(fetchBudget);
const mockedFetchCategories = jest.mocked(fetchCategories);
const mockedCreate = jest.mocked(createBudget);
const mockedUpdate = jest.mocked(updateBudget);
const mockedDelete = jest.mocked(deleteBudget);

const navigation = {
  navigate: jest.fn(),
  goBack: jest.fn(),
};

const categories: Category[] = [
  {
    id: "cat-1",
    name: "Alimentation",
    kind: "expense",
    color: "#F59E0B",
    createdAt: "2026-11-01T00:00:00Z",
    version: 1,
  },
  {
    id: "cat-2",
    name: "Transport",
    kind: "expense",
    color: "#0EA5E9",
    createdAt: "2026-11-01T00:00:00Z",
    version: 1,
  },
];

function sampleBudget(): Budget {
  return {
    id: "bud-1",
    month: currentMonthKey(),
    category: categories[0],
    amountLimit: "500.000",
    alertThreshold: 80,
    spent: "250.000",
    remaining: "250.000",
    percentage: 0.5,
    state: "ok",
    createdAt: "2026-12-01T10:00:00Z",
    updatedAt: "2026-12-01T10:00:00Z",
    version: 1,
  };
}

function props(params: { budgetId?: string; month?: string }): BudgetFormScreenProps {
  return {
    navigation,
    route: { params, key: "key", name: "BudgetForm" },
  } as unknown as BudgetFormScreenProps;
}

async function renderScreen(params: { budgetId?: string; month?: string } = {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <BudgetFormScreen {...props(params)} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("BudgetFormScreen (create)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedFetchCategories.mockResolvedValue(categories);
  });

  it("renders the create form with total + category chips", async () => {
    const { getByText, findByText } = await renderScreen();

    expect(getByText("Ajouter un budget")).toBeOnTheScreen();
    expect(getByText("Catégorie")).toBeOnTheScreen();
    expect(getByText("Toutes les dépenses")).toBeOnTheScreen();
    expect(await findByText("Alimentation")).toBeOnTheScreen();
    expect(getByText("Transport")).toBeOnTheScreen();
    expect(getByText("Limite (TND)")).toBeOnTheScreen();
    expect(getByText("Seuil d'alerte (%)")).toBeOnTheScreen();
    expect(getByText(monthTitleFr(currentMonthKey()))).toBeOnTheScreen();
    expect(getByText("Enregistrer le budget")).toBeOnTheScreen();
  });

  it("shows validation errors for an empty limit and a bad threshold", async () => {
    const user = userEvent.setup();
    const { getByText, getByRole, findByText, getByLabelText } = await renderScreen();

    await user.type(getByLabelText("Seuil d'alerte (%)"), "150");
    await user.press(getByRole("button", { name: "Enregistrer le budget" }));

    expect(await findByText("La limite est requise")).toBeOnTheScreen();
    expect(getByText("Seuil invalide (nombre entier entre 1 et 100)")).toBeOnTheScreen();
  });

  it("rejects a limit with more than 3 decimals", async () => {
    const user = userEvent.setup();
    const { getByRole, findByText, getByLabelText } = await renderScreen();

    await user.type(getByLabelText("Limite (TND)"), "12,3456");
    await user.press(getByRole("button", { name: "Enregistrer le budget" }));

    expect(await findByText("Montant invalide (maximum 3 décimales)")).toBeOnTheScreen();
    expect(mockedCreate).not.toHaveBeenCalled();
  });

  it("submits a total budget with parsed TND amount and threshold", async () => {
    mockedCreate.mockResolvedValue(sampleBudget());
    const user = userEvent.setup();
    const { getByRole, getByLabelText } = await renderScreen();

    await user.type(getByLabelText("Limite (TND)"), "1200,500");
    await user.type(getByLabelText("Seuil d'alerte (%)"), "90");
    await user.press(getByRole("button", { name: "Enregistrer le budget" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith({
        categoryId: null,
        month: currentMonthKey(),
        amountLimit: "1200.500",
        alertThreshold: 90,
      });
    });
    expect(navigation.goBack).toHaveBeenCalled();
  });

  it("submits a category budget and omits an empty threshold", async () => {
    mockedCreate.mockResolvedValue(sampleBudget());
    const user = userEvent.setup();
    const { getByRole, getByLabelText, findByRole } = await renderScreen();

    await user.press(await findByRole("button", { name: "Alimentation" }));
    await user.type(getByLabelText("Limite (TND)"), "500");
    await user.press(getByRole("button", { name: "Enregistrer le budget" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith({
        categoryId: "cat-1",
        month: currentMonthKey(),
        amountLimit: "500.000",
      });
    });
  });

  it("shows the French message when the budget already exists", async () => {
    mockedCreate.mockRejectedValue(
      new ApiRequestError(409, "budget_exists", "A budget already exists."),
    );
    const user = userEvent.setup();
    const { getByRole, findByText, getByLabelText } = await renderScreen();

    await user.type(getByLabelText("Limite (TND)"), "500");
    await user.press(getByRole("button", { name: "Enregistrer le budget" }));

    expect(
      await findByText("Un budget existe déjà pour cette catégorie et ce mois."),
    ).toBeOnTheScreen();
  });
});

describe("BudgetFormScreen (edit)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedFetchCategories.mockResolvedValue(categories);
    mockedFetchBudget.mockResolvedValue(sampleBudget());
  });

  it("shows the read-only category and month with prefilled fields", async () => {
    const { findByText, getByDisplayValue, getByText } = await renderScreen({ budgetId: "bud-1" });

    expect(await findByText("Modifier le budget")).toBeOnTheScreen();
    expect(getByText("Alimentation")).toBeOnTheScreen();
    expect(getByText(monthTitleFr(currentMonthKey()))).toBeOnTheScreen();
    expect(getByText("La catégorie et le mois ne peuvent pas être modifiés.")).toBeOnTheScreen();
    expect(getByDisplayValue("500,000")).toBeOnTheScreen();
    expect(getByDisplayValue("80")).toBeOnTheScreen();
    expect(getByText("Supprimer le budget")).toBeOnTheScreen();
  });

  it("submits only the changed limit and threshold", async () => {
    mockedUpdate.mockResolvedValue(sampleBudget());
    const user = userEvent.setup();
    const { getByRole, findByLabelText } = await renderScreen({ budgetId: "bud-1" });

    const limit = await findByLabelText("Limite (TND)");
    await user.clear(limit);
    await user.type(limit, "650,250");
    await user.press(getByRole("button", { name: "Enregistrer les modifications" }));

    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith("bud-1", {
        amountLimit: "650.250",
        alertThreshold: 80,
      });
    });
    expect(navigation.goBack).toHaveBeenCalled();
  });

  it("deletes only after a second confirming press", async () => {
    mockedDelete.mockResolvedValue(undefined);
    const user = userEvent.setup();
    const { findByRole, getByText } = await renderScreen({ budgetId: "bud-1" });

    const deleteButton = await findByRole("button", { name: "Supprimer le budget" });
    await user.press(deleteButton); // arms the confirmation
    expect(getByText("Confirmer la suppression ?")).toBeOnTheScreen();
    expect(mockedDelete).not.toHaveBeenCalled();

    await user.press(deleteButton); // confirms
    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("bud-1");
    });
    expect(navigation.goBack).toHaveBeenCalled();
  });
});
