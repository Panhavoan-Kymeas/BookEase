import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError } from "../api/errors";

/**
 * Maps server-side validation details onto form fields. Returns a message for errors that
 * do not belong to a specific field (shown above the form).
 */
export function applyApiErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly string[],
): string {
  if (!(error instanceof ApiError)) return "Something went wrong. Please try again.";
  let unmatched = false;
  for (const detail of error.details ?? []) {
    if (detail.field && fields.includes(detail.field)) {
      setError(detail.field as Path<T>, { type: "server", message: detail.message });
    } else {
      unmatched = true;
    }
  }
  return error.details?.length && !unmatched ? "" : error.message;
}

/** Converts empty strings to null so optional text fields can be cleared via PATCH. */
export function emptyToNull<T extends Record<string, unknown>>(values: T): T {
  return Object.fromEntries(
    Object.entries(values).map(([key, value]) => [key, value === "" ? null : value]),
  ) as T;
}

export function browserTimezones(): string[] {
  const zones = Intl.supportedValuesOf("timeZone");
  return zones.includes("UTC") ? zones : ["UTC", ...zones];
}

export function browserTimezone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone;
}
