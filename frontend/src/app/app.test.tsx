import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, noContent, renderApp } from "../test/utils";

const ME = "GET /api/v1/auth/me/";
const anonymous = () => apiError("not_authenticated", 403);

describe("authentication flow", () => {
  it("sends visitors to the login page", async () => {
    mockApi({ [ME]: anonymous });

    const { router } = renderApp("/");

    expect(await screen.findByRole("heading", { name: "Вход в системата" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });

  it("logs in and shows the dashboard", async () => {
    const user = makeUser();
    const requests = mockApi({ [ME]: anonymous, "POST /api/v1/auth/login/": () => json(user) });
    renderApp("/");

    await userEvent.type(await screen.findByLabelText("Имейл"), " ivan@example.com ");
    await userEvent.type(screen.getByLabelText("Парола"), "secret-password");
    await userEvent.click(screen.getByRole("button", { name: "Вход" }));

    expect(await screen.findByRole("heading", { name: "Добре дошли, Иван" })).toBeInTheDocument();
    const loginRequest = requests.find((r) => r.path === "/api/v1/auth/login/");
    expect(loginRequest?.body).toEqual({ email: "ivan@example.com", password: "secret-password" });
  });

  it("shows a translated error for wrong credentials", async () => {
    mockApi({ [ME]: anonymous, "POST /api/v1/auth/login/": () => apiError("invalid_credentials") });
    renderApp("/login");

    await userEvent.type(await screen.findByLabelText("Имейл"), "ivan@example.com");
    await userEvent.type(screen.getByLabelText("Парола"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Вход" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Грешен имейл или парола, или акаунтът е временно заключен.",
    );
  });

  it("validates the form before calling the server", async () => {
    const requests = mockApi({ [ME]: anonymous });
    renderApp("/login");

    await userEvent.click(await screen.findByRole("button", { name: "Вход" }));

    expect(await screen.findByText("Невалиден имейл адрес.")).toBeInTheDocument();
    expect(requests.some((r) => r.path === "/api/v1/auth/login/")).toBe(false);
  });

  it("forces a password change before anything else", async () => {
    mockApi({ [ME]: () => json(makeUser({ must_change_password: true })) });

    const { router } = renderApp("/");

    expect(
      await screen.findByText("Трябва да смените паролата си, преди да продължите."),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/change-password");
  });

  it("shows password rules from the backend under the new password field", async () => {
    mockApi({
      [ME]: () => json(makeUser()),
      "POST /api/v1/auth/change-password/": () =>
        apiError("validation_error", 400, { non_field_errors: ["Тази парола е твърде често срещана."] }),
    });
    renderApp("/change-password");

    await userEvent.type(await screen.findByLabelText("Текуща парола"), "old-password");
    await userEvent.type(screen.getByLabelText(/^Нова парола/), "password123");
    await userEvent.type(screen.getByLabelText("Повторете новата парола"), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Запази" }));

    expect(await screen.findByText("Тази парола е твърде често срещана.")).toBeInTheDocument();
  });

  it("logs out", async () => {
    mockApi({ [ME]: () => json(makeUser()), "POST /api/v1/auth/logout/": noContent });
    const { router } = renderApp("/");

    await userEvent.click(await screen.findByRole("button", { name: "Потребителско меню" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Изход" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(await screen.findByRole("heading", { name: "Вход в системата" })).toBeInTheDocument();
  });

  it("switches the interface language", async () => {
    mockApi({ [ME]: anonymous });
    renderApp("/login");

    await userEvent.click(await screen.findByText("EN"));

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(localStorage.getItem("language")).toBe("en");
  });
});

describe("superadmin recovery page", () => {
  it("recovers with a code", async () => {
    const requests = mockApi({ "POST /api/v1/auth/superadmin-recovery/": noContent });
    renderApp("/recovery");

    await userEvent.type(await screen.findByLabelText("Код за възстановяване"), " abc123 ");
    await userEvent.type(screen.getByLabelText(/^Нова парола/), "Rila-Seven-Lakes-2027!");
    await userEvent.type(screen.getByLabelText("Повторете новата парола"), "Rila-Seven-Lakes-2027!");
    await userEvent.click(screen.getByRole("button", { name: "Възстанови" }));

    expect(await screen.findByText(/Паролата на суперадмина е сменена/)).toBeInTheDocument();
    expect(requests.at(-1)?.body).toEqual({ code: "abc123", new_password: "Rila-Seven-Lakes-2027!" });
  });

  it("checks that both passwords match", async () => {
    mockApi({});
    renderApp("/recovery");

    await userEvent.type(await screen.findByLabelText("Код за възстановяване"), "abc");
    await userEvent.type(screen.getByLabelText(/^Нова парола/), "one-password-123");
    await userEvent.type(screen.getByLabelText("Повторете новата парола"), "another-password");
    await userEvent.click(screen.getByRole("button", { name: "Възстанови" }));

    expect(await screen.findByText("Паролите не съвпадат.")).toBeInTheDocument();
  });
});
