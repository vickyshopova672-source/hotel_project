import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";

const ME = "GET /api/v1/auth/me/";
const CODES = ["companies.manage", "companies.view", "nomenclatures.manage", "nomenclatures.view"];
const manager = () => json(makeUser({ permissions: CODES }));
const page = (results: unknown[]) => json({ count: results.length, results });
const record = (id: string, name: string, en: string, extra: object = {}) => ({
  id: `00000000-0000-0000-0000-0000000000${id}`,
  name,
  translations: { en },
  is_active: true,
  is_deleted: false,
  ...extra,
});

const bathroom = record("a1", "Баня", "Bathroom");
const shower = record("a2", "Душ", "Shower", { category: bathroom.id });

describe("nomenclatures", () => {
  it("opens the first list and shows names in the language of the interface", async () => {
    mockApi({
      [ME]: manager,
      "GET /api/v1/amenities/": () => page([shower]),
      "GET /api/v1/amenity-categories/options/": () => json([bathroom]),
    });
    renderApp("/nomenclatures");
    expect(await screen.findByRole("cell", { name: "Душ" })).toBeInTheDocument();
    expect(await screen.findByRole("cell", { name: "Баня" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "EN" }));
    expect(await screen.findByRole("cell", { name: "Shower" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Bathroom" })).toBeInTheDocument();
  });

  it("creates an age group without an upper limit and shows the overlap error", async () => {
    const requests = mockApi({
      [ME]: manager,
      "GET /api/v1/age-groups/": () => page([]),
      "POST /api/v1/age-groups/": () =>
        apiError("validation_error", 400, { from_age: ["Възрастите се застъпват."] }),
    });
    renderApp("/nomenclatures/age-groups");
    await userEvent.click(await screen.findByRole("button", { name: "Добави" }));
    const dialog = within(await screen.findByRole("dialog"));

    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    expect(dialog.getAllByText("Полето е задължително.")).toHaveLength(2);

    await userEvent.type(dialog.getByRole("textbox", { name: "Име" }), "Възрастен");
    await userEvent.type(dialog.getByRole("textbox", { name: "Име на английски" }), "Adult");
    await userEvent.type(dialog.getByRole("textbox", { name: "От години" }), "0");
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));

    expect(await dialog.findByText("Възрастите се застъпват.")).toBeInTheDocument();
    expect(requests.find((r) => r.method === "POST")?.body).toEqual({
      name: "Възрастен",
      translations: { en: "Adult" },
      is_active: true,
      from_age: 0,
      to_age: null,
    });
  });

  it("does not offer deleting standard codes or changing them", async () => {
    mockApi({
      [ME]: manager,
      "GET /api/v1/countries/": () =>
        page([record("c1", "България", "Bulgaria", { code: "BG", alpha3: "BGR" })]),
    });
    renderApp("/nomenclatures/countries");
    await userEvent.click(await screen.findByRole("button", { name: "Още действия за България" }));
    expect(await screen.findByRole("menuitem", { name: "История" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Изтрий" })).not.toBeInTheDocument();
    await userEvent.keyboard("{Escape}");

    await userEvent.click(screen.getByRole("button", { name: "Редактирай България" }));
    const dialog = within(await screen.findByRole("dialog"));
    expect(dialog.getByRole("textbox", { name: "Код" })).toBeDisabled();
  });

  it("adds a VAT rate from a date", async () => {
    const category = record("d1", "Нощувки", "Accommodation", { legal_ground: "", current_rate: "9.00" });
    const requests = mockApi({
      [ME]: manager,
      [`GET /api/v1/vat-categories/${category.id}/`]: () => json(category),
      "GET /api/v1/vat-rates/": () => page([]),
      "POST /api/v1/vat-rates/": () => json({}, 201),
    });
    renderApp(`/nomenclatures/vat/${category.id}`);
    expect(await screen.findByText("9%")).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Нова ставка" }));
    const dialog = within(await screen.findByRole("dialog"));
    await userEvent.type(dialog.getByRole("textbox", { name: "Ставка, %" }), "20");
    await userEvent.type(dialog.getByLabelText(/^От дата/), "2027-01-01");
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    await waitFor(() =>
      expect(requests.find((r) => r.method === "POST")?.body).toEqual({
        category: category.id,
        rate: "20",
        valid_from: "2027-01-01",
      }),
    );
  });
});

it("offers countries from the nomenclature in the company form", async () => {
  const requests = mockApi({
    [ME]: manager,
    "GET /api/v1/companies/": () => page([]),
    "GET /api/v1/countries/options/": () =>
      json([
        record("c1", "България", "Bulgaria", { code: "BG" }),
        record("c2", "Гърция", "Greece", { code: "GR" }),
      ]),
    "POST /api/v1/companies/": () => json({}, 201),
  });
  renderApp("/companies");
  await userEvent.click(await screen.findByRole("button", { name: "Нова фирма" }));
  const dialog = within(await screen.findByRole("dialog"));
  const country = dialog.getByRole("combobox", { name: "Държава" });
  await waitFor(() => expect(country).toHaveValue("България"));

  await userEvent.type(dialog.getByRole("textbox", { name: "Име" }), "Омега");
  await userEvent.type(dialog.getByRole("textbox", { name: "ЕИК" }), "1");
  await userEvent.click(country);
  await userEvent.click(await screen.findByRole("option", { name: "Гърция" }));
  await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
  await waitFor(() =>
    expect(requests.find((r) => r.method === "POST")?.body).toMatchObject({ country: "GR" }),
  );
});
