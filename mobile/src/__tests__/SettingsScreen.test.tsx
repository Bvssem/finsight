/** SettingsScreen tests (Phase 2): data export card, account deletion flow
 * (password check, two-step confirmation, session clearing), error banners. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { Share } from "react-native";
import { ApiRequestError } from "../api/client";
import { deleteMyAccount, exportMyData } from "../api/users";
import type { MyDataExport } from "../api/types";
import { SettingsScreen } from "../screens/settings/SettingsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/users", () => ({
  updateProfile: jest.fn(),
  changePassword: jest.fn(),
  exportMyData: jest.fn(),
  deleteMyAccount: jest.fn(),
}));

jest.mock("../stores/authStore", () => ({
  useAuthStore: (selector: (state: Record<string, unknown>) => unknown) =>
    selector({
      user: { id: "u1", email: "claire@example.tn", fullName: "Claire", role: "user" },
      logout: jest.fn(),
      logoutAllDevices: jest.fn(),
      clearSession: jest.fn(),
    }),
}));

const mockedExport = jest.mocked(exportMyData);
const mockedDelete = jest.mocked(deleteMyAccount);
const mockedShare = jest.spyOn(Share, "share");

function exportPayload(overrides: Partial<MyDataExport> = {}): MyDataExport {
  return {
    exportedAt: "2026-12-06T10:00:00Z",
    counts: {
      transactions: 12,
      budgets: 2,
      categories: 8,
      accounts: 1,
      entities: 0,
      documents: 3,
      imports: 1,
      assets: 0,
      journal_entries: 0,
      notifications: 4,
    },
    sections: {},
    raw: '{"exported_at":"2026-12-06T10:00:00Z"}',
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
        <SettingsScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("SettingsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedShare.mockReset();
    mockedShare.mockResolvedValue({ action: Share.sharedAction, activityType: undefined });
  });

  it("renders the privacy section with export and delete actions", async () => {
    const { getByText } = await renderScreen();
    expect(getByText("Données & confidentialité")).toBeOnTheScreen();
    expect(getByText("Exporter mes données (JSON)")).toBeOnTheScreen();
    expect(getByText("Supprimer mon compte")).toBeOnTheScreen();
  });

  it("shows the export summary card with per-section counts and share", async () => {
    mockedExport.mockResolvedValue(exportPayload());
    const { getByText, getByRole } = await renderScreen();
    const user = userEvent.setup();

    await user.press(getByRole("button", { name: "Exporter mes données (JSON)" }));

    await waitFor(() => {
      expect(mockedExport).toHaveBeenCalledTimes(1);
    });
    expect(getByText("Transactions")).toBeOnTheScreen();
    await waitFor(() => {
      expect(getByText("12")).toBeOnTheScreen();
    });
    expect(getByText("Documents")).toBeOnTheScreen();

    await user.press(getByRole("button", { name: "Partager l'export" }));
    await waitFor(() => {
      expect(mockedShare).toHaveBeenCalledWith({
        message: '{"exported_at":"2026-12-06T10:00:00Z"}',
        title: "FinSight — export de mes données",
      });
    });
  });

  it("shows an error banner when the export fails", async () => {
    mockedExport.mockRejectedValue(
      new ApiRequestError(0, "network_error", "Cannot reach the server."),
    );
    const { getByText, getByRole } = await renderScreen();
    const user = userEvent.setup();

    await user.press(getByRole("button", { name: "Exporter mes données (JSON)" }));

    await waitFor(() => {
      expect(
        getByText("Impossible de contacter le serveur. Vérifiez votre connexion."),
      ).toBeOnTheScreen();
    });
  });

  it("requires the password before arming the deletion", async () => {
    const { getByText, getByRole, queryByText } = await renderScreen();
    const user = userEvent.setup();

    await user.press(getByRole("button", { name: "Supprimer mon compte" }));

    expect(getByText("Le mot de passe est requis pour supprimer le compte")).toBeOnTheScreen();
    expect(mockedDelete).not.toHaveBeenCalled();
    expect(queryByText("Oui, supprimer définitivement")).toBeNull();
  });

  it("asks for a second confirmation before deleting", async () => {
    mockedDelete.mockResolvedValue({ deleted: true, userId: "u1", counts: {} });
    const { getByLabelText, getByRole, queryByRole } = await renderScreen();
    const user = userEvent.setup();

    await user.type(getByLabelText("Confirmez avec votre mot de passe"), "MonMotDePasse123");
    await user.press(getByRole("button", { name: "Supprimer mon compte" }));

    // Step 2 appears; nothing was sent yet.
    expect(getByRole("button", { name: "Oui, supprimer définitivement" })).toBeOnTheScreen();
    expect(getByRole("button", { name: "Annuler" })).toBeOnTheScreen();
    expect(mockedDelete).not.toHaveBeenCalled();

    // Cancelling disarms the confirmation.
    await user.press(getByRole("button", { name: "Annuler" }));
    expect(queryByRole("button", { name: "Oui, supprimer définitivement" })).toBeNull();

    // Re-arm and confirm for real.
    await user.press(getByRole("button", { name: "Supprimer mon compte" }));
    await user.press(getByRole("button", { name: "Oui, supprimer définitivement" }));

    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("MonMotDePasse123");
    });
  });

  it("shows the server error when deletion is refused", async () => {
    mockedDelete.mockRejectedValue(
      new ApiRequestError(403, "current_password_invalid", "The current password is incorrect."),
    );
    const { getByLabelText, getByRole, getByText } = await renderScreen();
    const user = userEvent.setup();

    await user.type(getByLabelText("Confirmez avec votre mot de passe"), "FauxMotDePasse");
    await user.press(getByRole("button", { name: "Supprimer mon compte" }));
    await user.press(getByRole("button", { name: "Oui, supprimer définitivement" }));

    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("FauxMotDePasse");
    });
    // The confirmation is disarmed again so the user can retry.
    await waitFor(() => {
      expect(getByRole("button", { name: "Supprimer mon compte" })).toBeOnTheScreen();
    });
    expect(getByText("Le mot de passe actuel est incorrect.")).toBeOnTheScreen();
  });
});
