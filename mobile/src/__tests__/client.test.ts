/** API client tests: token attachment, 401 -> refresh -> retry, error mapping. */
import { ApiRequestError, apiGet, apiPost, configureAuthHandlers } from "../api/client";

const fetchMock = jest.fn();

function jsonResponse(status: number, body: unknown): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers({ "Content-Type": "application/json" }),
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

const onTokensRefreshed = jest.fn();
const onSessionExpired = jest.fn();
let currentAccessToken = "old-access";
let currentRefreshToken = "old-refresh";

beforeEach(() => {
  fetchMock.mockReset();
  onTokensRefreshed.mockReset();
  onSessionExpired.mockReset();
  currentAccessToken = "old-access";
  currentRefreshToken = "old-refresh";
  globalThis.fetch = fetchMock as unknown as typeof fetch;
  configureAuthHandlers({
    getAccessToken: async () => currentAccessToken,
    getRefreshToken: async () => currentRefreshToken,
    onTokensRefreshed: async (tokens) => {
      currentAccessToken = tokens.accessToken;
      currentRefreshToken = tokens.refreshToken;
      onTokensRefreshed(tokens);
    },
    onSessionExpired,
  });
});

describe("api client", () => {
  it("attaches the stored access token to requests", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, { value: 42 }));

    const result = await apiGet<{ value: number }>("/api/v1/demo");

    expect(result).toEqual({ value: 42 });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/v1/demo");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer old-access");
  });

  it("refreshes once on 401 and retries the original request", async () => {
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse(401, { error: { code: "token_expired", message: "expired" } }),
      )
      .mockResolvedValueOnce(
        jsonResponse(200, {
          access_token: "new-access",
          refresh_token: "new-refresh",
          token_type: "Bearer",
          expires_in: 900,
          user: {
            id: "u1",
            email: "e@x.tn",
            full_name: "N",
            role: "user",
            is_active: true,
            created_at: "now",
            version: 1,
          },
        }),
      )
      .mockResolvedValueOnce(jsonResponse(200, { value: "ok" }));

    const result = await apiGet<{ value: string }>("/api/v1/protected");

    expect(result).toEqual({ value: "ok" });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(onTokensRefreshed).toHaveBeenCalledWith(
      expect.objectContaining({ accessToken: "new-access", refreshToken: "new-refresh" }),
    );
    // The retried request carries the new access token.
    const retryInit = fetchMock.mock.calls[2][1] as RequestInit;
    expect((retryInit.headers as Record<string, string>).Authorization).toBe("Bearer new-access");
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it("reports session expiry when the refresh also fails", async () => {
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse(401, { error: { code: "token_expired", message: "expired" } }),
      )
      .mockResolvedValueOnce(
        jsonResponse(401, { error: { code: "invalid_token", message: "revoked" } }),
      );

    await expect(apiGet("/api/v1/protected")).rejects.toThrow(ApiRequestError);

    expect(onSessionExpired).toHaveBeenCalledTimes(1);
  });

  it("wraps network failures in ApiRequestError with a stable code", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Network request failed"));

    await expect(apiGet("/api/v1/health")).rejects.toMatchObject({
      code: "network_error",
      status: 0,
    });
  });

  it("does not refresh-retry unauthenticated endpoints", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(401, { error: { code: "invalid_credentials", message: "no" } }),
    );

    await expect(
      apiPost("/api/v1/auth/login", { email: "a@b.tn", password: "x" }, { auth: false }),
    ).rejects.toMatchObject({ code: "invalid_credentials" });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });
});
