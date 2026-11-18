/**
 * Thin fetch wrapper used by every API module. Components never call fetch directly.
 * Authentication (bearer token + refresh on 401) is added here in Phase 2.
 */
import { ApiError, isErrorEnvelope } from "./errors";

const API_BASE = "/api/v1";

export interface RequestOptions extends Omit<RequestInit, "body" | "headers"> {
  body?: unknown;
  headers?: Record<string, string>;
  /** Non-2xx statuses whose JSON body should be returned instead of thrown (e.g. 503 health). */
  acceptStatuses?: number[];
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers = {}, acceptStatuses = [], ...init } = options;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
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

  if (response.status === 204) return undefined as T;

  const payload: unknown = await response.json().catch(() => null);

  if (response.ok || acceptStatuses.includes(response.status)) return payload as T;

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
