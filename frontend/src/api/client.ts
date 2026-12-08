/**
 * Typed API client. Types come from the backend OpenAPI schema
 * (src/api/schema.d.ts, regenerate with `npm run api:generate`).
 *
 * Authentication is the Django session cookie (HttpOnly, same origin).
 * Unsafe requests carry the CSRF token read from the `csrftoken` cookie.
 */
import createClient, { type Middleware } from "openapi-fetch";

import { ApiError, toApiError } from "./errors";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type CurrentUser = Schemas["CurrentUser"];

const CSRF_COOKIE = "csrftoken";
const CSRF_URL = "/api/v1/auth/csrf/";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function readCookie(name: string): string | undefined {
  const prefix = `${name}=`;
  const entry = document.cookie.split("; ").find((part) => part.startsWith(prefix));
  return entry ? decodeURIComponent(entry.slice(prefix.length)) : undefined;
}

let pendingCsrf: Promise<void> | null = null;

async function ensureCsrfCookie(): Promise<void> {
  if (readCookie(CSRF_COOKIE)) return;
  pendingCsrf ??= globalThis
    .fetch(new URL(CSRF_URL, origin()), { credentials: "same-origin" })
    .then(() => undefined)
    .finally(() => {
      pendingCsrf = null;
    });
  await pendingCsrf;
}

/** Language for backend messages (validation texts etc.); set by the i18n module. */
let currentLanguage = "bg";
export function setApiLanguage(language: string): void {
  currentLanguage = language;
}

const requestMiddleware: Middleware = {
  async onRequest({ request }) {
    request.headers.set("Accept-Language", currentLanguage);
    if (UNSAFE_METHODS.has(request.method)) {
      await ensureCsrfCookie();
      const token = readCookie(CSRF_COOKIE);
      if (token) request.headers.set("X-CSRFToken", token);
    }
    return request;
  },
};

function origin(): string {
  return globalThis.location?.origin ?? "http://localhost";
}

export const api = createClient<paths>({
  baseUrl: origin(),
  credentials: "same-origin",
  // Resolve fetch on every call (lets tests replace it).
  fetch: (request) => globalThis.fetch(request),
});
api.use(requestMiddleware);

interface ClientResult<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Return the data of a successful call or throw an ApiError. */
export async function unwrap<T>(call: Promise<ClientResult<T>>): Promise<T> {
  let result: ClientResult<T>;
  try {
    result = await call;
  } catch {
    throw new ApiError(0, "network_error", "");
  }
  if (!result.response.ok) throw toApiError(result.response.status, result.error);
  return result.data as T;
}
