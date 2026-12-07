/**
 * Branch map screen tests (Phase 5): locate flow, WebView html with OSM
 * tiles and pins, type filter, pin-selection detail card, and the offline
 * stale-cache path (pins still render from the cache, banner shown).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, userEvent, waitFor } from "@testing-library/react-native";
import { fetchBranches } from "../api/branches";
import { ApiRequestError } from "../api/client";
import type { BranchList } from "../api/types";
import { t } from "../i18n/fr";
import { BranchMapScreen } from "../screens/branches/BranchMapScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("expo-location", () => ({
  requestForegroundPermissionsAsync: jest.fn(async () => ({
    granted: true,
    status: "granted",
  })),
  getCurrentPositionAsync: jest.fn(async () => ({
    coords: { latitude: 36.8065, longitude: 10.1815 },
  })),
}));

jest.mock("../api/branches", () => ({
  fetchBranches: jest.fn(),
  branchMapsUrl: (branch: { lat: number; lng: number; name: string; city: string }) =>
    `geo:${branch.lat},${branch.lng}`,
}));

/** Shared state captured from the mocked WebView (mock-prefixed for jest hoisting). */
const mockWebViewState: {
  html: string;
  onMessage: ((event: { nativeEvent: { data: string } }) => void) | null;
} = { html: "", onMessage: null };

jest.mock("react-native-webview", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const React = require("react");
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { View } = require("react-native");
  return {
    WebView: (props: {
      source?: { html?: string };
      onMessage?: (event: { nativeEvent: { data: string } }) => void;
      testID?: string;
    }) => {
      mockWebViewState.html = props.source?.html ?? "";
      mockWebViewState.onMessage = props.onMessage ?? null;
      return React.createElement(View, { testID: props.testID });
    },
  };
});

const mockedFetch = jest.mocked(fetchBranches);

function branchListFixture(): BranchList {
  return {
    origin: { lat: 36.8065, lng: 10.1815, radiusKm: 100 },
    items: [
      {
        id: "br-1",
        provider: "sandbox",
        name: "Agence Centrale",
        type: "branch",
        city: "Tunis",
        address: "Avenue Habib Bourguiba",
        lat: 36.8065,
        lng: 10.1815,
        distanceKm: 0.5,
      },
      {
        id: "atm-1",
        provider: "sandbox",
        name: "Distributeur Médina",
        type: "atm",
        city: "Tunis",
        address: "Rue de la Kasbah",
        lat: 36.7996,
        lng: 10.1735,
        distanceKm: 1.2,
      },
    ],
    total: 2,
  };
}

function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <BranchMapScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

async function locate(user: ReturnType<typeof userEvent.setup>) {
  await user.press(await screen.findByLabelText(t("branches.locate")));
}

beforeEach(() => {
  mockedFetch.mockReset();
  mockedFetch.mockResolvedValue(branchListFixture());
});

describe("BranchMapScreen", () => {
  it("asks for the position before loading anything", async () => {
    await renderScreen();

    expect(await screen.findByText(t("branches.needLocation"))).toBeTruthy();
    expect(screen.queryByTestId("branch-map-webview")).toBeNull();
    expect(mockedFetch).not.toHaveBeenCalled();
  });

  it("draws OSM tiles and both pins in the WebView html after locating", async () => {
    const user = userEvent.setup();
    await renderScreen();

    await locate(user);
    await waitFor(() => {
      expect(screen.getByTestId("branch-map-webview")).toBeTruthy();
    });

    expect(mockWebViewState.html).toContain("https://tile.openstreetmap.org");
    expect(mockWebViewState.html).toContain("br-1");
    expect(mockWebViewState.html).toContain("atm-1");
    expect(mockWebViewState.html).toContain("36.7996");
    expect(mockWebViewState.html).toContain("10.1735");
    expect(mockedFetch).toHaveBeenCalledWith(
      expect.objectContaining({ lat: 36.8065, lng: 10.1815, radiusKm: 100 }),
    );
  });

  it("applies the type filter to the branches query", async () => {
    const user = userEvent.setup();
    await renderScreen();

    await locate(user);
    await waitFor(() => {
      expect(screen.getByTestId("branch-map-webview")).toBeTruthy();
    });

    await user.press(await screen.findByText(t("branches.filter.atm")));

    await waitFor(() => {
      expect(mockedFetch).toHaveBeenLastCalledWith(expect.objectContaining({ type: "atm" }));
    });
  });

  it("shows the branch detail card when a pin is tapped", async () => {
    const user = userEvent.setup();
    await renderScreen();

    await locate(user);
    await waitFor(() => {
      expect(screen.getByTestId("branch-map-webview")).toBeTruthy();
    });

    expect(screen.queryByText("Agence Centrale")).toBeNull();
    await act(async () => {
      mockWebViewState.onMessage?.({
        nativeEvent: { data: JSON.stringify({ type: "select", id: "br-1" }) },
      });
    });

    expect(await screen.findByText("Agence Centrale")).toBeTruthy();
    expect(screen.getByText(/0\.5 km/)).toBeTruthy();
    expect(screen.getByText(t("branches.openInMaps"))).toBeTruthy();
  });

  it("serves pins from the offline cache with a stale banner when unreachable", async () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const sqlite = require("expo-sqlite") as { __resetReadCache: () => void };
    sqlite.__resetReadCache();

    const user = userEvent.setup();
    // First mount: online — primes the offline cache for this query.
    const first = await renderScreen();
    await locate(user);
    await waitFor(() => {
      expect(mockWebViewState.html).toContain("br-1");
    });
    await first.unmount();

    // Second mount: the server is unreachable — pins come from the cache.
    mockedFetch.mockRejectedValueOnce(
      new ApiRequestError(0, "network_error", "Cannot reach the server."),
    );
    await renderScreen();
    await locate(user);

    expect(await screen.findByText(/Hors ligne — données locales/)).toBeTruthy();
    expect(screen.getByText(t("branches.map.offlineTiles"))).toBeTruthy();
    await waitFor(() => {
      expect(mockWebViewState.html).toContain("br-1");
      expect(mockWebViewState.html).toContain("atm-1");
    });
  });
});
