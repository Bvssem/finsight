/** TanStack Query hooks for the authenticated user's own profile. */
import { useMutation } from "@tanstack/react-query";
import { changePassword, updateProfile, type PasswordChangeResult } from "../api/users";
import { useAuthStore } from "../stores/authStore";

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
      void useAuthStore
        .getState()
        .setSession(result.user, {
          accessToken: result.accessToken,
          refreshToken: result.refreshToken,
          expiresInSeconds: 900,
        });
    },
  });
}
