/**
 * User self-service API calls (profile + password).
 *
 * A password change revokes every session server-side and returns a fresh
 * token pair for the current session — the caller MUST persist it.
 */
import { apiPatch } from "./client";
import type { ApiUserDto, AuthTokensDto, AuthUser } from "./types";
import { toAuthUser } from "./types";

/** Updates the authenticated user's full name. */
export function updateProfile(fullName: string): Promise<AuthUser> {
  return apiPatch<ApiUserDto>("/api/v1/users/me", { full_name: fullName }).then(toAuthUser);
}

export interface PasswordChangeResult {
  user: AuthUser;
  accessToken: string;
  refreshToken: string;
}

/** Changes the password; all other sessions are revoked, fresh tokens returned. */
export function changePassword(
  currentPassword: string,
  newPassword: string,
): Promise<PasswordChangeResult> {
  return apiPatch<AuthTokensDto>("/api/v1/users/me/password", {
    current_password: currentPassword,
    new_password: newPassword,
  }).then((dto) => ({
    user: toAuthUser(dto.user),
    accessToken: dto.access_token,
    refreshToken: dto.refresh_token,
  }));
}
