import { describe, expect, it } from "vitest";

import { apiError, mockApi, noContent } from "../test/utils";
import { api, unwrap } from "./client";
import { ApiError } from "./errors";

describe("api client", () => {
  it("fetches the CSRF cookie once and sends the token with unsafe requests", async () => {
    const requests = mockApi({ "POST /api/v1/auth/logout/": noContent });

    await unwrap(api.POST("/api/v1/auth/logout/"));
    await unwrap(api.POST("/api/v1/auth/logout/"));

    expect(requests.map((r) => `${r.method} ${r.path}`)).toEqual([
      "GET /api/v1/auth/csrf/",
      "POST /api/v1/auth/logout/",
      "POST /api/v1/auth/logout/",
    ]);
    expect(requests[1]?.headers.get("X-CSRFToken")).toBe("test-csrf-token");
    expect(requests[1]?.headers.get("Accept-Language")).toBe("bg");
  });

  it("does not fetch CSRF for safe requests", async () => {
    const requests = mockApi({ "GET /api/v1/auth/me/": () => apiError("not_authenticated", 403) });

    await expect(unwrap(api.GET("/api/v1/auth/me/"))).rejects.toBeInstanceOf(ApiError);
    expect(requests).toHaveLength(1);
  });

  it("turns the backend error format into ApiError", async () => {
    mockApi({
      "POST /api/v1/auth/change-password/": () =>
        apiError("validation_error", 400, { non_field_errors: ["Паролата е твърде кратка."] }),
    });

    const error = await unwrap(
      api.POST("/api/v1/auth/change-password/", { body: { current_password: "a", new_password: "b" } }),
    ).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("validation_error");
    expect((error as ApiError).allMessages).toEqual(["Паролата е твърде кратка."]);
  });

  it("reports network failures with their own code", async () => {
    mockApi({ "GET /api/v1/auth/me/": () => Promise.reject(new TypeError("Failed to fetch")) });

    const error = await unwrap(api.GET("/api/v1/auth/me/")).catch((e: unknown) => e);

    expect((error as ApiError).code).toBe("network_error");
  });
});
