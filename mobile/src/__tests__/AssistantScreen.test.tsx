/** AssistantScreen tests (Task 8): chips, month stepper, answers, figures. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { askAssistant } from "../api/assistant";
import type { AssistantAnswer } from "../api/types";
import { AssistantScreen } from "../screens/assistant/AssistantScreen";
import { ThemeProvider } from "../theme/ThemeProvider";
import { currentMonthKey, monthTitleFr, shiftMonthKey } from "../utils/dates";

jest.mock("../api/assistant", () => ({
  askAssistant: jest.fn(),
}));

const mockedAsk = jest.mocked(askAssistant);

function answerFixture(overrides: Partial<AssistantAnswer> = {}): AssistantAnswer {
  return {
    type: "total_by_category",
    period: currentMonthKey(),
    answer:
      "Sur décembre 2026, vos dépenses totalisent 175.500 TND : Alimentation 150.500 TND, Transport 25.000 TND.",
    figures: {
      period: currentMonthKey(),
      total: "175.500",
      categories: [
        { categoryId: "cat-food", name: "Alimentation", total: "150.500", count: 2 },
        { categoryId: "cat-transport", name: "Transport", total: "25.000", count: 1 },
      ],
    },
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
        <AssistantScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("AssistantScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders the five suggested question chips and the empty state", async () => {
    const { getByText } = await renderScreen();
    expect(getByText("Assistant financier")).toBeOnTheScreen();
    expect(getByText("Total par catégorie")).toBeOnTheScreen();
    expect(getByText("Plus grosse dépense")).toBeOnTheScreen();
    expect(getByText("État des budgets")).toBeOnTheScreen();
    expect(getByText("Évolution vs mois dernier")).toBeOnTheScreen();
    expect(getByText("Principaux commerçants")).toBeOnTheScreen();
    expect(
      getByText("Aucune question pour l'instant. Touchez une suggestion pour commencer."),
    ).toBeOnTheScreen();
  });

  it("asks a period question with the selected month and renders the answer + figures", async () => {
    mockedAsk.mockResolvedValue(answerFixture());
    const user = userEvent.setup();
    const { getByText } = await renderScreen();

    await user.press(getByText("Total par catégorie"));

    await waitFor(() => {
      expect(mockedAsk).toHaveBeenCalledWith({
        type: "total_by_category",
        period: currentMonthKey(),
      });
    });
    // The user bubble echoes the question with the month.
    expect(getByText(`Total par catégorie — ${monthTitleFr(currentMonthKey())}`)).toBeOnTheScreen();
    // The French answer (raw backend sentence) and the figures it was built from.
    await waitFor(() => {
      expect(getByText(/totalisent 175\.500 TND/)).toBeOnTheScreen();
    });
    expect(getByText("Chiffres utilisés")).toBeOnTheScreen();
    expect(getByText("Total")).toBeOnTheScreen();
    expect(getByText("175,500 TND")).toBeOnTheScreen();
    expect(getByText("Alimentation (2)")).toBeOnTheScreen();
    expect(getByText("150,500 TND")).toBeOnTheScreen();
  });

  it("asks current-month questions without a period", async () => {
    mockedAsk.mockResolvedValue(
      answerFixture({
        type: "budget_status",
        answer: "Décembre 2026 : 1 budget sur 2 est dépassé.",
        figures: {
          period: currentMonthKey(),
          budgets: [
            {
              budgetId: "b-1",
              categoryId: "cat-food",
              name: "Alimentation",
              spent: "120.000",
              limit: "100.000",
              state: "exceeded",
            },
          ],
        },
      }),
    );
    const user = userEvent.setup();
    const { getByText } = await renderScreen();

    await user.press(getByText("État des budgets"));

    await waitFor(() => {
      expect(mockedAsk).toHaveBeenCalledWith({ type: "budget_status" });
    });
    await waitFor(() => {
      expect(getByText("Alimentation")).toBeOnTheScreen();
      expect(getByText("120,000 TND / 100,000 TND — dépassé")).toBeOnTheScreen();
    });
  });

  it("the month stepper shifts the period of the next question", async () => {
    mockedAsk.mockResolvedValue(answerFixture());
    const user = userEvent.setup();
    const { getByLabelText, getByText } = await renderScreen();

    const previous = shiftMonthKey(currentMonthKey(), -1);
    await user.press(getByLabelText("Mois précédent"));
    expect(getByText(monthTitleFr(previous))).toBeOnTheScreen();

    await user.press(getByText("Plus grosse dépense"));
    await waitFor(() => {
      expect(mockedAsk).toHaveBeenCalledWith({ type: "biggest_expense", period: previous });
    });
  });

  it("renders an error bubble when the question fails", async () => {
    mockedAsk.mockRejectedValue(new Error("network"));
    const user = userEvent.setup();
    const { getByText } = await renderScreen();

    await user.press(getByText("Principaux commerçants"));

    await waitFor(() => {
      expect(getByText("Impossible d'obtenir la réponse. Réessayez.")).toBeOnTheScreen();
    });
  });
});
