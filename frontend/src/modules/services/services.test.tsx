import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";

const HOTEL = "00000000-0000-0000-0000-0000000000b1";
const page = (results: unknown[]) => json({ count: results.length, results });
const named = (id: string, name: string, extra = {}) => ({
  id,
  name,
  translations: {},
  is_active: true,
  is_deleted: false,
  ...extra,
});
const massage = named("s1", "Масаж", {
  category: "c1",
  unit: "hour",
  vat_category: "v1",
  description: "",
});
const offer = {
  id: "h1",
  service: "s1",
  outlet: "o1",
  outlet_name: "Спа център",
  company_name: "Бета ЕООД",
  current_price: "50.00",
  is_active: true,
  is_deleted: false,
};

function open(path: string, handlers: Parameters<typeof mockApi>[0] = {}) {
  const permissions = ["properties.view", "services.view", "services.manage"];
  const nomenclatures = ["nomenclatures.view", "nomenclatures.manage"];
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions: [...permissions, ...nomenclatures] })),
    [`GET /api/v1/properties/${HOTEL}/`]: () =>
      json({ id: HOTEL, name: "Хотел Море", property_type: "hotel", is_active: true }),
    "GET /api/v1/services/options/": () => json([massage]),
    "GET /api/v1/service-categories/options/": () => json([named("c1", "Спа")]),
    "GET /api/v1/vat-categories/options/": () => json([named("v1", "Обща ставка")]),
    "GET /api/v1/age-groups/options/": () => json([named("a1", "Дете")]),
    "GET /api/v1/outlets/": () => page([{ id: "o1", name: "Спа център", company_name: "Бета ЕООД" }]),
    "GET /api/v1/hotel-services/": () =>
      page([offer, { ...offer, id: "h2", outlet_name: "Бар", current_price: null }]),
    "GET /api/v1/hotel-services/h1/": () => json(offer),
    "GET /api/v1/service-prices/": () =>
      page([
        {
          id: "p1",
          hotel_service: "h1",
          age_group: null,
          price: "50.00",
          valid_from: "2027-01-01",
          valid_to: null,
          is_deleted: false,
        },
      ]),
    ...handlers,
  });
  renderApp(path);
  return requests;
}
const pick = async (label: RegExp, option: string) => {
  await userEvent.click(within(screen.getByRole("dialog")).getByRole("combobox", { name: label }));
  await userEvent.click(await screen.findByRole("option", { name: option }));
};
const save = () =>
  userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Запази" }));
const posted = (requests: ReturnType<typeof mockApi>) =>
  requests.find(({ method }) => method === "POST")?.body;

describe("services", () => {
  it("creates a service in the shared list", async () => {
    const requests = open("/nomenclatures/services", {
      "GET /api/v1/services/": () => page([massage]),
      "POST /api/v1/services/": () => json(massage, 201),
    });
    expect(await screen.findByRole("cell", { name: "Обща ставка" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Добави" }));
    await userEvent.type(await screen.findByLabelText(/^Име \*/), "Паркинг");
    await pick(/Категория/, "Спа");
    await pick(/Мерна единица/, "ден");
    await pick(/ДДС категория/, "Обща ставка");
    await save();
    await waitFor(() =>
      expect(posted(requests)).toMatchObject({
        name: "Паркинг",
        category: "c1",
        unit: "day",
        vat_category: "v1",
      }),
    );
  });

  it("shows price and seller in the hotel, and what has no price", async () => {
    open(`/hotels/${HOTEL}?tab=services`);
    const row = (await screen.findByRole("cell", { name: "Спа център" })).closest("tr")!;
    expect(within(row).getByText(/50,00/)).toBeInTheDocument();
    expect(within(row).getByText("Бета ЕООД")).toBeInTheDocument();
    expect(await within(row).findByRole("link", { name: "Масаж" })).toBeInTheDocument();
    expect(screen.getByText("няма цена")).toBeInTheDocument();
  });

  it("asks for an outlet first", async () => {
    open(`/hotels/${HOTEL}?tab=services`, { "GET /api/v1/outlets/": () => page([]) });
    expect(await screen.findByText(/Първо добавете обект/)).toBeInTheDocument();
  });

  it("says that the shared list is empty", async () => {
    open(`/hotels/${HOTEL}?tab=services`, { "GET /api/v1/services/options/": () => json([]) });
    await userEvent.click(await screen.findByRole("button", { name: "Добави услуга" }));
    expect(await screen.findByText(/Списъкът с услуги е празен/)).toBeInTheDocument();
  });

  it("adds a price for an age group and shows the error of the server", async () => {
    let attempts = 0;
    const requests = open(`/hotels/${HOTEL}/services/h1`, {
      "POST /api/v1/service-prices/": () =>
        attempts++ === 0
          ? apiError("validation_error", 400, { valid_from: ["Вече има цена за този период."] })
          : json({}, 201),
    });
    expect(await screen.findByRole("cell", { name: "Всички" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "до промяна" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Нова цена" }));
    await userEvent.type(await screen.findByLabelText(/^Цена/), "25,5");
    await pick(/Възрастова група/, "Дете");
    fireEvent.change(screen.getByLabelText(/^От дата/), { target: { value: "2027-01-01" } });
    await save();
    expect(await screen.findByText("Вече има цена за този период.")).toBeInTheDocument();
    expect(posted(requests)).toEqual({
      hotel_service: "h1",
      price: "25.5",
      age_group: "a1",
      valid_from: "2027-01-01",
      valid_to: null,
    });
    await save();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});
