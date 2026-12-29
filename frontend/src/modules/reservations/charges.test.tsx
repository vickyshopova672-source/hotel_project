import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { json, makeUser, mockApi, renderApp } from "../../test/utils";
import { addDays, toIso } from "../pricing/dates";

const id = (number: number) => `00000000-0000-0000-0000-${String(number).padStart(12, "0")}`;
const [HOTEL, CLIENT, RESERVATION, ROOM, PARKING, CHARGE, PENALTY] = [1, 2, 3, 4, 5, 6, 7].map(id);
const ONE = `/api/v1/reservations/${RESERVATION}/`;
const page = (results: unknown[]) => json({ count: results.length, results });

const room = {
  id: ROOM,
  reservation: RESERVATION,
  room_type_name: "Двойна",
  room_number: "101",
  arrival: toIso(addDays(new Date(), 10)),
  departure: toIso(addDays(new Date(), 12)),
  adults: 2,
  children_ages: [],
  status: "confirmed",
  price: "200.00",
  nights: [],
  guest_count: 0,
  room_stays: [],
  conditions: [],
  cancellation_penalty: "100.00",
  no_show_penalty: "100.00",
  is_deleted: false,
};
const reservation = {
  id: RESERVATION,
  number: 17,
  property: HOTEL,
  property_name: "Хотел Море",
  client: CLIENT,
  client_name: "Мария Иванова",
  source: "phone",
  rooms: [room],
  status: "confirmed",
  arrival: room.arrival,
  departure: room.departure,
  deposit_amount: "0.00",
  total: "210.00",
  charged: "10.00",
  paid: "250.00",
  balance: "-40.00",
  is_deleted: false,
};
const parking = {
  id: CHARGE,
  reservation: RESERVATION,
  reserved_room: null,
  kind: "service",
  hotel_service: PARKING,
  age_group: null,
  company_name: "Морски хотели",
  day: room.arrival,
  description: "Паркинг",
  translations: { en: "Parking" },
  unit: "day",
  quantity: "2.00",
  unit_price: "5.00",
  list_price: "5.00",
  price_reason: "",
  amount: "10.00",
  vat_category_name: "Стандартна ставка",
  is_cancelled: false,
  cancellation_reason: "",
  is_invoiced: false,
  is_deleted: false,
};
const penalty = {
  ...parking,
  id: PENALTY,
  kind: "penalty",
  hotel_service: null,
  description: "Неустойка за анулиране: Двойна",
  unit: "piece",
  quantity: "1.00",
  unit_price: "100.00",
  list_price: "100.00",
  amount: "100.00",
  is_invoiced: true,
};

function open(path: string, handlers: Parameters<typeof mockApi>[0] = {}, permissions: string[] = []) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () =>
      json(makeUser({ permissions: ["reservations.view", "reservations.manage", ...permissions] })),
    [`GET ${ONE}`]: () => json(reservation),
    "GET /api/v1/reserved-rooms/": () => page([room]),
    "GET /api/v1/charges/": () => page([parking, penalty]),
    "GET /api/v1/charges/services/": () =>
      json([
        {
          id: PARKING,
          name: "Паркинг",
          unit: "day",
          outlet_name: "Рецепция",
          company_name: "Морски хотели",
          current_price: "5.00",
        },
      ]),
    "GET /api/v1/age-groups/options/": () => json([]),
    "GET /api/v1/payments/": () => page([]),
    ...handlers,
  });
  return { requests, user: userEvent.setup(), ...renderApp(path) };
}
const bodies = (requests: ReturnType<typeof mockApi>, method: string, path: string) =>
  requests.filter((request) => request.method === method && request.path === path).map(({ body }) => body);

