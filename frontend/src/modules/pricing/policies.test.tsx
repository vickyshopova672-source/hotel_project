import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";

const HOTEL = "00000000-0000-0000-0000-0000000000b1";
const POLICY = "00000000-0000-0000-0000-0000000000a1";
const policy = {
  id: POLICY,
  property: HOTEL,
  name: "Плащане на място",
  translations: {},
  is_active: true,
  is_deleted: false,
  is_default: true,
  prepay_kind: "none",
  prepay_value: 0,
  prepay_days_after: null,
  prepay_days_before: null,
  is_refundable: true,
  steps: [{ days: 2, kind: "nights", value: 1 }],
  no_show_kind: "nights",
  no_show_value: 1,
  description: ["Без предплащане: плаща се на място."],
};
const preview = {
  description: ["Предплащане: първата нощувка."],
  example: {
    arrival: "2027-03-25",
    departure: "2027-03-28",
    night_price: "75.00",
    total: "225.00",
    conditions: ["Платете 75 € до 18.03.2027."],
  },
};
const LIST = "/api/v1/payment-policies/";

function open(handlers: Parameters<typeof mockApi>[0] = {}, permissions = ["prices.view", "prices.manage"]) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions: ["properties.view", ...permissions] })),
    [`GET /api/v1/properties/${HOTEL}/`]: () =>
      json({ id: HOTEL, name: "Хотел Море", property_type: "hotel", is_active: true }),
    [`GET ${LIST}`]: () => json({ count: 1, results: [policy] }),
    [`POST ${LIST}preview/`]: () => json(preview),
    [`POST ${LIST}`]: () => json(policy, 201),
    ...handlers,
  });
  renderApp(`/hotels/${HOTEL}?tab=policies`);
  return requests;
}
const dialog = () => within(screen.getByRole("dialog"));
const click = (role: string, name: string | RegExp) => userEvent.click(dialog().getByRole(role, { name }));
const save = () => click("button", "Запази");
const saved = (requests: ReturnType<typeof mockApi>) =>
  requests.filter(({ method, path }) => method === "POST" && path === LIST).map(({ body }) => body);

describe("payment and cancellation policies", () => {
  it("are listed in words", async () => {
    open({}, ["prices.view"]);
    expect(await screen.findByText("Без предплащане: плаща се на място.")).toBeInTheDocument();
    expect(screen.getByText("По подразбиране")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Нова политика" })).not.toBeInTheDocument();
  });

  it("are created by answering questions, with an example beside them", async () => {
    const requests = open();
    await userEvent.click(await screen.findByRole("button", { name: "Нова политика" }));
    await userEvent.type(dialog().getByLabelText(/^Име \*/), "Лято");
    // Nothing about a term while it is paid at the hotel.
    expect(dialog().queryByLabelText("Най-късно преди пристигането")).not.toBeInTheDocument();
    await click("radio", "Част предварително, останалото на място");
    expect(dialog().getByLabelText("Най-късно преди пристигането")).toHaveValue("7 дни");
    expect(await dialog().findByText("Платете 75 € до 18.03.2027.")).toBeInTheDocument();
    await click("radio", /^Резервацията изгаря/);
    await userEvent.type(dialog().getByLabelText(/^Остатъкът се плаща/), "2");
    await click("button", "Още едно правило за по-късен отказ");
    await save();
    await waitFor(() =>
      expect(saved(requests)).toEqual([
        expect.objectContaining({
          property: HOTEL,
          name: "Лято",
          prepay_kind: "nights",
          prepay_value: 1,
          prepay_days_before: 7,
          prepay_days_after: null,
          release_unpaid: true,
          rest_days_before: 2,
          is_refundable: true,
          steps: [
            { days: 7, kind: "nights", value: 1 },
            { days: 1, kind: "whole", value: 1 },
          ],
        }),
      ]),
    );
  });

  it("ask nothing more when a cancellation is not possible", async () => {
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Нова политика" }));
    await click("radio", "Не, винаги се дължи целият престой");
    expect(dialog().queryByLabelText(/^Безплатно до толкова/)).not.toBeInTheDocument();
    expect(dialog().queryByRole("combobox", { name: /^Ако клиентът не дойде/ })).not.toBeInTheDocument();
  });

  it("say what is missing", async () => {
    const refuse = () =>
      apiError("validation_error", 400, { prepay_days_before: ["Въведете докога се плаща."] });
    open({ [`POST ${LIST}preview/`]: refuse });
    await userEvent.click(await screen.findByRole("button", { name: "Нова политика" }));
    expect(await dialog().findByText("Въведете докога се плаща.")).toBeInTheDocument();
  });

  it("cannot lose the default one", async () => {
    open();
    await userEvent.click(await screen.findByRole("button", { name: /^Редактирай/ }));
    expect(dialog().getByLabelText(/^Ползвай по подразбиране в хотела/)).toBeDisabled();
  });
});
