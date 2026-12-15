import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";
import type { Company, Hotel, InvoiceBook } from "./api";

const ME = "GET /api/v1/auth/me/";
const CODES = [
  "companies.manage",
  "companies.view",
  "properties.manage",
  "properties.view",
  "users.manage",
  "users.view",
];
const admin = () => json(makeUser({ permissions: CODES }));
const page = (results: unknown[]) => json({ count: results.length, results });

const alpha = {
  id: "00000000-0000-0000-0000-0000000000c1",
  name: "Алфа ООД",
  eik: "123456786",
  is_active: true,
  is_deleted: false,
} as Company;
const beta = { ...alpha, id: "00000000-0000-0000-0000-0000000000c2", name: "Бета ЕООД" };
const rila = {
  id: "00000000-0000-0000-0000-0000000000f1",
  name: "Хотел Рила",
  property_type: "hotel",
  check_in_time: "14:00:00",
  check_out_time: "12:00:00",
  is_active: true,
  is_deleted: false,
} as Hotel;
const option = ({ id, name }: { id: string; name: string }, is_active = true) => ({ id, name, is_active });

describe("companies", () => {
  it("creates a company and completes the website address", async () => {
    const requests = mockApi({
      [ME]: admin,
      "GET /api/v1/companies/": () => page([]),
      "POST /api/v1/companies/": () => json(alpha, 201),
    });
    renderApp("/companies");
    await userEvent.click(await screen.findByRole("button", { name: "Нова фирма" }));
    const dialog = within(await screen.findByRole("dialog"));

    await userEvent.type(dialog.getByRole("textbox", { name: "Име" }), "Алфа ООД");
    await userEvent.type(dialog.getByRole("textbox", { name: "ЕИК" }), "123456786");
    await userEvent.type(dialog.getByRole("textbox", { name: "Уебсайт" }), "www.alfa.bg");
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));

    await waitFor(() =>
      expect(requests.find((r) => r.method === "POST")?.body).toMatchObject({
        name: "Алфа ООД",
        eik: "123456786",
        country: "BG",
        website: "https://www.alfa.bg",
      }),
    );
  });

  it("says which records prevent deletion", async () => {
    mockApi({
      [ME]: admin,
      "GET /api/v1/companies/": () => page([alpha]),
      [`DELETE /api/v1/companies/${alpha.id}/`]: () =>
        apiError("protected", 409, { dependents: [{ model: "organizations.invoicebook", count: 2 }] }),
    });
    renderApp("/companies");
    await userEvent.click(await screen.findByRole("button", { name: "Още действия за Алфа ООД" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Изтрий" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Изтрий" }));

    expect(await screen.findByText(/не може да бъде изтрит: Кочани с фактури \(2\)/)).toBeInTheDocument();
  });

  it("lists and creates invoice books of the opened company only", async () => {
    const book: InvoiceBook = {
      id: "00000000-0000-0000-0000-0000000000b1",
      company: alpha.id,
      property: null,
      property_name: null,
      name: "Рецепция",
      start_number: 1,
      end_number: 100,
      next_number: 41,
      last_issued_on: null,
      is_active: true,
      is_deleted: false,
    };
    const requests = mockApi({
      [ME]: admin,
      [`GET /api/v1/companies/${alpha.id}/`]: () => json(alpha),
      "GET /api/v1/bank-accounts/": () => page([]),
      "GET /api/v1/invoice-books/": () => page([book]),
      "GET /api/v1/properties/options/": () => json([option(rila)]),
      "POST /api/v1/invoice-books/": () =>
        apiError("validation_error", 400, { start_number: ["Номерата се застъпват."] }),
    });
    renderApp(`/companies/${alpha.id}`);
    await userEvent.click(await screen.findByRole("tab", { name: "Кочани с фактури" }));

    expect(await screen.findByText("0000000001 – 0000000100")).toBeInTheDocument();
    expect(screen.getByText("0000000041")).toBeInTheDocument();
    expect(screen.getByText("60")).toBeInTheDocument(); // remaining
    expect(requests.find((r) => r.path === "/api/v1/invoice-books/")?.query.company).toBe(alpha.id);

    await userEvent.click(screen.getByRole("button", { name: "Нов кочан" }));
    const dialog = within(await screen.findByRole("dialog"));
    await userEvent.type(dialog.getByRole("textbox", { name: "Име" }), "Спа");
    await userEvent.type(dialog.getByRole("textbox", { name: "Първи номер" }), "50");
    await userEvent.type(dialog.getByRole("textbox", { name: "Последен номер" }), "0000000150");
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));

    expect(await dialog.findByText("Номерата се застъпват.")).toBeInTheDocument();
    const body = requests.find((r) => r.method === "POST")?.body;
    expect(body).toEqual({
      company: alpha.id,
      name: "Спа",
      property: null,
      start_number: 50,
      end_number: 150,
      is_active: true,
    });
  });
});

