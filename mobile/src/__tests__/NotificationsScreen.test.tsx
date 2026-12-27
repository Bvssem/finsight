/** NotificationsScreen tests (Sprint 8 + Task 8): inbox, toggles, anomaly alerts. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import {
  fetchNotificationSettings,
  fetchNotifications,
  updateNotificationSettings,
} from "../api/notifications";
import type { NotificationList, NotificationSettings } from "../api/types";
import { NotificationsScreen } from "../screens/notifications/NotificationsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/notifications", () => ({
  fetchNotifications: jest.fn(),
  fetchNotificationSettings: jest.fn(),
  updateNotificationSettings: jest.fn(),
  markNotificationRead: jest.fn(),
  markAllNotificationsRead: jest.fn(),
}));

const mockedList = jest.mocked(fetchNotifications);
const mockedSettings = jest.mocked(fetchNotificationSettings);
const mockedUpdate = jest.mocked(updateNotificationSettings);

function settingsFixture(overrides: Partial<NotificationSettings> = {}): NotificationSettings {
  return { budgetAlerts: true, weeklyReport: false, anomalyAlerts: true, ...overrides };
}

function listFixture(): NotificationList {
  return {
    unreadCount: 2,
    items: [
      {
        id: "n-1",
        type: "anomaly_alert",
        title: "Dépense atypique — Alimentation",
        body: "2000.000 TND (« grosse courses ») : montant atypique pour Alimentation.",
        data: { transaction_id: "t-1" },
        readAt: null,
        createdAt: "2026-12-20T10:00:00Z",
      },
      {
        id: "n-2",
        type: "budget_alert",
        title: "Budget dépassé — Alimentation",
        body: "120.000 TND dépensés sur une limite de 100.000 TND (2026-12).",
        data: { state: "exceeded" },
        readAt: null,
        createdAt: "2026-12-19T10:00:00Z",
      },
    ],
  };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <NotificationsScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("NotificationsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedList.mockResolvedValue({ items: [], unreadCount: 0 });
    mockedSettings.mockResolvedValue(settingsFixture());
  });

  it("renders the three preference toggles with their French labels", async () => {
    const { getByText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Préférences d'alerte")).toBeOnTheScreen();
    });
    expect(getByText("Alertes de budget")).toBeOnTheScreen();
    expect(getByText("Rapport hebdomadaire")).toBeOnTheScreen();
    expect(getByText("Alertes de dépense atypique")).toBeOnTheScreen();
  });

  it("renders budget and anomaly alerts in the inbox", async () => {
    mockedList.mockResolvedValue(listFixture());
    const { getByText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Dépense atypique — Alimentation")).toBeOnTheScreen();
    });
    expect(getByText("Budget dépassé — Alimentation")).toBeOnTheScreen();
    expect(getByText(/montant atypique pour Alimentation/)).toBeOnTheScreen();
  });

  it("toggling the anomaly preference sends only that field", async () => {
    const user = userEvent.setup();
    const { getByText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Alertes de dépense atypique")).toBeOnTheScreen();
    });

    await user.press(getByText("Alertes de dépense atypique"));

    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith({ anomalyAlerts: false });
    });
  });

  it("toggling the budget preference stays independent", async () => {
    const user = userEvent.setup();
    const { getByText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Alertes de budget")).toBeOnTheScreen();
    });

    await user.press(getByText("Alertes de budget"));

    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith({ budgetAlerts: false });
    });
    expect(mockedUpdate).not.toHaveBeenCalledWith(
      expect.objectContaining({ anomalyAlerts: false }),
    );
  });
});
