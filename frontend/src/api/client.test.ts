import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../auth/tokenStore";
import { apiRequest } from "./client";
import { ApiError } from "./errors";

function json(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

const fetchMock = vi.fn<typeof fetch>();

function authHeader(call: number): string | undefined {
  const init = fetchMock.mock.calls[call]?.[1];
  return (init?.headers as Record<string, string> | undefined)?.Authorization;
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockReset();
  tokenStore.set("old-token");
  tokenStore.onSessionExpired(null);
});

afterEach(() => vi.unstubAllGlobals());

describe("apiRequest", () => {
  it("sends the in-memory access token and JSON body", async () => {
    fetchMock.mockResolvedValueOnce(json(201, { id: "a1" }));
    const result = await apiRequest<{ id: string }>("/appointments", {
      method: "POST",
      body: { service_id: "s1" },
    });
    expect(result).toEqual({ id: "a1" });
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/appointments");
    expect(init?.body).toBe('{"service_id":"s1"}');
    expect(authHeader(0)).toBe("Bearer old-token");
  });

  it("does not send the token to public endpoints", async () => {
    fetchMock.mockResolvedValueOnce(json(200, []));
    await apiRequest("/public/businesses", { auth: false });
    expect(authHeader(0)).toBeUndefined();
  });

  it("refreshes once for concurrent 401s, then retries each request with the new token", async () => {
    let refreshes = 0;
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      const auth = (init?.headers as Record<string, string> | undefined)?.Authorization;
      if (url.endsWith("/auth/refresh")) {
        refreshes += 1;
        await new Promise((resolve) => setTimeout(resolve, 10)); // still in flight for the 2nd 401
        return json(200, { access_token: "new-token", token_type: "bearer", expires_in: 900 });
      }
      return auth === "Bearer new-token" ? json(200, { url }) : json(401, null);
    });

    const [a, b] = await Promise.all([apiRequest("/users/me"), apiRequest("/appointments/mine")]);

    expect(refreshes).toBe(1); // refresh tokens rotate: a second refresh would trip reuse detection
    expect(a).toEqual({ url: "/api/v1/users/me" });
    expect(b).toEqual({ url: "/api/v1/appointments/mine" });
    expect(tokenStore.get()).toBe("new-token");
  });

  it("ends the session when the refresh fails", async () => {
    const expired = vi.fn();
    tokenStore.onSessionExpired(expired);
    fetchMock
      .mockResolvedValueOnce(
        json(401, {
          error: { code: "TOKEN_EXPIRED", message: "Expired", details: null, request_id: "r1" },
        }),
      )
      .mockResolvedValueOnce(json(401, null)); // refresh rejected

    await expect(apiRequest("/users/me")).rejects.toMatchObject({
      status: 401,
      code: "TOKEN_EXPIRED",
    });
    expect(tokenStore.get()).toBeNull();
    expect(expired).toHaveBeenCalledOnce();
  });

  it("turns the error envelope into a typed ApiError with field details", async () => {
    fetchMock.mockResolvedValueOnce(
      json(422, {
        error: {
          code: "VALIDATION_ERROR",
          message: "The request is invalid.",
          details: [{ field: "body.email", message: "not a valid email" }],
          request_id: "req-1",
        },
      }),
    );
    const error = await apiRequest("/auth/register", { method: "POST", body: {} }).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "VALIDATION_ERROR",
      requestId: "req-1",
      details: [{ field: "body.email", message: "not a valid email" }],
      isClientError: true,
    });
  });

  it("handles non-JSON errors, network failures and 204", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("<html>Bad gateway</html>", { status: 502, headers: { "X-Request-ID": "gw" } }),
    );
    await expect(apiRequest("/users/me")).rejects.toMatchObject({
      status: 502,
      code: "UNEXPECTED_RESPONSE",
      requestId: "gw",
    });

    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(apiRequest("/users/me")).rejects.toMatchObject({
      status: 0,
      code: "NETWORK_ERROR",
    });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(apiRequest("/auth/logout", { method: "POST" })).resolves.toBeUndefined();
  });

  it("returns the body for explicitly accepted error statuses", async () => {
    fetchMock.mockResolvedValueOnce(json(503, { status: "degraded" }));
    await expect(apiRequest("/health/ready", { acceptStatuses: [503] })).resolves.toEqual({
      status: "degraded",
    });
  });
});
