/** TransactionFormScreen tests: validation, TND formatting, create & edit flows,
 * plus the scope selector and the ML scope suggestion (task 9) and the
 * optional location capture (Task 10). */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, userEvent, waitFor } from "@testing-library/react-native";
import * as Location from "expo-location";
import { fetchCategories } from "../api/categories";
import { ApiRequestError } from "../api/client";
import { suggestCategories, suggestScope } from "../api/ml";
import { createTransaction, fetchTransaction, updateTransaction } from "../api/transactions";
import type { Category, Transaction } from "../api/types";
import { t } from "../i18n/fr";
import type { TransactionFormScreenProps } from "../navigation/types";
import { TransactionFormScreen } from "../screens/transactions/TransactionFormScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("expo-location", () => ({
  requestForegroundPermissionsAsync: jest.fn(),
  getCurrentPositionAsync: jest.fn(),
}));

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

jest.mock("../api/ml", () => ({
  suggestCategories: jest.fn(),
  suggestScope: jest.fn(),
  autoLabelCategories: jest.fn(),
  listAnomalies: jest.fn(),
  listRecommendations: jest.fn(),
}));

const mockedCategories = jest.mocked(fetchCategories);
const mockedFetchOne = jest.mocked(fetchTransaction);
const mockedCreate = jest.mocked(createTransaction);
const mockedUpdate = jest.mocked(updateTransaction);
const mockedSuggestCategories = jest.mocked(suggestCategories);
const mockedSuggestScope = jest.mocked(suggestScope);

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
  scope: null,

  latitude: null,
  longitude: null,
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
    mockedSuggestCategories.mockResolvedValue({ trained: false, samples: 0, items: [] });
    mockedSuggestScope.mockResolvedValue({
      source: "cold_start",
      scope: null,
      confidence: null,
      labelled: 0,
      minimumSamples: 10,
      minimumPerClass: 5,
    });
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
        scope: null,

        latitude: null,
        longitude: null,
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
    mockedSuggestCategories.mockResolvedValue({ trained: false, samples: 0, items: [] });
    mockedSuggestScope.mockResolvedValue({
      source: "cold_start",
      scope: null,
      confidence: null,
      labelled: 0,
      minimumSamples: 10,
      minimumPerClass: 5,
    });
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
        scope: null,

        latitude: null,
        longitude: null,
      });
    });
  });
});

describe("TransactionFormScreen (scope, task 9)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedCategories.mockResolvedValue(categories);
    mockedSuggestCategories.mockResolvedValue({ trained: false, samples: 0, items: [] });
    mockedSuggestScope.mockResolvedValue({
      source: "cold_start",
      scope: null,
      confidence: null,
      labelled: 0,
      minimumSamples: 10,
      minimumPerClass: 5,
    });
  });

  it("renders the scope selector and submits the chosen scope", async () => {
    mockedCreate.mockResolvedValueOnce(existingTransaction);
    const user = userEvent.setup();
    const { getByLabelText, getByRole } = await renderForm();

    expect(getByRole("button", { name: "Non définie" })).toBeOnTheScreen();
    expect(getByRole("button", { name: "Personnel" })).toBeOnTheScreen();
    expect(getByRole("button", { name: "Professionnel" })).toBeOnTheScreen();

    await user.type(getByLabelText("Montant (TND)"), "10");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.press(getByRole("button", { name: "Professionnel" }));
    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith(expect.objectContaining({ scope: "professional" }));
    });
  });

  it("shows the ML scope suggestion for the typed note and applies it on tap", async () => {
    mockedCreate.mockResolvedValueOnce(existingTransaction);
    mockedSuggestScope.mockResolvedValue({
      source: "cold_start",
      scope: "professional",
      confidence: 0.64,
      labelled: 0,
      minimumSamples: 10,
      minimumPerClass: 5,
    });
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText, findByLabelText } = await renderForm();

    await user.type(getByLabelText("Montant (TND)"), "10");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.type(getByLabelText("Note (optionnelle)"), "Facture client ABC");

    const suggestion = await findByLabelText("Appliquer la portée suggérée", { timeout: 5000 });
    expect(getByText("Professionnel · 64 %")).toBeOnTheScreen();

    await user.press(suggestion);
    expect(getByRole("button", { name: "Professionnel" })).toHaveProp(
      "accessibilityState",
      expect.objectContaining({ selected: true }),
    );

    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));
    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith(expect.objectContaining({ scope: "professional" }));
    });
  });

  it("hides the suggestion once the user corrected the scope by hand", async () => {
    mockedCreate.mockResolvedValueOnce(existingTransaction);
    mockedSuggestScope.mockResolvedValue({
      source: "cold_start",
      scope: "professional",
      confidence: 0.64,
      labelled: 0,
      minimumSamples: 10,
      minimumPerClass: 5,
    });
    const user = userEvent.setup();
    const { getByLabelText, getByRole, findByLabelText, queryByLabelText } = await renderForm();

    await user.type(getByLabelText("Montant (TND)"), "10");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.type(getByLabelText("Note (optionnelle)"), "Facture client ABC");
    await findByLabelText("Appliquer la portée suggérée", { timeout: 5000 });

    // Correction: the user overrides the professional suggestion by hand.
    await user.press(getByRole("button", { name: "Personnel" }));
    await waitFor(() => {
      expect(queryByLabelText("Appliquer la portée suggérée")).toBeNull();
    });

    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));
    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith(expect.objectContaining({ scope: "personal" }));
    });
  });

  it("shows no suggestion when the model is not confident", async () => {
    mockedSuggestScope.mockResolvedValue({
      source: "cold_start",
      scope: null,
      confidence: 0.53,
      labelled: 0,
      minimumSamples: 10,
      minimumPerClass: 5,
    });
    const user = userEvent.setup();
    const { getByLabelText, queryByLabelText } = await renderForm();

    await user.type(getByLabelText("Note (optionnelle)"), "xyz abc def");
    await new Promise((resolve) => setTimeout(resolve, 1200));

    expect(queryByLabelText("Appliquer la portée suggérée")).toBeNull();
  });

  it("prefills the scope in edit mode and submits the cleared value", async () => {
    mockedFetchOne.mockResolvedValue({ ...existingTransaction, scope: "professional" });
    mockedUpdate.mockResolvedValueOnce(existingTransaction);
    const user = userEvent.setup();
    const { getByLabelText, getByRole } = await renderForm(route({ transactionId: "tx-42" }));

    await waitFor(() => {
      expect(getByLabelText("Montant (TND)")).toHaveProp("value", "75,250");
    });
    expect(getByRole("button", { name: "Professionnel" })).toHaveProp(
      "accessibilityState",
      expect.objectContaining({ selected: true }),
    );

    await user.press(getByRole("button", { name: "Non définie" }));
    await user.press(getByRole("button", { name: "Enregistrer les modifications" }));

    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith("tx-42", expect.objectContaining({ scope: null }));
    });
  });
});

