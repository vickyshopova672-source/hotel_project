import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, noContent, renderApp } from "../test/utils";

const ME = "GET /api/v1/auth/me/";
const LOGIN = "/api/v1/auth/login/";
const URL = "/api/v1/auth/two-factor/";

const click = async (name: string) => userEvent.click(await screen.findByRole("button", { name }));

const askForCode = (error: string) => (request: { body: unknown }) =>
  apiError((request.body as { code?: string }).code ? error : "two_factor_required");

async function enterPassword() {
  renderApp("/login");
  await userEvent.type(await screen.findByLabelText("Имейл"), "ivan@example.com");
  await userEvent.type(screen.getByLabelText("Парола"), "secret-password");
  await click("Вход");
}

describe("login with a code", () => {
  it("asks for the code after the password", async () => {
    const requests = mockApi({
      [ME]: () => apiError("not_authenticated", 403),
      [`POST ${LOGIN}`]: ({ body }) =>
        (body as { code?: string }).code ? json(makeUser()) : apiError("two_factor_required"),
    });
    await enterPassword();

    await userEvent.type(await screen.findByLabelText("Код"), "123456");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await click("Вход");

    expect(await screen.findByRole("heading", { name: "Добре дошли, Иван" })).toBeInTheDocument();
    expect(requests.filter((r) => r.path === LOGIN).at(-1)?.body).toEqual({
      email: "ivan@example.com",
      password: "secret-password",
      code: "123456",
    });
  });

  it("stays on the code after a wrong one and can start again", async () => {
    mockApi({
      [ME]: () => apiError("not_authenticated", 403),
      [`POST ${LOGIN}`]: askForCode("invalid_two_factor_code"),
    });
    await enterPassword();
    await userEvent.type(await screen.findByLabelText("Код"), "000000");
    await click("Вход");

    expect(await screen.findByRole("alert")).toHaveTextContent("Кодът е грешен");
    expect(screen.getByLabelText("Код")).toHaveValue("");
    await click("Вход с друг акаунт");
    expect(await screen.findByLabelText("Имейл")).toHaveValue("");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("explains the limit of nginx, which does not answer in our format", async () => {
    mockApi({
      [ME]: () => apiError("not_authenticated", 403),
      [`POST ${LOGIN}`]: () => new Response("<html>429 Too Many Requests</html>", { status: 429 }),
    });
    await enterPassword();
    expect(await screen.findByRole("alert")).toHaveTextContent("Твърде много опити");
  });
});

describe("two-step login page", () => {
  it("is the only page when it is required, and shows the recovery codes once", async () => {
    let enabled = false;
    const requests = mockApi({
      [ME]: () => json(makeUser({ has_two_factor: enabled, must_set_up_two_factor: !enabled })),
      [`GET ${URL}`]: () => json({ enabled, required: true, recovery_codes_left: enabled ? 2 : 0 }),
      [`POST ${URL}setup/`]: () => json({ secret: "ABCDEF", qr_code: "<svg/>" }),
      [`POST ${URL}confirm/`]: () => {
        enabled = true;
        return json({ recovery_codes: ["aaaaa-11111", "bbbbb-22222"] });
      },
    });
    const { router } = renderApp("/");

    expect(await screen.findByText(/Системата изисква вход с втори код/)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/two-step-login");
    await userEvent.type(screen.getByLabelText("Текуща парола"), "secret-password");
    await click("Включи");

    expect(await screen.findByRole("img", { name: "QR код за приложението" })).toBeInTheDocument();
    expect(screen.getByText("ABCDEF")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Код"), "123456");
    await click("Потвърди");

    expect(await screen.findByText("aaaaa-11111")).toBeInTheDocument();
    expect(requests.find((r) => r.path === `${URL}confirm/`)?.body).toEqual({ code: "123456" });
    await click("Запазих ги");
    expect(await screen.findByText("Оставащи резервни кодове: 2")).toBeInTheDocument();
    expect(screen.queryByText("aaaaa-11111")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Изключи" })).not.toBeInTheDocument();
  });

  it("shows an error for a wrong password", async () => {
    mockApi({
      [ME]: () => json(makeUser()),
      [`GET ${URL}`]: () => json({ enabled: false, required: false, recovery_codes_left: 0 }),
      [`POST ${URL}setup/`]: () => apiError("wrong_current_password"),
    });
    renderApp("/two-step-login");
    await userEvent.type(await screen.findByLabelText("Текуща парола"), "wrong");
    await click("Включи");
    expect(await screen.findByRole("alert")).toHaveTextContent("Текущата парола не е вярна.");
  });

  it("turns off with the password and a code", async () => {
    let enabled = true;
    const requests = mockApi({
      [ME]: () => json(makeUser({ has_two_factor: enabled })),
      [`GET ${URL}`]: () => json({ enabled, required: false, recovery_codes_left: 10 }),
      [`POST ${URL}turn-off/`]: () => {
        enabled = false;
        return noContent();
      },
    });
    renderApp("/two-step-login");
    await click("Изключи");
    const dialog = within(await screen.findByRole("dialog"));
    await userEvent.type(dialog.getByLabelText("Текуща парола"), "secret-password");
    await userEvent.type(dialog.getByLabelText("Код"), "123456");
    await userEvent.click(dialog.getByRole("button", { name: "Изключи" }));

    expect(await screen.findByRole("button", { name: "Включи" })).toBeInTheDocument();
    expect(requests.find((r) => r.path === `${URL}turn-off/`)?.body).toEqual({
      password: "secret-password",
      code: "123456",
    });
  });
});
