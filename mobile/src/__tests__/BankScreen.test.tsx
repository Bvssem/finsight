/** BankScreen tests: provider catalog, linking, sync result, empty/error. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import {
  fetchBankLinks,
  fetchBankProviders,
  linkBankAccount,
  syncBankLink,
  unlinkBankAccount,
} from "../api/bank";
import type { BankLink } from "../api/types";
import { fetchAccounts } from "../api/accounts";
import { BankScreen } from "../screens/bank/BankScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("../api/bank", () => ({
  fetchBankProviders: jest.fn(),
  fetchBankLinks: jest.fn(),
  linkBankAccount: jest.fn(),
  unlinkBankAccount: jest.fn(),
  syncBankLink: jest.fn(),
}));

jest.mock("../api/accounts", () => ({
  fetchAccounts: jest.fn(),
}));

const mockedProviders = jest.mocked(fetchBankProviders);
const mockedLinks = jest.mocked(fetchBankLinks);
const mockedLink = jest.mocked(linkBankAccount);
const mockedSync = jest.mocked(syncBankLink);
const mockedUnlink = jest.mocked(unlinkBankAccount);
const mockedAccounts = jest.mocked(fetchAccounts);

function accountList() {
  return {
    items: [
      {
        id: "acc-1",
        name: "Compte bancaire",
        type: "bank" as const,
        currency: "TND",
        entity: null,
        openingBalance: "500.000",
        balance: "500.000",
        archived: false,
        createdAt: "2026-12-01T00:00:00Z",
        updatedAt: "2026-12-01T00:00:00Z",
        version: 1,
      },
    ],
  };
}

function link(overrides: Partial<BankLink> = {}): BankLink {
  return {
    id: "link-1",
    provider: "sandbox",
    account: { id: "acc-1", name: "Compte bancaire", type: "bank", currency: "TND" },
    lastSyncedAt: null,
    createdAt: "2026-12-02T10:00:00Z",
    updatedAt: "2026-12-02T10:00:00Z",
    version: 1,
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
        <BankScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("BankScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedProviders.mockResolvedValue([
      { id: "sandbox", name: "Banque Sandbox (démo)", sandbox: true },
    ]);
    mockedLinks.mockResolvedValue([]);
    mockedAccounts.mockResolvedValue(accountList());
  });

  it("renders the provider catalog with a link action per account", async () => {
    const { getByText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Banque Sandbox (démo)")).toBeOnTheScreen();
    });
    expect(getByRole("button", { name: "Connecter · Compte bancaire" })).toBeOnTheScreen();
    expect(getByText("Aucun compte connecté.")).toBeOnTheScreen();
  });

  it("links an account to the sandbox provider", async () => {
    mockedLink.mockResolvedValue(link());
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Connecter · Compte bancaire" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Connecter · Compte bancaire" }));

    await waitFor(() => {
      expect(mockedLink).toHaveBeenCalledWith("sandbox", "acc-1");
    });
  });

  it("renders a connected link and synchronizes it", async () => {
    mockedLinks.mockResolvedValue([link()]);
    mockedSync.mockResolvedValue({
      link: link({ lastSyncedAt: "2026-12-02T11:00:00Z" }),
      importRecord: null,
      fetched: 14,
      imported: 11,
      skipped: 3,
    });
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Compte bancaire · sandbox")).toBeOnTheScreen();
    });
    expect(getByText("Jamais synchronisé")).toBeOnTheScreen();

    await user.press(getByRole("button", { name: "Synchroniser" }));
    await waitFor(() => {
      expect(mockedSync).toHaveBeenCalledWith("link-1");
    });
    await waitFor(() => {
      expect(
        getByText("Synchronisé : 11 nouvelle(s) transaction(s), 3 déjà connue(s)."),
      ).toBeOnTheScreen();
    });
  });

  it("shows the 'no new transactions' message when a sync finds only duplicates", async () => {
    mockedLinks.mockResolvedValue([link()]);
    mockedSync.mockResolvedValue({
      link: link({ lastSyncedAt: "2026-12-02T11:00:00Z" }),
      importRecord: null,
      fetched: 14,
      imported: 0,
      skipped: 14,
    });
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Synchroniser" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Synchroniser" }));

    await waitFor(() => {
      expect(getByText("Aucune nouvelle transaction.")).toBeOnTheScreen();
    });
  });

  it("unlinks a connected account", async () => {
    mockedLinks.mockResolvedValue([link()]);
    mockedUnlink.mockResolvedValue(undefined);
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Déconnecter" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Déconnecter" }));

    await waitFor(() => {
      expect(mockedUnlink).toHaveBeenCalledWith("link-1");
    });
  });

  it("shows the last sync date when present", async () => {
    mockedLinks.mockResolvedValue([link({ lastSyncedAt: "2026-12-02T11:00:00Z" })]);
    const { getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText(/Dernière synchro : 2 déc. 2026/)).toBeOnTheScreen();
    });
  });
});