describe("TransactionFormScreen (location capture)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedCategories.mockResolvedValue(categories);
    mockedFetchOne.mockResolvedValue(existingTransaction);
    jest.mocked(Location.requestForegroundPermissionsAsync).mockResolvedValue({
      granted: true,
      status: "granted",
    } as Awaited<ReturnType<typeof Location.requestForegroundPermissionsAsync>>);
    jest.mocked(Location.getCurrentPositionAsync).mockResolvedValue({
      coords: { latitude: 36.8065, longitude: 10.1815 },
    } as Awaited<ReturnType<typeof Location.getCurrentPositionAsync>>);
  });

  it("captures the position and submits it with the create payload", async () => {
    mockedCreate.mockResolvedValueOnce(existingTransaction);
    const user = userEvent.setup();
    const { getByLabelText, getByRole, getByText } = await renderForm();

    await user.press(getByRole("button", { name: t("transactionForm.location.capture") }));

    await waitFor(() => {
      expect(getByLabelText(t("transactionForm.location.captured"))).toBeTruthy();
    });
    expect(getByText("36.8065, 10.1815")).toBeOnTheScreen();

    await user.type(getByLabelText("Montant (TND)"), "12,5");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith(
        expect.objectContaining({ latitude: 36.8065, longitude: 10.1815 }),
      );
    });
  });

  it("removes a captured position before submitting", async () => {
    mockedCreate.mockResolvedValueOnce(existingTransaction);
    const user = userEvent.setup();
    const { getByLabelText, getByRole } = await renderForm();

    await user.press(getByRole("button", { name: t("transactionForm.location.capture") }));
    await waitFor(() => {
      expect(getByLabelText(t("transactionForm.location.captured"))).toBeTruthy();
    });
    await user.press(getByRole("button", { name: t("transactionForm.location.remove") }));

    // Back to the capture button: the position is gone.
    expect(getByRole("button", { name: t("transactionForm.location.capture") })).toBeTruthy();

    await user.type(getByLabelText("Montant (TND)"), "12,5");
    await user.type(getByLabelText("Date (JJ/MM/AAAA)"), "01/12/2026");
    await user.press(getByRole("button", { name: "Enregistrer la transaction" }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith(
        expect.objectContaining({ latitude: null, longitude: null }),
      );
    });
  });

  it("shows a French banner when the permission is denied", async () => {
    jest.mocked(Location.requestForegroundPermissionsAsync).mockResolvedValueOnce({
      granted: false,
      status: "denied",
    } as Awaited<ReturnType<typeof Location.requestForegroundPermissionsAsync>>);
    const user = userEvent.setup();
    const { getByRole } = await renderForm();

    await user.press(getByRole("button", { name: t("transactionForm.location.capture") }));

    expect(await screen.findByText(t("transactionForm.location.permissionDenied"))).toBeTruthy();
    expect(getByRole("button", { name: t("transactionForm.location.capture") })).toBeTruthy(); // still capturable after a denial
  });

  it("prefills an existing location in edit mode and can clear it", async () => {
    const located: Transaction = {
      ...existingTransaction,
      latitude: 36.8065,
      longitude: 10.1815,
    };
    mockedFetchOne.mockResolvedValueOnce(located);
    mockedUpdate.mockResolvedValueOnce(located);
    const user = userEvent.setup();
    const { getByRole } = await renderForm(route({ transactionId: "tx-42" }));

    expect(await screen.findByText("36.8065, 10.1815")).toBeTruthy();

    await user.press(getByRole("button", { name: t("transactionForm.location.remove") }));
    await user.press(getByRole("button", { name: "Enregistrer les modifications" }));

    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith(
        "tx-42",
        expect.objectContaining({ latitude: null, longitude: null }),
      );
    });
    expect(screen.queryByLabelText(t("transactionForm.location.captured"))).toBeNull();
  });
});
