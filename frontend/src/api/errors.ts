/** Normalized representation of every failed API call (see docs/API.md, "Error envelope"). */

export interface FieldError {
  field: string | null;
  message: string;
}

interface ApiErrorInit {
  status: number;
  code: string;
  message: string;
  details?: FieldError[] | null;
  requestId?: string | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: FieldError[] | null;
  readonly requestId: string | null;

  constructor({ status, code, message, details = null, requestId = null }: ApiErrorInit) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }

  get isClientError(): boolean {
    return this.status >= 400 && this.status < 500;
  }
}

interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: FieldError[] | null;
    request_id: string | null;
  };
}

export function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return typeof error === "object" && error !== null && "code" in error && "message" in error;
}
