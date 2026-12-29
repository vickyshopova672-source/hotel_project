import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";
import { addDays, toIso } from "../pricing/dates";
import { partsInRoom } from "./chart";
import { readEgn } from "./personalNumber";

const id = (number: number) => `00000000-0000-0000-0000-${String(number).padStart(12, "0")}`;
const [HOTEL, TYPE, PLAN, CLIENT, RESERVATION, ROOM, R101, R201, GUEST, EARLIER] = [
  1, 2, 3, 4, 5, 6, 7, 8, 9, 10,
].map(id);
const PATH = `/reservations/${RESERVATION}`;
const ROOM_URL = `/api/v1/reserved-rooms/${ROOM}/`;
const day = (number: number) => toIso(addDays(new Date(), number));
const page = (results: unknown[]) => json({ count: results.length, results });

// Invented; only the check digit is right.
const EGN = "7501020023";

const room = {
  id: ROOM,
  reservation: RESERVATION,
  room_type: TYPE,
  room_type_name: "Двойна",
  rate_plan: PLAN,
  rate_plan_name: "Със закуска",
  room: R101,
  room_number: "101",
  arrival: day(0),
  departure: day(2),
  adults: 1,
  children_ages: [],
  status: "confirmed",
  cancellation_reason: "",
  conditions: [],
  price: "100.00",
  calculated_price: "100.00",
  manual_price: null,
  manual_price_reason: "",
  nights: [],
  guest_count: 0,
  present_count: 0,
  room_stays: [],
  checked_in_at: null,
  checked_out_at: null,
  is_deleted: false,
};
const now = new Date().toISOString();
const staying = {
  ...room,
  status: "checked_in",
  checked_in_at: now,
  guest_count: 1,
  room_stays: [{ number: "101", start: now, end: null }],
};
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
  deposit_amount: "0.00",
  deposit_due: null,
  notes: "",
  rooms: [room],
  status: "confirmed",
  arrival: day(0),
  departure: day(2),
  total: "100.00",
  paid: "30.00",
  balance: "70.00",
  is_deleted: false,
};
const guest = {
  id: GUEST,
  reserved_room: ROOM,
  reservation: RESERVATION,
  reservation_number: 17,
  room_number: "101",
  room_status: "confirmed",
  departure: day(2),
  client: null,
  full_name: "Иван Петров",
  first_name: "Иван",
  middle_name: "",
  last_name: "Петров",
  birth_date: "1975-01-02",
  sex: "M",
  citizenship: "BG",
  personal_number_masked: "••••23",
  document_type: "ICA",
  document_number_masked: "",
  document_issued_on: null,
  document_country: "BG",
  missing: ["document_number", "document_issued_on"],
  arrived_at: null,
  left_at: null,
  is_deleted: false,
};
const ALL = [
  "reservations.view",
  "reservations.manage",
  "guests.view",
  "guests.manage",
  "guests.documents",
  "clients.view",
];

function open(path: string, handlers: Parameters<typeof mockApi>[0] = {}, permissions = ALL) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions })),
    "GET /api/v1/properties/options/": () => json([{ id: HOTEL, name: "Хотел Море", is_active: true }]),
    "GET /api/v1/countries/options/": () =>
      json([
        { id: id(20), code: "BG", name: "България", translations: {}, is_active: true },
        { id: id(21), code: "DE", name: "Германия", translations: {}, is_active: true },
      ]),
    [`GET /api/v1/clients/${CLIENT}/`]: () =>
      json({
        id: CLIENT,
        kind: "person",
        first_name: "Мария",
        last_name: "Иванова",
        display_name: "Мария Иванова",
        citizenship: "",
        birth_date: null,
        is_deleted: false,
      }),
    [`GET /api/v1/reservations/${RESERVATION}/`]: () => json(reservation),
    "GET /api/v1/reserved-rooms/": () => page([room]),
    [`GET ${ROOM_URL}`]: () => json(room),
    "GET /api/v1/guests/": () => page([]),
    "GET /api/v1/payments/": () => page([]),
    ...handlers,
  });
  renderApp(path);
  return requests;
}
const bodies = (requests: ReturnType<typeof mockApi>, path: string) =>
  requests.filter((request) => request.method !== "GET" && request.path === path).map(({ body }) => body);
const dialog = (name: RegExp) => screen.findByRole("dialog", { name });
const press = async (name: RegExp | string, where = screen as Pick<typeof screen, "findByRole">) =>
  userEvent.click(await where.findByRole("button", { name }));
const roomMenu = async (item: string) => {
  await press(/^Още действия/);
  await userEvent.click(await screen.findByRole("menuitem", { name: item }));
};

