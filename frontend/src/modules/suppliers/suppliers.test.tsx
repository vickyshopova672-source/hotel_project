import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { json, makeUser, mockApi, renderApp } from "../../test/utils";

const ID = "00000000-0000-0000-0000-0000000000d1";
const page = (results: unknown[]) => json({ count: results.length, results });
const bakery = { id: ID, name: "Пекарна", category: "c1", eik: null, is_active: true, is_deleted: false };
const account = {
  id: "a1",
  supplier: ID,
  bank_name: "БНБ",
  iban: "BG80BNBG96611020345678",
  bic: "",
  currency: "EUR",
  is_deleted: false,
};

function open(path: string, handlers: Parameters<typeof mockApi>[0] = {}) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions: ["suppliers.view", "suppliers.manage"] })),
    "GET /api/v1/countries/options/": () =>
      json([{ id: "1", code: "BG", name: "България", translations: {}, is_active: true }]),
    "GET /api/v1/supplier-categories/options/": () =>
      json([{ id: "c1", name: "Храни", translations: {}, is_active: true }]),
    "GET /api/v1/suppliers/": () => page([bakery]),
    [`GET /api/v1/suppliers/${ID}/`]: () => json(bakery),
    "GET /api/v1/supplier-contacts/": () => page([]),
    "GET /api/v1/supplier-bank-accounts/": () => page([account]),
    ...handlers,
  });
  renderApp(path);
  return requests;
}
const dialog = () => within(screen.getByRole("dialog"));
const save = () => userEvent.click(dialog().getByRole("button", { name: "Запази" }));
const posted = (requests: ReturnType<typeof mockApi>) =>
  requests.find(({ method }) => method === "POST")?.body;

describe("suppliers", () => {
  it("creates a supplier without a company number", async () => {
    const requests = open("/suppliers", { "POST /api/v1/suppliers/": () => json(bakery, 201) });
    expect(await screen.findByRole("cell", { name: "Храни" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Нов доставчик" }));
    await screen.findByRole("dialog");
    await userEvent.type(dialog().getByLabelText(/^Име \*/), "Майстор Иван");
    await userEvent.type(dialog().getByLabelText(/^Срок за плащане/), "14");
    await save();
    await waitFor(() =>
      expect(posted(requests)).toMatchObject({ name: "Майстор Иван", eik: "", payment_term_days: 14 }),
    );
  });

  it("shows accounts and adds a contact person", async () => {
    const requests = open(`/suppliers/${ID}`, {
      "POST /api/v1/supplier-contacts/": () => json({}, 201),
    });
    await userEvent.click(await screen.findByRole("tab", { name: "Банкови сметки" }));
    expect(await screen.findByRole("cell", { name: "BG80 BNBG 9661 1020 3456 78" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Лица за контакт" }));
    await userEvent.click(await screen.findByRole("button", { name: "Ново лице" }));
    await screen.findByRole("dialog");
    await userEvent.type(dialog().getByLabelText(/^Име \*/), "Петър");
    await save();
    await waitFor(() => expect(posted(requests)).toMatchObject({ supplier: ID, name: "Петър" }));
  });
});
