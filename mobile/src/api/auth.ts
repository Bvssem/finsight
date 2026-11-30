/** Auth API calls (thin wrappers over the centralized client). */

import { apiGet, apiPost } from "./client";
import type { ApiUserDto, AuthTokensDto, AuthUser } from "./types";
import { toAuthUser, toAuthTokens } from "./types";

export interface AuthResult {
  user: AuthUser;
  tokens: import("./types").AuthTokens;
}

export function login(email: string, password: string): Promise<AuthResult> {
  return apiPost<AuthTokensDto>("/api/v1/auth/login", { email, password }, { auth: false }).then(
    mapResult,
  );
}

export function register(fullName: string, email: string, password: string): Promise<AuthResult> {
  return apiPost<AuthTokensDto>(
    "/api/v1/auth/register",
    { full_name: fullName, email, password },
    { auth: false },
  ).then(mapResult);
}

export function fetchMe(): Promise<AuthUser> {
  return apiGet<ApiUserDto>("/api/v1/auth/me").then(toAuthUser);
}

export function logout(refreshToken: string): Promise<void> {
  return apiPost<void>("/api/v1/auth/logout", undefined, {
    auth: false,
    bearerToken: refreshToken,
  });
}

export function logoutAll(): Promise<void> {
  return apiPost<void>("/api/v1/auth/logout-all");
}

function mapResult(dto: AuthTokensDto): AuthResult {
  return { user: toAuthUser(dto.user), tokens: toAuthTokens(dto) };
}