describe("personal number", () => {
  it("gives the birth date and the sex", () => {
    expect(readEgn(EGN)).toEqual({ birth_date: "1975-01-02", sex: "M" });
    expect(readEgn("0542030001")).toMatchObject({ birth_date: "2005-02-03" });
  });
  it("is refused with a wrong check digit, date or length", () => {
    for (const wrong of ["7501020024", "7502310006", "750102", "", "7561020023"]) {
      expect(readEgn(wrong)).toBeNull();
    }
  });
});

describe("check-in", () => {
  it("needs all guests, then checks them in", async () => {
    let entered: unknown[] = [];
    const requests = open(PATH, {
      "GET /api/v1/guests/": () => page(entered),
      "POST /api/v1/guests/": () => {
        entered = [guest];
        return json(guest, 201);
      },
      [`POST ${ROOM_URL}check-in/`]: () => json(staying),
    });
    await press("Настани");
    const checkIn = within(await dialog(/^Настаняване/));
    await checkIn.findByText("Добавете поне един гост, който е дошъл.");
    expect(checkIn.getByRole("button", { name: "Настани" })).toBeDisabled();

    await press("Добави гост", checkIn);
    const form = within(await dialog(/^Добави гост/));
    // The one who reserved is usually the first guest.
    expect(form.getByText("Попълнено е с данните на клиента от резервацията.")).toBeInTheDocument();
    expect(form.getByLabelText(/^Име/)).toHaveValue("Мария");
    await userEvent.clear(form.getByLabelText(/^Име/));
    await userEvent.type(form.getByLabelText(/^Име/), "Иван");
    await userEvent.type(form.getByLabelText(/ЕГН/), EGN);
    expect(form.getByLabelText(/Дата на раждане/)).toHaveValue("1975-01-02");
    await press("Запази", form);

    await checkIn.findByText("Иван Петров");
    expect(bodies(requests, "/api/v1/guests/")).toMatchObject([
      { reserved_room: ROOM, client: CLIENT, first_name: "Иван", personal_number: EGN, sex: "M" },
    ]);
    expect(checkIn.getByText("Липсва: Номер на документа, Издаден на")).toBeInTheDocument();
    await press("Настани", checkIn);
    await screen.findByText("Гостите са настанени.");
    expect(bodies(requests, `${ROOM_URL}check-in/`)).toEqual([{ guests: [GUEST], from_today: false }]);
  });

  const forTwo = { ...room, adults: 2, price: "300.00" };
  const two = [guest, { ...guest, id: EARLIER, full_name: "Анна Петрова" }];

  it("is possible when only one of the guests has come", async () => {
    const requests = open(PATH, {
      [`GET ${ROOM_URL}`]: () => json(forTwo),
      "GET /api/v1/guests/": () => page(two),
      [`POST ${ROOM_URL}check-in/`]: () => json(staying),
    });
    await press("Настани");
    const checkIn = within(await dialog(/^Настаняване/));
    await userEvent.click(await checkIn.findByRole("checkbox", { name: "Анна Петрова е тук" }));
    expect(checkIn.getByText("Очакват се още: 1")).toBeInTheDocument();
    await userEvent.click(checkIn.getByRole("checkbox", { name: "Иван Петров е тук" }));
    expect(checkIn.getByRole("button", { name: "Настани" })).toBeDisabled();
    await userEvent.click(checkIn.getByRole("checkbox", { name: "Иван Петров е тук" }));
    await press("Настани", checkIn);
    await waitFor(() =>
      expect(bodies(requests, `${ROOM_URL}check-in/`)).toEqual([{ guests: [GUEST], from_today: false }]),
    );
  });

  it("shows the new price when they come earlier, and asks for another room if theirs is taken", async () => {
    const early = { ...forTwo, arrival: day(2), departure: day(5) };
    const requests = open(PATH, {
      [`GET /api/v1/reservations/${RESERVATION}/`]: () => json({ ...reservation, rooms: [early] }),
      [`GET ${ROOM_URL}`]: () => json(early),
      [`GET ${ROOM_URL}arrival-today/`]: () =>
        json({
          nights: 2,
          amount: "150.00",
          price: "450.00",
          problem: "",
          free_rooms: [{ id: R201, number: "201", floor: 2, room_type_name: "Двойна", amenities: [] }],
        }),
      "GET /api/v1/guests/": () => page(two),
      [`POST ${ROOM_URL}check-in/`]: () => json(staying),
    });
    await press("Дойдоха по-рано");
    const checkIn = within(await dialog(/^Настаняване/));
    expect(await checkIn.findByText(/Добавени нощувки: 2, за 150,00/)).toHaveTextContent("450,00");
    expect(checkIn.getByRole("button", { name: "Настани от днес" })).toBeDisabled();
    await userEvent.click(checkIn.getByRole("combobox", { name: /Стая/ }));
    await userEvent.click(await screen.findByRole("option", { name: "201" }));
    await press("Настани от днес", checkIn);
    await waitFor(() =>
      expect(bodies(requests, `${ROOM_URL}check-in/`)).toEqual([
        { guests: [GUEST, EARLIER], from_today: true, room: R201 },
      ]),
    );
  });

  it("asks whether the missed nights are paid when they come later", async () => {
    const late = { ...forTwo, arrival: day(-1) };
    const requests = open(PATH, {
      [`GET ${ROOM_URL}`]: () => json(late),
      [`GET ${ROOM_URL}arrival-today/`]: () =>
        json({ nights: -1, amount: "-100.00", price: "200.00", problem: "", free_rooms: [] }),
      "GET /api/v1/guests/": () => page(two),
      [`POST ${ROOM_URL}check-in/`]: () => json(staying),
    });
    await press("Настани");
    const checkIn = within(await dialog(/^Настаняване/));
    expect(await checkIn.findByRole("radio", { name: /^Да, престоят остава 300,00/ })).toBeChecked();
    await userEvent.click(checkIn.getByRole("radio", { name: /^Не, престоят става 200,00/ }));
    await press("Настани", checkIn);
    await waitFor(() =>
      expect(bodies(requests, `${ROOM_URL}check-in/`)).toMatchObject([{ from_today: true }]),
    );
  });

  it("fills the form from an earlier stay without showing the numbers", async () => {
    const requests = open(PATH, {
      "POST /api/v1/guests/find/": () => json([{ ...guest, id: EARLIER }]),
      "POST /api/v1/guests/": () => json(guest, 201),
    });
    await press("Настани");
    await press("Добави гост", within(await dialog(/^Настаняване/)));
    const form = within(await dialog(/^Добави гост/));
    await userEvent.type(form.getByLabelText(/Отсядал ли е преди/), `${EGN}{Enter}`);
    await press(/^Иван Петров/, form);
    expect(form.getByLabelText(/ЕГН \/ ЛНЧ/)).toHaveValue("");
    await press("Запази", form);
    await waitFor(() => expect(bodies(requests, "/api/v1/guests/")).toHaveLength(1));
    const [body] = bodies(requests, "/api/v1/guests/");
    expect(body).toMatchObject({ copy_from: EARLIER, last_name: "Петров" });
    // Otherwise the server would erase them.
    expect(body).not.toHaveProperty("personal_number");
    expect(requests.every(({ path }) => !path.includes(EGN))).toBe(true);
  });

  it("takes the document of the client from an earlier stay, unless it is another person", async () => {
    const requests = open(PATH, {
      "GET /api/v1/guests/": ({ query }) =>
        page(query.client ? [{ ...guest, id: EARLIER, client: CLIENT, reservation: id(77) }] : []),
      "POST /api/v1/guests/": () => json(guest, 201),
    });
    await press("Настани");
    const checkIn = within(await dialog(/^Настаняване/));
    await press("Добави гост", checkIn);
    let form = within(await dialog(/^Добави гост/));
    expect(form.getByLabelText(/Фамилия/)).toHaveValue("Петров");
    await press("Друг човек е", form);
    expect(form.getByLabelText(/Фамилия/)).toHaveValue("");
    await press("Отказ", form);

    await press("Добави гост", checkIn);
    form = within(await dialog(/^Добави гост/));
    await press("Запази", form);
    await waitFor(() => expect(bodies(requests, "/api/v1/guests/")).toHaveLength(1));
    const [body] = bodies(requests, "/api/v1/guests/");
    expect(body).toMatchObject({ copy_from: EARLIER, client: CLIENT, last_name: "Петров" });
    expect(body).not.toHaveProperty("personal_number");
  });

  it("does not offer the client twice", async () => {
    open(`${PATH}?tab=guests`, {
      "GET /api/v1/guests/": () => page([{ ...guest, client: CLIENT, reservation: RESERVATION }]),
    });
    await press("Добави гост");
    const form = within(await dialog(/^Добави гост/));
    expect(form.getByLabelText(/Фамилия/)).toHaveValue("");
  });

  it("is offered only to those who may enter guests", async () => {
    open(PATH, {}, ["reservations.view", "reservations.manage"]);
    await screen.findByRole("button", { name: "Промени" });
    expect(screen.queryByRole("button", { name: "Настани" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Гости" })).not.toBeInTheDocument();
  });
});

describe("during the stay", () => {
  const handlers = {
    [`GET /api/v1/reservations/${RESERVATION}/`]: () =>
      json({ ...reservation, rooms: [staying], status: "checked_in" }),
    "GET /api/v1/reserved-rooms/": () => page([staying]),
  };

  it("moves the guests to another room", async () => {
    const requests = open(PATH, {
      ...handlers,
      [`GET ${ROOM_URL}free-rooms/`]: () =>
        json([
          { id: R101, number: "101", floor: 1, room_type_name: "Двойна" },
          { id: R201, number: "201", floor: 2, room_type_name: "Апартамент" },
        ]),
      [`POST ${ROOM_URL}move/`]: () => json(staying),
    });
    await roomMenu("Премести в друга стая");
    const form = within(await dialog(/^Преместване от стая 101/));
    await userEvent.click(form.getByRole("combobox", { name: /Нова стая/ }));
    expect(screen.queryByRole("option", { name: /^101/ })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("option", { name: "201 · Апартамент" }));
    await press("Премести в друга стая", form);
    await waitFor(() => expect(bodies(requests, `${ROOM_URL}move/`)).toEqual([{ room: R201 }]));
  });

  it("warns about an unpaid amount and an earlier departure", async () => {
    const requests = open(PATH, {
      ...handlers,
      [`POST ${ROOM_URL}check-out/`]: () => json({ ...staying, status: "checked_out" }),
    });
    await roomMenu("Освободи стаята");
    const form = within(await dialog(/^Напускане на стая 101/));
    expect(form.getByRole("alert")).toHaveTextContent("70");
    await userEvent.click(form.getByRole("checkbox", { name: /плаща и останалите/ }));
    await press("Освободи стаята", form);
    await waitFor(() => expect(bodies(requests, `${ROOM_URL}check-out/`)).toEqual([{ charge_unused: true }]));
  });
});

describe("register of guests", () => {
  it("marks a guest who comes later", async () => {
    const requests = open("/guests", {
      "GET /api/v1/guests/": () => page([{ ...guest, room_status: "checked_in" }]),
      [`POST /api/v1/guests/${GUEST}/arrive/`]: () => json(guest),
    });
    await screen.findByText("очаква се");
    await press("Иван Петров пристигна");
    await screen.findByText("Гостът е отбелязан като пристигнал.");
    expect(bodies(requests, `/api/v1/guests/${GUEST}/arrive/`)).toHaveLength(1);
  });

  it("shows whole numbers only on request", async () => {
    const requests = open("/guests", {
      "GET /api/v1/guests/": () => page([guest]),
      [`POST /api/v1/guests/${GUEST}/reveal/`]: () =>
        json({ personal_number: EGN, document_number: "641234567" }),
    });
    await screen.findByText("••••23");
    expect(bodies(requests, `/api/v1/guests/${GUEST}/reveal/`)).toHaveLength(0);
    await press("Покажи номерата на Иван Петров");
    expect(await screen.findByText(`ЕГН / ЛНЧ: ${EGN}`)).toBeInTheDocument();
    await press("Затвори");
    await waitFor(() => expect(screen.queryByText(`ЕГН / ЛНЧ: ${EGN}`)).not.toBeInTheDocument());
  });

  it("hides the button without the right", async () => {
    open("/guests", { "GET /api/v1/guests/": () => page([guest]) }, ["guests.view"]);
    await screen.findByText("••••23");
    expect(screen.queryByRole("button", { name: /^Покажи номерата/ })).not.toBeInTheDocument();
  });

  it("keeps saved numbers when they are not typed again", async () => {
    const requests = open("/guests", {
      "GET /api/v1/guests/": () => page([guest]),
      [`PATCH /api/v1/guests/${GUEST}/`]: () => apiError("validation_error", 400, { sex: ["Грешен пол"] }),
    });
    await press("Редактирай Иван Петров");
    const form = within(await dialog(/^Промяна: Иван Петров/));
    await press("Запази", form);
    expect(await form.findByText("Грешен пол")).toBeInTheDocument();
    const [body] = bodies(requests, `/api/v1/guests/${GUEST}/`);
    expect(body).not.toHaveProperty("personal_number");
    // Nothing was saved for the document, so there is nothing to keep either.
    expect(body).not.toHaveProperty("document_number");
  });
});

it("splits a stay between the rooms on the chart", () => {
  const stay = {
    arrival: "2027-01-01",
    departure: "2027-01-05",
    room: "b",
    room_since: "2027-01-03",
    earlier_rooms: [{ room: "a", date_from: "2027-01-01", date_to: "2027-01-03" }],
  };
  expect(partsInRoom([stay], "a")).toEqual([
    { stay, period: { arrival: "2027-01-01", departure: "2027-01-03" } },
  ]);
  expect(partsInRoom([stay], "b")[0]?.period).toEqual({ arrival: "2027-01-03", departure: "2027-01-05" });
  expect(partsInRoom([stay], "c")).toEqual([]);
});
