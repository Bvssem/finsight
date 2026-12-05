/** TanStack Query hooks for the authenticated user's own profile. */
import { useMutation } from "@tanstack/react-query";
import { useAuthStore } from "../stores/authStore";
import {
  changePassword,
  deleteMyAccount,
  exportMyData,
  updateProfile,
  type PasswordChangeResult,
} from "../api/users";

/** Updates the full name and mirrors it into the auth store. */
export function useUpdateProfile() {
  return useMutation({
    mutationFn: (fullName: string) => updateProfile(fullName),
    onSuccess: (user) => {
      useAuthStore.getState().updateUser(user);
    },
  });
}

/**
 * Changes the password. On success the server revokes every session and
 * returns a fresh token pair, which is persisted immediately (the current
 * session stays logged in; other devices are signed out).
 */
export function useChangePassword() {
  return useMutation({
    mutationFn: ({ current, next }: { current: string; next: string }) =>
      changePassword(current, next),
    onSuccess: (result: PasswordChangeResult) => {
      void useAuthStore.getState().setSession(result.user, {
        accessToken: result.accessToken,
        refreshToken: result.refreshToken,\n        expiresInSeconds: 900,
      });
    },
  });
}

/**
 * Exports the user's complete data (Phase 2). The screen renders the
 * per-section counts and offers the raw JSON through the system share
 * sheet; the server audit-logs every export.
 */
export function useExportMyData() {
  return useMutation({ mutationFn: () => exportMyData() });
}

/**
 * Permanently deletes the account (Phase 2). On success every server-side
 * session is already destroyed, so the local session is cleared WITHOUT
 * any logout call — the tokens no longer exist on the server.
 */
export function useDeleteMyAccount() {
  return useMutation({
    mutationFn: (currentPassword: string) => deleteMyAccount(currentPassword),
    onSuccess: async () => {
      await useAuthStore.getState().clearSession();
    },
  });
}
