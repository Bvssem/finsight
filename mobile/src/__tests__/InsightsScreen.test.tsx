/** InsightsScreen tests (Phase 4): anomalies, recommendations, auto-label. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { autoLabelCategories, listAnomalies, listRecommendations } from "../api/ml";
import type {
  AutoLabelResult,
  MlAnomaliesResult,
  MlRecommendationsResult,
} from "../api/types";
import { InsightsScreen } from "../screens/insights/InsightsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/ml", () => ({
  suggestCategories: jest.fn(),
  listAnomalies: jest.fn(),
  listRecommendations: jest.fn(),
  autoLabelCategories: jest.fn(),
}));

const mockedAnomalies = jest.mocked(listAnomalies);
const mockedRecommendations = jest.mocked(listRecommendations);
const mockedAutoLabel = jest.mocked(autoLabelCategories);

function anomaliesFixture(): MlAnomaliesResult {
  return {
    windowDays: 180,
    scanned: 12,
    items: [
      {
        transactionId: "t-1",
        categoryId: "cat-food",
        categoryName: "Alimentation",
        note: "grosse courses",
        date: "2026-12-01T10:00:00Z",
        amount: "500.000",
        median: "30.000",
        sampleSize: 8,
        zScore: 31.7,
        severity: "high",
      },
      {
        transactionId: "t-2",
        categoryId: null,
        categoryName: null,
        note: null,
        date: "2026-12-02T10:00:00Z",
        amount: "400.000",
        median: "25.000",
        sampleSize: 8,
        zScore: 21.4,
        severity: "medium",
      },
    ],
  };
}

function recommendationsFixture(): MlRecommendationsResult {
  return {
    items: [
      {
        kind: "budget_overrun_risk",
        categoryId: "cat-food",
        categoryName: "Alimentation",
        note: null,
        budget: "50.000",
        spent: "100.000",
        projection: "516.667",
        amount: null,
        monthlyTotal: null,
        occurrences: null,
        monthsPresent: null,
      },
      {
        kind: "recurring_expense",
        categoryId: null,
        categoryName: null,
        note: "Netflix abonnement",
        budget: null,
        spent: null,
        projection: null,
        amount: "45.000",
        monthlyTotal: null,
        occurrences: 3,
        monthsPresent: null,
      },
      {
        kind: "budget_suggestion",
        categoryId: "cat-transport",
        categoryName: "Transport",
        note: null,
        budget: null,
        spent: null,
        projection: null,
        amount: "100.000",
        monthlyTotal: null,
        occurrences: null,
        monthsPresent: 2,
      },
      {
        kind: "savings_hint",
        categoryId: "cat-food",
        categoryName: "Alimentation",
        note: null,
        budget: null,
        spent: null,
        projection: null,
        amount: "60.000",
        monthlyTotal: "300.000",
        occurrences: null,
        monthsPresent: null,
      },
    ],
  };
}

function previewFixture(overrides: Partial<AutoLabelResult> = {}): AutoLabelResult {
  return {
    trained: true,
    candidates: 3,
    labeled: 2,
    skipped: 1,
    averageConfidence: 0.87,
    items: [],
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
        <InsightsScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("InsightsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedAnomalies.mockResolvedValue({ windowDays: 180, scanned: 0, items: [] });
    mockedRecommendations.mockResolvedValue({ items: [] });
    // Default preview: model trained but nothing to label.
    mockedAutoLabel.mockResolvedValue(
      previewFixture({ trained: true, candidates: 0, labeled: 0, skipped: 0 }),
    );
  });

  it("renders the anomaly cards with French labels and TND amounts", async () => {
    mockedAnomalies.mockResolvedValue(anomaliesFixture());
    const { getByText } = await renderScreen();

    // Wait for the DATA (the section title renders even while pending).
    await waitFor(() => {
      expect(getByText("grosse courses")).toBeOnTheScreen();
    });
    expect(getByText("Anomalies détectées")).toBeOnTheScreen();
    expect(getByText("12 dépenses analysées")).toBeOnTheScreen();
    expect(getByText("Alimentation")).toBeOnTheScreen();
    expect(getByText("500,000 TND")).toBeOnTheScreen();
    expect(getByText("médiane 30,000 TND · z = 31,7")).toBeOnTheScreen();
    expect(getByText("Gravité : élevée")).toBeOnTheScreen();
    // The uncategorized anomaly falls back to "Sans catégorie".
    expect(getByText("Sans catégorie")).toBeOnTheScreen();
    expect(getByText("Gravité : moyenne")).toBeOnTheScreen();
    expect(mockedAnomalies).toHaveBeenCalledWith(undefined);
  });

  it("renders the recommendation kinds with their detail lines", async () => {
    mockedRecommendations.mockResolvedValue(recommendationsFixture());
    const { getByText } = await renderScreen();

    // Wait for the DATA (the section title renders even while pending).
    await waitFor(() => {
      expect(getByText("Risque de dépassement de budget")).toBeOnTheScreen();
    });
    expect(getByText("Recommandations")).toBeOnTheScreen();
    expect(getByText("Dépensé 100,000 TND · Budget 50,000 TND")).toBeOnTheScreen();
    expect(getByText("Projection fin de mois : 516,667 TND")).toBeOnTheScreen();
    expect(getByText("Netflix abonnement")).toBeOnTheScreen();
    expect(getByText("Dépense récurrente probable")).toBeOnTheScreen();
    expect(getByText("≈ 45,000 TND / mois · 3 occurrence(s)")).toBeOnTheScreen();
    expect(getByText("Budget suggéré")).toBeOnTheScreen();
    expect(
      getByText("Montant suggéré : 100,000 TND / mois · 2 mois actifs sur les 3 derniers"),
    ).toBeOnTheScreen();
    expect(getByText("Piste d'économies")).toBeOnTheScreen();
    expect(
      getByText("≈ 60,000 TND / mois libérables · Total mensuel moyen : 300,000 TND"),
    ).toBeOnTheScreen();
  });

  it("shows the empty states when there is nothing to report", async () => {
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Aucune anomalie détectée sur la période.")).toBeOnTheScreen();
    });
    expect(getByText("Aucune recommandation pour le moment.")).toBeOnTheScreen();
    expect(getByText("Aucune transaction à catégoriser.")).toBeOnTheScreen();
  });

  it("shows the not-trained hint when the model has no history", async () => {
    mockedAutoLabel.mockResolvedValue(
      previewFixture({ trained: false, candidates: 0, labeled: 0, skipped: 0 }),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(
        getByText("Pas encore assez d'historique étiqueté pour entraîner le modèle."),
      ).toBeOnTheScreen();
    });
  });

  it("previews the candidate count then runs the audited auto-labeling", async () => {
    mockedAutoLabel.mockResolvedValueOnce(previewFixture({ candidates: 3, labeled: 2 }));
    const user = userEvent.setup();
    const { getByText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(
        getByText("3 transaction(s) peuvent être catégorisées automatiquement"),
      ).toBeOnTheScreen();
    });

    // The preview is a dry run; the button press applies for real.
    expect(mockedAutoLabel).toHaveBeenLastCalledWith(true);

    mockedAutoLabel.mockResolvedValueOnce(
      previewFixture({ candidates: 3, labeled: 2, skipped: 1, averageConfidence: 0.87 }),
    );
    await user.press(getByRole("button", { name: "Catégoriser automatiquement" }));

    await waitFor(() => {
      expect(getByText("2 transaction(s) catégorisée(s)")).toBeOnTheScreen();
    });
    expect(getByText("1 ignorée(s) (confiance insuffisante)")).toBeOnTheScreen();
    expect(getByText("Confiance moyenne : 87 %")).toBeOnTheScreen();
    // The apply call happened with dryRun=false (the invalidation refetch
    // of the preview afterwards calls it with true again).
    expect(mockedAutoLabel).toHaveBeenCalledWith(false);
  });
});
