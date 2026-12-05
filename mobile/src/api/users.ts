/**
 * User self-service API calls (profile, password, data export, deletion).
 *
 * A password change revokes every session server-side and returns a fresh
 * token pair for the current session — the caller MUST persist it.
 */
import { apiGet, apiPatch, apiPost } from "./client";
import type {
  AccountDeletionResult,
  ApiUserDto,
  AuthTokensDto,
  AuthUser,
  MyDataExport,
} from "./types";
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

/**
 * Exports every document owned by the authenticated user (Phase 2).
 * Amounts are 3-decimal strings; GridFS documents contribute metadata only.
 */
export function exportMyData(): Promise<MyDataExport> {
  return apiGet<{
    exported_at: string;
    counts: Record<string, number>;
    [section: string]: unknown;
  }>("/api/v1/users/me/export").then((dto) => {
    const sections: Record<string, unknown[]> = {};
    for (const [key, value] of Object.entries(dto)) {
      if (key !== "exported_at" && key !== "counts" && key !== "user" && Array.isArray(value)) {
        sections[key] = value;
      }
    }
    return {
      exportedAt: dto.exported_at,
      counts: dto.counts,
      sections,
      raw: JSON.stringify(dto),
    };
  });
}

/**
 * Permanently deletes the account and every owned document. The server
 * also destroys all sessions; the caller must clear the local session
 * afterwards (tokens are already dead server-side).
 */
export function deleteMyAccount(currentPassword: string): Promise<AccountDeletionResult> {
  return apiPost<{ deleted: boolean; user_id: string; counts: Record<string, number> }>(
    "/api/v1/users/me/delete",
    { current_password: currentPassword },
  ).then((dto) => ({ deleted: dto.deleted, userId: dto.user_id, counts: dto.counts }));
}
