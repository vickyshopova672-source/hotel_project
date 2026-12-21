import { render } from "@testing-library/react";
import { QueryClient } from "@tanstack/react-query";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";

import type { CurrentUser } from "../api/client";
import { Providers } from "../app/Providers";
import { routes } from "../app/routes";

export interface RecordedRequest {
  method: string;
  path: string;
  query: Record<string, string>;
  headers: Headers;
  body: unknown;
}

type Handler = (request: RecordedRequest) => Response | Promise<Response>;

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function apiError(code: string, status = 400, details: unknown = null): Response {
  return json({ error: { code, message: `backend message for ${code}`, details } }, status);
}

export const noContent = () => new Response(null, { status: 204 });

/** Replace fetch with handlers keyed by "METHOD /path/". Returns the recorded requests. */
export function mockApi(handlers: Record<string, Handler>): RecordedRequest[] {
  const requests: RecordedRequest[] = [];
  const allHandlers: Record<string, Handler> = {
    "GET /api/v1/auth/csrf/": () => {
      document.cookie = "csrftoken=test-csrf-token; path=/";
      return noContent();
    },
    ...handlers,
  };

  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const request = input instanceof Request ? input : new Request(input, init);
      const text = await request.clone().text();
      const recorded: RecordedRequest = {
        method: request.method,
        path: new URL(request.url).pathname,
        query: Object.fromEntries(new URL(request.url).searchParams),
        headers: request.headers,
        body: text ? JSON.parse(text) : undefined,
      };
      requests.push(recorded);
      const handler = allHandlers[`${recorded.method} ${recorded.path}`];
      if (!handler) throw new Error(`Unexpected request: ${recorded.method} ${recorded.path}`);
      return handler(recorded);
    }),
  );
  return requests;
}

export function makeUser(overrides: Partial<CurrentUser> = {}): CurrentUser {
  return {
    id: "6f1c8a52-1111-4a1b-9c3e-000000000001",
    email: "ivan@example.com",
    first_name: "Иван",
    last_name: "Петров",
    full_name: "Иван Петров",
    language: "bg",
    is_superadmin: false,
    must_change_password: false,
    has_two_factor: false,
    must_set_up_two_factor: false,
    permissions: [],
    ...overrides,
  };
}

export function renderApp(path = "/") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const utils = render(
    <Providers queryClient={queryClient} env="test">
      <RouterProvider router={router} />
    </Providers>,
  );
  return { ...utils, router, queryClient };
}
