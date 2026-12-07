/** Auth store tests: token persistence (secure store) and session flows. */
import * as SecureStore from "expo-secure-store";
import { useAuthStore } from "../stores/authStore";
import { readThrough } from "../offline/readCache";
import type { AuthResult } from "../api/auth";
import type { AuthUser } from "../api/types";

jest.mock("../api/auth", () => ({
  login: jest.fn(),
  register: jest.fn(),
  fetchMe: jest.fn(),
  logout: jest.fn(),
  logoutAll: jest.fn(),
}));

// eslint-disable-next-line @typescript-eslint/no-require-imports
const authApi = jest.mocked(require("../api/auth")) as {
  login: jest.Mock;
  register: jest.Mock;
  fetchMe: jest.Mock;
  logout: jest.Mock;
  logoutAll: jest.Mock;
};

const user: AuthUser = {
  id: "507f1f77bcf86cd799439011",
  email: "claire@example.tn",
  fullName: "Claire Dupont",
  role: "user",
  isActive: true,
  createdAt: "2026-12-01T10:00:00Z",
  version: 1,
};

const authResult: AuthResult = {
  user,
  tokens: { accessToken: "access-1", refreshToken: "refresh-1", expiresInSeconds: 900 },
};

const storage = new Map<string, string>();

beforeEach(() => {
  storage.clear();
  authApi.login.mockReset();
  authApi.register.mockReset();
  authApi.fetchMe.mockReset();
  authApi.logout.mockReset();
  authApi.logoutAll.mockReset();
  jest
    .mocked(SecureStore.getItemAsync)
    .mockImplementation(async (key: string) => storage.get(key) ?? null);
  jest.mocked(SecureStore.setItemAsync).mockImplementation(async (key: string, value: string) => {
    storage.set(key, value);
  });
  jest.mocked(SecureStore.deleteItemAsync).mockImplementation(async (key: string) => {
    storage.delete(key);
  });
  useAuthStore.setState({ status: "loading", user: null });
});

describe("authStore", () => {
  it("persists tokens in the secure store on login", async () => {
    authApi.login.mockResolvedValueOnce(authResult);

    await useAuthStore.getState().login("claire@example.tn", "MonMotDePasse123");

    const state = useAuthStore.getState();
    expect(state.status).toBe("authenticated");
    expect(state.user?.email).toBe("claire@example.tn");
    expect(storage.get("finsight.access")).toBe("access-1");
    expect(storage.get("finsight.refresh")).toBe("refresh-1");
  });

  it("registers and stores the session", async () => {
    authApi.register.mockResolvedValueOnce(authResult);

    await useAuthStore
      .getState()
      .register("Claire Dupont", "claire@example.tn", "MonMotDePasse123");

    expect(useAuthStore.getState().status).toBe("authenticated");
    expect(storage.get("finsight.user")).toContain("Claire Dupont");
  });

  it("bootstraps an authenticated session from stored tokens", async () => {
    storage.set("finsight.access", "access-1");
    storage.set("finsight.refresh", "refresh-1");
    authApi.fetchMe.mockResolvedValueOnce(user);

    await useAuthStore.getState().bootstrap();

    const state = useAuthStore.getState();
    expect(state.status).toBe("authenticated");
    expect(state.user?.id).toBe(user.id);
  });

  it("falls back to unauthenticated when no tokens exist", async () => {
    await useAuthStore.getState().bootstrap();
    expect(useAuthStore.getState().status).toBe("unauthenticated");
  });

  it("clears the session when bootstrap fails", async () => {
    storage.set("finsight.access", "access-1");
    storage.set("finsight.refresh", "refresh-1");
    authApi.fetchMe.mockRejectedValueOnce(new Error("expired"));

    await useAuthStore.getState().bootstrap();

    const state = useAuthStore.getState();
    expect(state.status).toBe("unauthenticated");
    expect(storage.get("finsight.access")).toBeUndefined();
  });

  it("logs out: revokes the refresh token server-side and clears storage", async () => {
    storage.set("finsight.access", "access-1");
    storage.set("finsight.refresh", "refresh-1");
    useAuthStore.setState({ status: "authenticated", user });
    authApi.logout.mockResolvedValueOnce(undefined);

    await useAuthStore.getState().logout();

    expect(authApi.logout).toHaveBeenCalledWith("refresh-1");
    const state = useAuthStore.getState();
    expect(state.status).toBe("unauthenticated");
    expect(storage.get("finsight.refresh")).toBeUndefined();
  });

  it("clears the session locally even when the server is unreachable", async () => {
    storage.set("finsight.access", "access-1");
    storage.set("finsight.refresh", "refresh-1");
    useAuthStore.setState({ status: "authenticated", user });
    authApi.logout.mockRejectedValueOnce(new Error("offline"));

    await useAuthStore.getState().logout();

    expect(useAuthStore.getState().status).toBe("unauthenticated");
  });

  it("wipes the offline read cache on logout (shared-device privacy, Phase 5)", async () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const sqlite = require("expo-sqlite") as {
      __resetReadCache: () => void;
      __readCacheSize: () => number;
    };
    sqlite.__resetReadCache();
    storage.set("finsight.access", "access-1");
    storage.set("finsight.refresh", "refresh-1");
    useAuthStore.setState({ status: "authenticated", user });
    authApi.logout.mockResolvedValueOnce(undefined);

    // Prime the cache with data the next device user must never see.
    await readThrough("leak-check", async () => ({ balance: "1234.567" }));
    expect(sqlite.__readCacheSize()).toBe(1);

    await useAuthStore.getState().logout();

    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(sqlite.__readCacheSize()).toBe(0);
  });
});
