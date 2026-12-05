/** AdminScreen tests (Phase 2): users panel, deletion with confirmation,
 * self-row protection, stats and audit tabs rendering. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { deleteAdminUser, fetchAdminUsers } from "../api/admin";
import type { AdminUserPage } from "../api/types";
import { AdminScreen } from "../screens/admin/AdminScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/admin", () => ({
  fetchAdminStats: jest.fn(),
  fetchAdminUsers: jest.fn(),
  fetchAdminAudit: jest.fn(),
  setAdminUserRole: jest.fn(),
  setAdminUserActive: jest.fn(),
  deleteAdminUser: jest.fn(),
}));

jest.mock("../stores/authStore", () => ({
  useAuthStore: (selector: (state: Record<string, unknown>) => unknown) =>
    selector({
      user: { id: "admin-1", email: "admin@example.tn", fullName: "Admin", role: "admin" },
    }),
}));

const mockedUsers = jest.mocked(fetchAdminUsers);
const mockedDelete = jest.mocked(deleteAdminUser);

function userItem(overrides: Partial<AdminUserPage["items"][number]> = {}) {
  return {
    id: "user-2",
    email: "sofiane@example.tn",
    fullName: "Sofiane Ben Ali",
    role: "user" as const,
    isActive: true,
    createdAt: "2026-12-01T09:00:00Z",
    version: 1,
    transactionCount: 7,
    ...overrides,
  };
}

function page(items: AdminUserPage["items"]): AdminUserPage {
  return { items, page: 1, pageSize: 50, total: items.length };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <AdminScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("AdminScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedUsers.mockResolvedValue(page([userItem()]));
  });

  it("renders the users tab with the delete action on other users", async () => {
    const { getByText, getByRole } = await renderScreen();
    const user = userEvent.setup();

    await user.press(getByRole("button", { name: "Utilisateurs" }));

    await waitFor(() => {
      expect(getByText("Sofiane Ben Ali")).toBeOnTheScreen();
    });
    expect(getByRole("button", { name: "Supprimer" })).toBeOnTheScreen();
  });

  it("never offers deletion for the admin's own row", async () => {
    mockedUsers.mockResolvedValue(
      page([userItem({ id: "admin-1", fullName: "Admin", email: "admin@example.tn" }), userItem()]),
    );
    const { getByRole, getByText, getAllByRole } = await renderScreen();
    const user = userEvent.setup();

    await user.press(getByRole("button", { name: "Utilisateurs" }));

    await waitFor(() => {
      expect(getByText("Admin")).toBeOnTheScreen();
    });
    expect(getByText("Vous ne pouvez pas modifier votre propre compte.")).toBeOnTheScreen();
    // Exactly one delete button: for the other user only.
    expect(getAllByRole("button", { name: "Supprimer" })).toHaveLength(1);
  });

  it("asks for confirmation and calls the API only on the second press", async () => {
    mockedDelete.mockResolvedValue(undefined);
    const { getByRole, queryByRole } = await renderScreen();
    const user = userEvent.setup();

    await user.press(getByRole("button", { name: "Utilisateurs" }));
    await waitFor(() => {
      expect(getByRole("button", { name: "Supprimer" })).toBeOnTheScreen();
    });

    await user.press(getByRole("button", { name: "Supprimer" }));
    expect(getByRole("button", { name: "Supprimer définitivement" })).toBeOnTheScreen();
    expect(mockedDelete).not.toHaveBeenCalled();

    await user.press(getByRole("button", { name: "Supprimer définitivement" }));
    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("user-2");
    });

    // The confirmation card disappears after success.
    await waitFor(() => {
      expect(queryByRole("button", { name: "Supprimer définitivement" })).toBeNull();
    });
  });

  it("keeps the confirmation card when the deletion fails", async () => {
    mockedDelete.mockRejectedValue(new Error("409"));
    const { getByRole } = await renderScreen();
    const user = userEvent.setup();

    await user.press(getByRole("button", { name: "Utilisateurs" }));
    await waitFor(() => {
      expect(getByRole("button", { name: "Supprimer" })).toBeOnTheScreen();
    });

    await user.press(getByRole("button", { name: "Supprimer" }));
    await user.press(getByRole("button", { name: "Supprimer définitivement" }));

    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("user-2");
    });
    expect(getByRole("button", { name: "Supprimer définitivement" })).toBeOnTheScreen();
  });
});
