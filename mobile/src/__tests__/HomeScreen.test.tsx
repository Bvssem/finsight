/** HomeScreen (dashboard) tests: period chips, summary cards, charts, states. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor, within } from "@testing-library/react-native";
import { fetchStatsSummary } from "../api/stats";
import type { StatsSummary } from "../api/types";
import type { HomeNavigationProp } from "../navigation/types";
import { HomeScreen } from "../screens/HomeScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/stats", () => ({
  fetchStatsSummary: jest.fn(),
}));

const mockedFetch = jest.mocked(fetchStatsSummary);
const navigation = {
  navigate: jest.fn(),
  goBack: jest.fn(),
} as unknown as HomeNavigationProp;

const NBSP = "\u00A0";

function summaryFixture(overrides: Partial<StatsSummary> = {}): StatsSummary {
  return {
    currency: "TND",
    months: 6,
    period: { dateFrom: "2026-07-01T00:00:00Z", dateTo: "2027-01-01T00:00:00Z" },
    totals: { income: "1200.000", expense: "135.751", balance: "1064.249" },
    byCategory: {
      expense: [
        {
          categoryId: "cat-food",
          name: "Alimentation",
          color: "#F59E0B",
          total: "100.000",
          count: 2,
          share: 0.7367,
        },
        {
          categoryId: "cat-transport",
          name: "Transport",
          color: "#0EA5E9",
          total: "35.751",
          count: 1,
          share: 0.2633,
        },
      ],
      income: [
        {
          categoryId: "cat-salary",
          name: "Salaire",
          color: "#059669",
          total: "1200.000",
          count: 1,
          share: 1,
        },
      ],
    },
    monthly: [
      { month: "2026-07", income: "0.000", expense: "10.000", balance: "-10.000" },
      { month: "2026-08", income: "0.000", expense: "0.000", balance: "0.000" },
      { month: "2026-09", income: "0.000", expense: "0.000", balance: "0.000" },
      { month: "2026-10", income: "0.000", expense: "0.000", balance: "0.000" },
      { month: "2026-11", income: "0.000", expense: "0.000", balance: "0.000" },
      { month: "2026-12", income: "1200.000", expense: "125.751", balance: "1074.249" },
    ],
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
        <HomeScreen navigation={navigation} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("HomeScreen (dashboard)", () => {
  beforeEach(() => {
    mockedFetch.mockReset();
    jest.mocked(navigation.navigate).mockReset();
  });

  it("renders the French period chips and section titles", async () => {
    mockedFetch.mockResolvedValue(summaryFixture());
    const { getByText, getByRole } = await renderScreen();

    expect(getByRole("button", { name: "Ce mois" })).toBeOnTheScreen();
    expect(getByRole("button", { name: "3 mois" })).toBeOnTheScreen();
    expect(getByRole("button", { name: "6 mois" })).toBeOnTheScreen();
    expect(getByRole("button", { name: "12 mois" })).toBeOnTheScreen();
    await waitFor(() => {
      expect(getByText("Dépenses par catégorie")).toBeOnTheScreen();
    });
    expect(getByText("Évolution mensuelle")).toBeOnTheScreen();
  });

  it("renders the summary cards with French amount formatting", async () => {
    mockedFetch.mockResolvedValue(summaryFixture());
    const { getAllByText, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText(`1${NBSP}200,000 TND`)).toBeOnTheScreen();
    });
    // "Revenus"/"Dépenses" appear in the summary cards and the chart legend.
    expect(getAllByText("Revenus").length).toBeGreaterThanOrEqual(2);
    expect(getByText("135,751 TND")).toBeOnTheScreen();
    expect(getAllByText("Dépenses").length).toBeGreaterThanOrEqual(2);
    expect(getByText("Solde")).toBeOnTheScreen();
    expect(getByText(`1${NBSP}064,249 TND`)).toBeOnTheScreen();
  });

  it("renders the donut chart and the category legend with French percentages", async () => {
    mockedFetch.mockResolvedValue(summaryFixture());
    const { getByTestId, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByTestId("chart-pie")).toBeOnTheScreen();
    });
    expect(getByText("Alimentation")).toBeOnTheScreen();
    expect(getByText("100,000 TND")).toBeOnTheScreen();
    expect(getByText(`73,7${NBSP}%`)).toBeOnTheScreen();
    expect(getByText("Transport")).toBeOnTheScreen();
    expect(getByText("35,751 TND")).toBeOnTheScreen();
    expect(getByText(`26,3${NBSP}%`)).toBeOnTheScreen();
  });

  it("renders the stacked monthly trend chart with French month labels", async () => {
    mockedFetch.mockResolvedValue(summaryFixture());
    const { getByTestId, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByTestId("chart-bar")).toBeOnTheScreen();
    });
    const barChart = getByTestId("chart-bar");
    expect(within(barChart).getByText(/juil\. 26/)).toBeOnTheScreen();
    expect(within(barChart).getByText(/déc\. 26/)).toBeOnTheScreen();
    expect(getByText("Mes transactions")).toBeOnTheScreen();
  });

  it("shows the empty-category message when there are no expenses", async () => {
    mockedFetch.mockResolvedValue(
      summaryFixture({
        totals: { income: "0.000", expense: "0.000", balance: "0.000" },
        byCategory: { expense: [], income: [] },
      }),
    );
    const { getByText, queryByTestId } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Aucune dépense sur la période")).toBeOnTheScreen();
    });
    expect(queryByTestId("chart-pie")).toBeNull();
  });

  it("shows an error state with a retry button on failure", async () => {
    mockedFetch.mockRejectedValueOnce(new Error("network down"));
    const { getByText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Une erreur est survenue")).toBeOnTheScreen();
    });
    expect(getByRole("button", { name: "Réessayer" })).toBeOnTheScreen();
  });

  it("shows a negative balance with a minus sign", async () => {
    mockedFetch.mockResolvedValue(
      summaryFixture({
        totals: { income: "100.000", expense: "135.751", balance: "-35.751" },
      }),
    );
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText(`-${NBSP}35,751 TND`)).toBeOnTheScreen();
    });
  });

  it("refetches with the selected period when a chip is pressed", async () => {
    mockedFetch.mockResolvedValue(summaryFixture());
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenCalledWith(6);
    });
    await user.press(getByRole("button", { name: "Ce mois" }));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith(1);
    });
  });

  it("navigates to the transactions list", async () => {
    mockedFetch.mockResolvedValue(summaryFixture());
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Mes transactions" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Mes transactions" }));
    expect(navigation.navigate).toHaveBeenCalledWith("Transactions");
  });

  it("navigates to the ML insights screen", async () => {
    mockedFetch.mockResolvedValue(summaryFixture());
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Insights" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Insights" }));
    expect(navigation.navigate).toHaveBeenCalledWith("Insights");
  });
});
