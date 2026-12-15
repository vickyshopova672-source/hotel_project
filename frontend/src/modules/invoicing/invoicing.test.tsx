import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";
import { addDays, toIso } from "../pricing/dates";
import { amountOf, newLine } from "./lines";

const id = (number: number) => `00000000-0000-0000-0000-${String(number).padStart(12, "0")}`;
const [COMPANY, CLIENT, RESERVATION, INVOICE, NOTE, BOOK, VAT, ROOM, ADVANCE, SERVICE, HOTEL] = [
  1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11,
].map(id);
const URL = `/api/v1/invoices/${INVOICE}/`;
const day = (number: number) => toIso(addDays(new Date(), number));
const page = (results: unknown[]) => json({ count: results.length, results });

const line = {
  kind: "accommodation",
  description: "Нощувки: Двойна",
  translations: { en: "Accommodation: Double" },
  unit: "night",
  quantity: "2.00",
  unit_price: "100.0000",
  vat_category: VAT,
  vat_category_name: "Нощувки",
  reserved_room: ROOM,
  advance_invoice: null,
  vat_rate: "9.00",
  vat_ground: "",
  net: "183.49",
  vat: "16.51",
  gross: "200.00",
};
const advanceLine = {
  ...line,
  kind: "advance",
  description: "Приспаднат аванс",
  unit: "piece",
  quantity: "1.00",
  unit_price: "-50.0000",
  reserved_room: null,
  advance_invoice: ADVANCE,
  net: "-45.87",
  vat: "-4.13",
  gross: "-50.00",
};
const draft = {
  id: INVOICE,
  kind: "invoice",
  state: "draft",
  is_advance: false,
  full_number: "",
  issued_on: null,
  company: COMPANY,
  company_name: "Морски хотели",
  client: CLIENT,
  recipient_name: "Мария Иванова",
  reservation: RESERVATION,
  reservation_number: 17,
  corrects: null,
  correction_reason: "",
  notes: [],
  tax_event_on: day(0),
  payment_method: null,
  payment_method_name: null,
  due_on: null,
  remarks: "",
  lines: [line, advanceLine],
  net: "137.62",
  vat: "12.38",
  total: "150.00",
  signed_total: "150.00",
  vat_totals: [{ rate: "9.00", ground: "", net: "137.62", vat: "12.38" }],
  corrected_total: "150.00",
  issued_by: "",
  cancelled_at: null,
  cancellation_reason: "",
  is_deleted: false,
};
const issued = { ...draft, state: "issued", full_number: "0000000012", issued_on: day(0) };
const reservation = {
  id: RESERVATION,
  number: 17,
  property: HOTEL,
  property_name: "Хотел Море",
  client: CLIENT,
  client_name: "Мария Иванова",
  payer: null,
  payer_name: null,
  source: "phone",
  external_reference: "",
  hold_until: null,
  is_expired: false,
  deposit_amount: "50.00",
  deposit_due: null,
  notes: "",
  rooms: [],
  status: "confirmed",
  arrival: day(0),
  departure: day(2),
  total: "200.00",
  paid: "0.00",
  balance: "200.00",
  is_deleted: false,
};
const ALL = [
  "invoices.view",
  "invoices.manage",
  "invoices.issue",
  "invoices.cancel",
  "reservations.view",
  "services.view",
];

function open(path: string, handlers: Parameters<typeof mockApi>[0] = {}, permissions = ALL) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions })),
    "GET /api/v1/companies/options/": () => json([{ id: COMPANY, name: "Морски хотели", is_active: true }]),
    "GET /api/v1/payment-methods/options/": () => json([]),
    "GET /api/v1/vat-categories/options/": () =>
      json([{ id: VAT, name: "Нощувки", translations: {}, is_active: true }]),
    "GET /api/v1/services/options/": () =>
      json([
        {
          id: SERVICE,
          name: "Паркинг",
          translations: { en: "Parking" },
          unit: "day",
          vat_category: VAT,
          is_active: true,
        },
      ]),
    "GET /api/v1/hotel-services/": () =>
      page([{ id: id(30), service: SERVICE, current_price: "8.50", is_active: true }]),
    "GET /api/v1/clients/": () => page([]),
    [`GET ${URL}`]: () => json(draft),
    [`GET ${URL}books/`]: () => json([{ id: BOOK, name: "Основен", next_number: 12, last_issued_on: null }]),
    "GET /api/v1/invoices/": () => page([]),
    [`GET /api/v1/reservations/${RESERVATION}/`]: () => json(reservation),
    ...handlers,
  });
  return { requests, user: userEvent.setup(), ...renderApp(path) };
}