describe("hotels", () => {
  it("adds an operating company without an end date", async () => {
    const requests = mockApi({
      [ME]: admin,
      [`GET /api/v1/properties/${rila.id}/`]: () => json(rila),
      "GET /api/v1/property-operators/": () => page([]),
      "GET /api/v1/companies/options/": () => json([option(alpha), option(beta, false)]),
      "POST /api/v1/property-operators/": () => json({}, 201),
    });
    renderApp(`/hotels/${rila.id}`);
    expect(await screen.findByRole("heading", { name: "Хотел Рила" })).toBeInTheDocument();
    expect(screen.getByText("14:00 / 12:00")).toBeInTheDocument();

    await userEvent.click(await screen.findByRole("button", { name: "Добави фирма" }));
    const dialog = within(await screen.findByRole("dialog"));
    await userEvent.click(dialog.getByRole("combobox", { name: "Фирма" }));
    expect(await screen.findByRole("option", { name: "Бета ЕООД (неактивен)" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("option", { name: "Алфа ООД" }));
    await userEvent.click(dialog.getByRole("combobox", { name: "Дейност" }));
    await userEvent.click(await screen.findByRole("option", { name: "Спа и уелнес" }));
    await userEvent.type(dialog.getByLabelText(/^От дата/), "2026-01-01");
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));

    await waitFor(() =>
      expect(requests.find((r) => r.method === "POST")?.body).toEqual({
        property: rila.id,
        company: alpha.id,
        activity: "spa",
        valid_from: "2026-01-01",
        valid_to: null,
      }),
    );
  });
});

describe("user access", () => {
  it("edits employer, other companies and hotels", async () => {
    const maria = {
      ...makeUser(),
      id: "00000000-0000-0000-0000-000000000002",
      full_name: "Мария Иванова",
      roles: [],
      is_deleted: false,
    };
    const url = `/api/v1/user-access/${maria.id}/`;
    const requests = mockApi({
      [ME]: admin,
      "GET /api/v1/users/": () => page([maria]),
      "GET /api/v1/companies/options/": () => json([option(alpha), option(beta)]),
      "GET /api/v1/properties/options/": () => json([option(rila)]),
      [`GET ${url}`]: () =>
        json({ full_access: false, employer: alpha.id, companies: [], properties: [rila.id] }),
      [`PUT ${url}`]: () => json({}),
    });
    renderApp("/users");
    await userEvent.click(await screen.findByRole("button", { name: "Още действия за Мария Иванова" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Фирми и хотели" }));
    const dialog = within(await screen.findByRole("dialog"));

    await userEvent.click(await dialog.findByRole("combobox", { name: "Издава документи и за" }));
    await userEvent.click(await screen.findByRole("option", { name: "Бета ЕООД" }));
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    await waitFor(() =>
      expect(requests.find((r) => r.method === "PUT")?.body).toEqual({
        full_access: false,
        employer: alpha.id,
        companies: [beta.id],
        properties: [rila.id],
      }),
    );
  });
});
