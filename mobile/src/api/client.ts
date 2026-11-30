/**
 * Centralized API client.
 *
 * - attaches the access token to every request,
 * - performs a single-flight refresh when the access token expires (401),
 * - retries the original request once after a successful refresh,
 * - notifies the auth store when the session cannot be recovered,
 * - throws `ApiRequestError` carrying the backend error code so screens can
 *   display localized (French) messages.
 */

import { getApiBaseUrl } from "./config";
import type { AuthTokens, AuthTokensDto } from "./types";
import { toAuthTokens } from "./types";

export interface ApiErrorEnvelope {
  error: { code: string; message: string; details?: unknown };
}

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export interface AuthHandlers {
  getAccessToken: () => Promise<string | null>;
  getRefreshToken: () => Promise<string | null>;
  onTokensRefreshed: (tokens: AuthTokens) => Promise<void> | void;
  onSessionExpired: () => Promise<void> | void;
}

let authHandlers: AuthHandlers | null = null;

/** Wire the auth store to the client (called once at store creation). */
export function configureAuthHandlers(handlers: AuthHandlers): void {
  authHandlers = handlers;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Attach the stored access token (default true). */
  auth?: boolean;
  /** Use this token as the Bearer credential (for /auth/refresh, /auth/logout). */
  bearerToken?: string;
  /** Do not attempt a refresh-retry (prevents loops). */
  skipRefreshRetry?: boolean;
  headers?: Record<string, string>;
}

let refreshInFlight: Promise<boolean> | null = null;

async function executeRefresh(): Promise<boolean> {
  if (!authHandlers) return false;
  const refreshToken = await authHandlers.getRefreshToken();
  if (!refreshToken) return false;
  try {
    const data = await request<AuthTokensDto>("/api/v1/auth/refresh", {
      method: "POST",
      bearerToken: refreshToken,
      auth: false,
      skipRefreshRetry: true,
    });
    await authHandlers.onTokensRefreshed(toAuthTokens(data));
    return true;
  } catch {
    return false;
  }
}

/** Single-flight refresh: concurrent 401s share one refresh call. */
function tryRefresh(): Promise<boolean> {
  if (refreshInFlight === null) {
    refreshInFlight = executeRefresh().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = "GET",
    body,
    auth = true,
    bearerToken,
    skipRefreshRetry = false,
    headers = {},
  } = options;

  const finalHeaders: Record<string, string> = { Accept: "application/json", ...headers };
  if (body !== undefined) {
    finalHeaders["Content-Type"] = "application/json";
  }
  if (bearerToken !== undefined) {
    finalHeaders.Authorization = `Bearer ${bearerToken}`;
  } else if (auth && authHandlers) {
    const accessToken = await authHandlers.getAccessToken();
    if (accessToken !== null) {
      finalHeaders.Authorization = `Bearer ${accessToken}`;
    }
  }

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      method,
      headers: finalHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiRequestError(0, "network_error", "Cannot reach the server.");
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let payload: unknown = null;
  const text = await response.text();
  if (text.length > 0) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }

  if (response.ok) {
    return payload as T;
  }

  const envelope = payload as ApiErrorEnvelope | null;
  const code = envelope?.error?.code ?? "invalid_response";
  const message = envelope?.error?.message ?? "Unexpected server response.";

  if (
    response.status === 401 &&
    auth &&
    bearerToken === undefined &&
    !skipRefreshRetry &&
    authHandlers
  ) {
    const refreshed = await tryRefresh();
    if (refreshed) {
      return request<T>(path, { ...options, skipRefreshRetry: true });
    }
    await authHandlers.onSessionExpired();
  }

  throw new ApiRequestError(response.status, code, message, envelope?.error?.details);
}

export function apiGet<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return request<T>(path, options);
}

export function apiPost<T>(path: string, body?: unknown, options: RequestOptions = {}): Promise<T> {
  return request<T>(path, { method: "POST", body, ...options });
}

export function apiPut<T>(path: string, body?: unknown, options: RequestOptions = {}): Promise<T> {
  return request<T>(path, { method: "PUT", body, ...options });
}

export function apiPatch<T>(
  path: string,
  body?: unknown,
  options: RequestOptions = {},
): Promise<T> {
  return request<T>(path, { method: "PATCH", body, ...options });
}

export function apiDelete<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return request<T>(path, { method: "DELETE", ...options });
}