describe("services", () => {
  it("are listed with the overpaid amount, and an invoiced one cannot be changed", async () => {
    open(`/reservations/${RESERVATION}?tab=charges`);
    expect(await screen.findByText("Паркинг")).toBeVisible();
    expect(screen.getByText("Надплатено")).toBeVisible();
    expect(screen.getByText("фактурирана")).toBeVisible();
    const rows = screen.getAllByRole("row");
    const penaltyRow = rows.find((row) => within(row).queryByText(/Неустойка/)) as HTMLElement;
    await userEvent.click(within(penaltyRow).getByRole("button", { name: /^Още действия/ }));
    expect(await screen.findByRole("menuitem", { name: "История" })).toBeVisible();
    expect(screen.queryByRole("menuitem", { name: "Анулирай" })).toBeNull();
    expect(screen.queryByRole("menuitem", { name: "Промени" })).toBeNull();
  });

  it("are added by the price list, without the right to change the price", async () => {
    const { requests, user } = open(`/reservations/${RESERVATION}?tab=charges`, {
      "POST /api/v1/charges/": () => json(parking, 201),
    });
    await user.click(await screen.findByRole("button", { name: "Добави услуга" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("combobox", { name: /^Услуга/ }));
    await user.click(await screen.findByRole("option", { name: "Паркинг · Рецепция" }));
    expect(within(dialog).getByText("По ценовата листа: 5,00 €")).toBeVisible();
    expect(within(dialog).getByRole("textbox", { name: "Ед. цена с ДДС" })).toBeDisabled();
    await user.click(within(dialog).getByRole("button", { name: "Запази" }));
    await waitFor(() =>
      expect(bodies(requests, "POST", "/api/v1/charges/")).toEqual([
        {
          reservation: RESERVATION,
          hotel_service: PARKING,
          day: room.arrival,
          quantity: "1",
          age_group: null,
          reserved_room: null,
          unit_price: null,
          price_reason: "",
        },
      ]),
    );
  });

  it("says why a typed service disappears, and keeps a chosen one", async () => {
    const { user } = open(`/reservations/${RESERVATION}?tab=charges`);
    await user.click(await screen.findByRole("button", { name: "Добави услуга" }));
    const dialog = within(await screen.findByRole("dialog"));
    const service = dialog.getByRole("combobox", { name: /^Услуга/ });
    await user.type(service, "Масаж");
    await user.tab();
    expect(service).toHaveValue("");
    expect(dialog.getByText("„Масаж“ го няма в списъка. Изберете от него.")).toBeVisible();

    await user.type(service, "парк");
    await user.click(await screen.findByRole("option", { name: "Паркинг · Рецепция" }));
    await user.tab();
    await user.type(dialog.getByRole("textbox", { name: /^Количество/ }), "2");
    expect(service).toHaveValue("Паркинг · Рецепция");
    expect(dialog.queryByText(/го няма в списъка/)).toBeNull();
  });

  it("have to be entered in the hotel first", async () => {
    const { user } = open(
      `/reservations/${RESERVATION}?tab=charges`,
      { "GET /api/v1/charges/services/": () => json([]) },
      ["services.view"],
    );
    await user.click(await screen.findByRole("button", { name: "Добави услуга" }));
    expect(await screen.findByText(/Този хотел още не предлага услуги/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Към услугите на хотела" })).toHaveAttribute(
      "href",
      `/hotels/${HOTEL}?tab=services`,
    );
  });

  it("are cancelled with a reason", async () => {
    const { requests, user } = open(`/reservations/${RESERVATION}?tab=charges`, {
      [`POST /api/v1/charges/${CHARGE}/cancel/`]: () => json({ ...parking, is_cancelled: true }),
    });
    await screen.findByText("Паркинг");
    const row = screen.getAllByRole("row").find((item) => within(item).queryByText("Паркинг"));
    await user.click(within(row as HTMLElement).getByRole("button", { name: /^Още действия/ }));
    await user.click(await screen.findByRole("menuitem", { name: "Анулирай" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: /Причина/ }), "Не е ползвал");
    await user.click(within(dialog).getByRole("button", { name: "Анулирай" }));
    await waitFor(() =>
      expect(bodies(requests, "POST", `/api/v1/charges/${CHARGE}/cancel/`)).toEqual([
        { reason: "Не е ползвал" },
      ]),
    );
  });
});

describe("penalty", () => {
  it("is proposed when cancelling and cannot be changed without the right", async () => {
    const { requests, user } = open(`/reservations/${RESERVATION}`, {
      [`POST ${ONE}cancel/`]: () => json({ ...reservation, status: "cancelled" }),
    });
    await user.click(await screen.findByRole("button", { name: "Анулирай" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("textbox", { name: "Сума" })).toHaveValue("100 €");
    expect(within(dialog).getByRole("textbox", { name: "Сума" })).toBeDisabled();
    await user.click(within(dialog).getByRole("button", { name: "Анулирай" }));
    await waitFor(() =>
      expect(bodies(requests, "POST", `${ONE}cancel/`)).toEqual([
        { reason: "", penalties: [], penalty_reason: "" },
      ]),
    );
  });

  it("can be lowered with a reason", async () => {
    const { requests, user } = open(
      `/reservations/${RESERVATION}`,
      { [`POST ${ONE}cancel/`]: () => json({ ...reservation, status: "cancelled" }) },
      ["reservations.price"],
    );
    await user.click(await screen.findByRole("button", { name: "Анулирай" }));
    const dialog = await screen.findByRole("dialog");
    const amount = within(dialog).getByRole("textbox", { name: "Сума" });
    await user.clear(amount);
    await user.type(amount, "30");
    await user.click(within(dialog).getByRole("button", { name: "Анулирай" }));
    expect(await within(dialog).findByText("Полето е задължително.")).toBeVisible();
    await user.type(
      within(dialog).getByRole("textbox", { name: /Причина за друга неустойка/ }),
      "Стар клиент",
    );
    await user.click(within(dialog).getByRole("button", { name: "Анулирай" }));
    await waitFor(() =>
      expect(bodies(requests, "POST", `${ONE}cancel/`)).toEqual([
        { reason: "", penalties: [{ reserved_room: ROOM, amount: "30" }], penalty_reason: "Стар клиент" },
      ]),
    );
  });

  it("shows what is kept and returned, and everything can be waived", async () => {
    const { requests, user } = open(
      `/reservations/${RESERVATION}`,
      {
        [`POST ${ONE}cancel/`]: () => json({ ...reservation, status: "cancelled" }),
        [`POST ${ONE}settlement/`]: ({ body }) => {
          const [{ amount }] = (body as { rooms: [{ amount: string }] }).rooms;
          const waived = Number(amount) === 0;
          return json({
            paid: "250.00",
            penalty: waived ? "0.00" : "100.00",
            other: "10.00",
            kept: waived ? "10.00" : "110.00",
            to_return: waived ? "240.00" : "140.00",
            left_to_pay: "0.00",
          });
        },
      },
      ["reservations.price"],
    );
    await user.click(await screen.findByRole("button", { name: "Анулирай" }));
    const dialog = await screen.findByRole("dialog");
    const box = await within(dialog).findByRole("region", { name: "Сметка при отказ" });
    expect(within(box).getByText("За връщане на клиента")).toBeVisible();
    expect(within(box).getByText(/^140,00/)).toBeVisible();
    await user.click(within(dialog).getByRole("button", { name: "Опрости всичко" }));
    expect(await within(box).findByText(/^240,00/)).toBeVisible();
    await user.type(within(dialog).getByRole("textbox", { name: /Причина за друга неустойка/ }), "Болен");
    await user.click(within(dialog).getByRole("button", { name: "Анулирай" }));
    await waitFor(() =>
      expect(bodies(requests, "POST", `${ONE}cancel/`)).toEqual([
        { reason: "", penalties: [{ reserved_room: ROOM, amount: "0" }], penalty_reason: "Болен" },
      ]),
    );
  });

  it("asks to return the money after the cancellation", async () => {
    const { user } = open(`/reservations/${RESERVATION}`, {
      [`GET ${ONE}`]: () =>
        json({ ...reservation, status: "cancelled", rooms: [{ ...room, status: "cancelled" }] }),
    });
    expect(await screen.findByText("За връщане на клиента")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Върни пари" }));
    expect(await within(await screen.findByRole("dialog")).findByLabelText(/^Сума/)).toHaveValue("40.00 €");
  });
});