describe("a draft", () => {
  it("shows the lines, the VAT and what is to be paid", async () => {
    open(`/invoices/${INVOICE}`);
    expect(await screen.findByRole("heading", { name: "Фактура (чернова)" })).toBeVisible();
    expect(screen.getByText("Нощувки: Двойна")).toBeVisible();
    expect(screen.getByText("ДДС 9%")).toBeVisible();
    expect(screen.getByRole("row", { name: /Сума за плащане 150,00/ })).toBeVisible();
  });

  it("keeps the links to the stay and the advance, and takes the price of a service", async () => {
    const { requests, user } = open(`/invoices/${INVOICE}`, { [`PATCH ${URL}`]: () => json(draft) });
    await user.click(await screen.findByRole("button", { name: "Промени" }));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(requests.some(({ path }) => path.endsWith("/hotel-services/"))).toBe(true));
    await user.click(within(dialog).getByPlaceholderText("Добави услуга"));
    await user.click(await screen.findByRole("option", { name: "Паркинг", hidden: true }));
    expect(within(dialog).getByText(/Общо: 158,50/)).toBeVisible();
    await user.click(within(dialog).getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(requests.some(({ method }) => method === "PATCH")).toBe(true));
    const body = requests.find(({ method }) => method === "PATCH")?.body as { lines: unknown[] };
    expect(body.lines).toMatchObject([
      { kind: "accommodation", reserved_room: ROOM, unit_price: "100" },
      { kind: "advance", advance_invoice: ADVANCE, unit_price: "-50" },
      { kind: "other", description: "Паркинг", translations: { en: "Parking" }, unit_price: "8.5" },
    ]);
  });

  it("is issued from the suggested book", async () => {
    const { requests, user } = open(`/invoices/${INVOICE}`, { [`POST ${URL}issue/`]: () => json(issued) });
    await user.click(await screen.findByRole("button", { name: "Издай" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByDisplayValue("Основен, следващ № 0000000012")).toBeVisible();
    expect(within(dialog).queryByText(/Минали са повече от 5 дни/)).toBeNull();
    await user.click(within(dialog).getByRole("button", { name: "Издай" }));
    await waitFor(() =>
      expect(requests.find(({ path }) => path === `${URL}issue/`)?.body).toEqual({
        book: BOOK,
        issued_on: day(0),
      }),
    );
  });

  it("warns that it is late and shows why it was refused", async () => {
    const { user } = open(`/invoices/${INVOICE}`, {
      [`GET ${URL}`]: () => json({ ...draft, tax_event_on: day(-6) }),
      [`POST ${URL}issue/`]: () => apiError("client_incomplete", 409),
    });
    await user.click(await screen.findByRole("button", { name: "Издай" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Минали са повече от 5 дни/)).toBeVisible();
    await within(dialog).findByDisplayValue(/Основен/);
    await user.click(within(dialog).getByRole("button", { name: "Издай" }));
    expect(await within(dialog).findByText("backend message for client_incomplete")).toBeVisible();
  });
});

describe("an issued document", () => {
  it("cannot be changed, only corrected with a note", async () => {
    const note = { ...draft, id: NOTE, kind: "credit_note", corrects: issued, lines: [line] };
    const { requests, user } = open(`/invoices/${INVOICE}`, {
      [`GET ${URL}`]: () => json(issued),
      [`POST ${URL}note/`]: () => json(note, 201),
      [`GET /api/v1/invoices/${NOTE}/`]: () => json(note),
    });
    await user.click(await screen.findByRole("button", { name: "Кредитно известие" }));
    expect(screen.queryByRole("button", { name: "Промени", hidden: true })).toBeNull();
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: /Основание/ }), "намаление");
    await user.click(within(dialog).getByRole("button", { name: "Направи чернова" }));
    expect(await screen.findByRole("heading", { name: "Кредитно известие (чернова)" })).toBeVisible();
    expect(requests.find(({ path }) => path === `${URL}note/`)?.body).toEqual({
      kind: "credit_note",
      reason: "намаление",
    });
  });

  it("offers only printing without the other rights", async () => {
    open(`/invoices/${INVOICE}`, { [`GET ${URL}`]: () => json(issued) }, ["invoices.view"]);
    expect(await screen.findByRole("button", { name: "PDF" })).toBeVisible();
    for (const name of ["Издай", "Промени", "Анулирай", "Кредитно известие"]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
  });
});

describe("invoices of a reservation", () => {
  it("shows how much is invoiced, without the proformas, and makes an advance", async () => {
    const { requests, user } = open(`/reservations/${RESERVATION}?tab=invoices`, {
      "GET /api/v1/invoices/": () =>
        page([
          { ...issued, signed_total: "150.00" },
          { ...issued, id: id(40), kind: "proforma", signed_total: "200.00" },
          { ...issued, id: id(41), kind: "credit_note", signed_total: "-20.10" },
        ]),
      "POST /api/v1/invoices/from-reservation/": () => json(draft, 201),
    });
    expect(await screen.findByText(/Фактурирано: 129,90.* от 200,00/)).toBeVisible();
    // The right to manage invoices is enough, whatever the rights for the reservation.
    await user.click(await screen.findByRole("button", { name: "Фактура от резервацията" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("radio", { name: "Авансово плащане" }));
    await user.click(within(dialog).getByRole("button", { name: "Направи чернова" }));
    expect(await screen.findByRole("heading", { name: "Фактура (чернова)" })).toBeVisible();
    expect(requests.find(({ method }) => method === "POST")?.body).toEqual({
      reservation: RESERVATION,
      kind: "invoice",
      advance_amount: "50",
    });
  });
});

describe("the amount of a line", () => {
  it.each([
    [3, 33.3333, 100],
    [1, 1.005, 1.01],
    [1, -45.875, -45.88],
    ["", "", 0],
  ])("%s x %s = %s", (quantity, unit_price, amount) => {
    expect(amountOf(newLine({ quantity, unit_price }))).toBe(amount);
  });
});
