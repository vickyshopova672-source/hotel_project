/** Error returned by the backend in its common format:
 *  { "error": { "code": "...", "message": "...", "details": ... } }  */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }

  /** Field -> messages, for `validation_error` responses. */
  get fieldErrors(): Record<string, string[]> {
    if (!this.details || typeof this.details !== "object" || Array.isArray(this.details)) return {};
    const result: Record<string, string[]> = {};
    for (const [field, value] of Object.entries(this.details as Record<string, unknown>)) {
      if (Array.isArray(value)) result[field] = value.map(String);
      else if (typeof value === "string") result[field] = [value];
    }
    return result;
  }

  /** Records that prevent deletion: backend model name and how many. */
  get dependents(): { model: string; count: number }[] {
    const details = this.details as { dependents?: { model: string; count: number }[] } | null;
    return details?.dependents ?? [];
  }

  /** All validation messages in one list (field errors and non-field errors). */
  get allMessages(): string[] {
    return Object.values(this.fieldErrors).flat();
  }
}

interface ErrorBody {
  error?: { code?: string; message?: string; details?: unknown };
}

export function toApiError(status: number, body: unknown): ApiError {
  const error = (body as ErrorBody | undefined)?.error;
  if (error?.code) {
    return new ApiError(status, error.code, error.message ?? "", error.details);
  }
  // nginx limits the attempts to log in before Django does, and answers without our format.
  if (status === 429) return new ApiError(status, "throttled", "");
  return new ApiError(status, status >= 500 ? "server_error" : "unknown_error", "");
}

export function isNotAuthenticated(error: unknown): boolean {
  return error instanceof ApiError && (error.code === "not_authenticated" || error.status === 401);
}
