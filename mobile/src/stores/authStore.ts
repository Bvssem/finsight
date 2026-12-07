/**
 * Authentication store (zustand).
 *
 * Tokens live in expo-secure-store (never AsyncStorage, never the JS bundle).
 * The store wires itself into the API client so 401s trigger a transparent
 * token refresh and unrecoverable sessions log the user out.
 */
import * as SecureStore from "expo-secure-store";
import { create } from "zustand";
import * as authApi from "../api/auth";
import { configureAuthHandlers } from "../api/client";
import { clearReadCache } from "../offline/readCache";
import type { AuthTokens, AuthUser } from "../api/types";

const ACCESS_TOKEN_KEY = "finsight.access";
const REFRESH_TOKEN_KEY = "finsight.refresh";
const USER_KEY = "finsight.user";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthState {
  status: AuthStatus;
  user: AuthUser | null;
  /** Restore the session from secure storage on app start. */
  bootstrap: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  logoutAllDevices: () => Promise<void>;
  setSession: (user: AuthUser, tokens: AuthTokens) => Promise<void>;
  /** Replace the cached profile after a rename (tokens unchanged). */
  updateUser: (user: AuthUser) => void;
  clearSession: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  status: "loading",
  user: null,

  bootstrap: async () => {
    const accessToken = await SecureStore.getItemAsync(ACCESS_TOKEN_KEY);
    const refreshToken = await SecureStore.getItemAsync(REFRESH_TOKEN_KEY);
    if (accessToken === null || refreshToken === null) {
      set({ status: "unauthenticated", user: null });
      return;
    }
    try {
      const user = await authApi.fetchMe(); // auto-refreshes on 401 via the client
      set({ status: "authenticated", user });
    } catch {
      await get().clearSession();
    }
  },

  login: async (email, password) => {
    const result = await authApi.login(email, password);
    await get().setSession(result.user, result.tokens);
  },

  register: async (fullName, email, password) => {
    const result = await authApi.register(fullName, email, password);
    await get().setSession(result.user, result.tokens);
  },

  logout: async () => {
    const refreshToken = await SecureStore.getItemAsync(REFRESH_TOKEN_KEY);
    if (refreshToken !== null) {
      try {
        await authApi.logout(refreshToken);
      } catch {
        // Best-effort: clear locally even if the server is unreachable.
      }
    }
    await get().clearSession();
  },

  logoutAllDevices: async () => {
    try {
      await authApi.logoutAll();
    } catch {
      // Best-effort.
    }
    await get().clearSession();
  },

  setSession: async (user, tokens) => {
    await SecureStore.setItemAsync(ACCESS_TOKEN_KEY, tokens.accessToken);
    await SecureStore.setItemAsync(REFRESH_TOKEN_KEY, tokens.refreshToken);
    await SecureStore.setItemAsync(USER_KEY, JSON.stringify(user));
    set({ status: "authenticated", user });
  },

  updateUser: (user) => {
    void SecureStore.setItemAsync(USER_KEY, JSON.stringify(user));
    set({ user });
  },

  clearSession: async () => {
    await SecureStore.deleteItemAsync(ACCESS_TOKEN_KEY);
    await SecureStore.deleteItemAsync(REFRESH_TOKEN_KEY);
    await SecureStore.deleteItemAsync(USER_KEY);
    // Phase 5: the offline read cache holds financial data — wipe it on
    // every session end (logout, all-devices, expiry) so a shared device
    // never serves one user's numbers to the next.
    await clearReadCache();
    set({ status: "unauthenticated", user: null });
  },
}));

// Wire the store into the API client (module side effect, executed once).
configureAuthHandlers({
  getAccessToken: () => SecureStore.getItemAsync(ACCESS_TOKEN_KEY),
  getRefreshToken: () => SecureStore.getItemAsync(REFRESH_TOKEN_KEY),
  onTokensRefreshed: async (tokens) => {
    await SecureStore.setItemAsync(ACCESS_TOKEN_KEY, tokens.accessToken);
    await SecureStore.setItemAsync(REFRESH_TOKEN_KEY, tokens.refreshToken);
  },
  onSessionExpired: async () => {
    await useAuthStore.getState().clearSession();
  },
});
