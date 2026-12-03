/** TransactionFormScreen tests: validation, TND formatting, create & edit flows. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { fetchCategories } from "../api/categories";
import { ApiRequestError } from "../api/client";
import { createTransaction, fetchTransaction, updateTransaction } from "../api/transactions";
import type { Category, Transaction } from "../api/types";
import type { TransactionFormScreenProps } from "../navigation/types";
import { TransactionFormScreen } from "../screens/transactions/TransactionFormScreen";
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

const mockedCategories = jest.mocked(fetchCategories);
const mockedFetchOne = jest.mocked(fetchTransaction);
const mockedCreate = jest.mocked(createTransaction);
const mockedUpdate = jest.mocked(updateTransaction);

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
    id: "cat-salary",
    name: "Salaire",
    kind: "income",
    color: "#059669",
    createdAt: "2026-11-01T00:00:00Z",
    version: 1,
  },
];

const existingTransaction: Transaction = {
  id: "tx-42",
  type: "expense",
  amount: "75.250",
  currency: "TND",
  category: categories[0],
  account: null,
  note: "Pharmacie",
  date: "2026-11-20T00:00:00Z",
  createdAt: "2026-11-20T09:00:00Z",
  version: 1,
};

function navigation() {
  return {
    navigate: jest.fn(),
    goBack: jest.fn(),
  } as unknown as TransactionFormScreenProps["navigation"];
}

function route(params?: { transactionId?: string }): TransactionFormScreenProps["route"] {
  return {
    key: "TransactionForm",
    name: "TransactionForm",
    params,
  } as unknown as TransactionFormScreenProps["route"];
}

async function renderForm(routeProp?: TransactionFormScreenProps["route"]) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <TransactionFormScreen navigation={navigation()} route={routeProp ?? route(undefined)} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("TransactionFormScreen (create mode)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedCategories.mockResolvedValue(categories);
  });

  it("renders the French form", async () => {
    const { getByText, getByLabelText, getByRole } = await renderForm();

    expect(getByText("Ajouter une transaction")).toBeOnTheScreen();
    expect(getByLabelText("Montant (TND)")).toBeOnTheScreen();
    expect(getByLabelText("Note (optionnelle)")).toBeOnTheScreen();
    expect(getByLabelText("Date (JJ/MM/AAAA)")).toBeOnTheScreen();
    expect(getByRole("button", { name: "Dépense" })).toBeOnTheScreen();
    expect(getByRole("button", { name: "Revenu" })).toBeOnTheScreen();
    await waitFor(() => {
      expect(getByText("Alimentation")).toBeOnTheScreen(); // expense chips
    });
  });

  it("shows French validation errors on empty submission", async () => {
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderForm();

    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));

    await waitFor(() => {
      expect(getByText("Le montant est requis")).toBeOnTheScreen();
      expect(getByText("Date invalide (JJ/MM/AAAA)")).toBeOnTheScreen();
    });
    expect(mockedCreate).not.toHaveBeenCalled();
  });

  it("rejects amounts with more than three decimals", async () => {
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderForm();

    await user.type(getByLabelText("Montant (TND)"), "12,5435");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));

    await waitFor(() => {
      expect(getByText("Montant invalide (maximum 3 décimales)")).toBeOnTheScreen();
    });
    expect(mockedCreate).not.toHaveBeenCalled();
  });

  it("normalizes the French comma and submits a 3-decimal payload", async () => {
    mockedCreate.mockResolvedValueOnce(existingTransaction);
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderForm();

    await user.type(getByLabelText("Montant (TND)"), "12,5");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.type(getByLabelText("Note (optionnelle)"), "Courses Monoprix");
    await user.press(getByText("Alimentation")); // select the category chip
    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith({
        type: "expense",
        amount: "12.500",
        categoryId: "cat-food",
        accountId: null,
        note: "Courses Monoprix",
        date: "2026-12-01T00:00:00Z",
      });
    });
  });

  it("shows a French banner when the server rejects the payload", async () => {
    mockedCreate.mockRejectedValueOnce(
      new ApiRequestError(422, "category_kind_mismatch", "The category does not match."),
    );
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderForm();

    await user.type(getByLabelText("Montant (TND)"), "10");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));

    await waitFor(() => {
      expect(getByText("Cette catégorie ne correspond pas au type choisi.")).toBeOnTheScreen();
    });
  });
});

describe("TransactionFormScreen (edit mode)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedCategories.mockResolvedValue(categories);
    mockedFetchOne.mockResolvedValue(existingTransaction);
  });

  it("prefills the form from the existing transaction", async () => {
    const { getByLabelText, getByText, getByRole } = await renderForm(
      route({ transactionId: "tx-42" }),
    );

    await waitFor(() => {
      expect(getByLabelText("Montant (TND)")).toHaveProp("value", "75,250");
    });
    expect(getByLabelText("Note (optionnelle)")).toHaveProp("value", "Pharmacie");
    expect(getByLabelText("Date (JJ/MM/AAAA)")).toHaveProp("value", "20/11/2026");
    expect(getByText("Modifier la transaction")).toBeOnTheScreen();
    expect(getByRole("button", { name: "Enregistrer les modifications" })).toBeOnTheScreen();
  });

  it("submits an update with the changed amount", async () => {
    mockedUpdate.mockResolvedValueOnce(existingTransaction);
    const user = userEvent.setup();
    const { getByLabelText, getByRole } = await renderForm(route({ transactionId: "tx-42" }));

    await waitFor(() => {
      expect(getByLabelText("Montant (TND)")).toHaveProp("value", "75,250");
    });
    await user.clear(getByLabelText("Montant (TND)"));
    await user.type(getByLabelText("Montant (TND)"), "80");
    await user.press(getByRole("button", { name: "Enregistrer les modifications" }));

    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith("tx-42", {
        type: "expense",
        amount: "80.000",
        categoryId: "cat-food",
        accountId: null,
        note: "Pharmacie",
        date: "2026-11-20T00:00:00Z",
      });
    });
  });
});
