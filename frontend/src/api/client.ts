/**
 * Fetch wrapper used by every API module. Components never call fetch directly.
 *
 * - Attaches the in-memory access token.
 * - On 401, refreshes the access token once (single-flight: concurrent 401s share one refresh
 *   call, which matters because refresh tokens rotate) and retries the request.
 * - Normalizes every failure into ApiError.
 */
import { tokenStore } from "../auth/tokenStore";
import { ApiError, isErrorEnvelope } from "./errors";
import type { TokenResponse } from "./types";

const API_BASE = "/api/v1";

export interface RequestOptions extends Omit<RequestInit, "body" | "headers"> {
  body?: unknown;
  headers?: Record<string, string>;
  /** Non-2xx statuses whose JSON body should be returned instead of thrown (e.g. 503 health). */
  acceptStatuses?: number[];
  /** Send the access token and refresh on 401 (default true). */
  auth?: boolean;
}

let refreshInFlight: Promise<string | null> | null = null;

/** Exchanges the refresh cookie for a new access token. Returns null if there is no session. */
export function refreshAccessToken(): Promise<string | null> {
  refreshInFlight ??= (async () => {
    try {
      const response = await fetch(`${API_BASE}/auth/refresh`, { method: "POST" });
      if (!response.ok) return null;
      const body = (await response.json()) as TokenResponse;
      tokenStore.set(body.access_token);
      return body.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

async function send(path: string, options: RequestOptions, token: string | null) {
  const { body, headers = {}, acceptStatuses: _accept, auth: _auth, ...init } = options;
  try {
    return await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError({
      status: 0,
      code: "NETWORK_ERROR",
      message: "Unable to reach the server. Check your connection and try again.",
    });
  }
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const useAuth = options.auth ?? true;
  const token = useAuth ? tokenStore.get() : null;
  let response = await send(path, options, token);

  if (response.status === 401 && useAuth && token) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      response = await send(path, options, refreshed);
    } else {
      tokenStore.set(null);
      tokenStore.notifySessionExpired();
    }
  }

  if (response.status === 204) return undefined as T;

  const payload: unknown = await response.json().catch(() => null);
  if (response.ok || options.acceptStatuses?.includes(response.status)) return payload as T;

  if (isErrorEnvelope(payload)) {
    throw new ApiError({
      status: response.status,
      code: payload.error.code,
      message: payload.error.message,
      details: payload.error.details,
      requestId: payload.error.request_id,
    });
  }
  throw new ApiError({
    status: response.status,
    code: "UNEXPECTED_RESPONSE",
    message: "The server returned an unexpected response.",
    requestId: response.headers.get("X-Request-ID"),
  });
}
