import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";
import { addDays, toIso } from "../pricing/dates";

const id = (number: number) => `00000000-0000-0000-0000-${String(number).padStart(12, "0")}`;
const [HOTEL, TYPE, PLAN, CLIENT, RESERVATION, ROOM, NUMBER, CASH] = [1, 2, 3, 4, 5, 6, 7, 8].map(id);
const ONE = `/api/v1/reservations/${RESERVATION}/`;
const ROOM_URL = `/api/v1/reserved-rooms/${ROOM}/`;
const today = toIso(new Date());
const tomorrow = toIso(addDays(new Date(), 1));
const page = (results: unknown[]) => json({ count: results.length, results });

const offer = {
  room_type: TYPE,
  room_type_name: "Двойна",
  rate_plan: PLAN,
  rate_plan_name: "Със закуска",
  total: "100.00",
  problems: [],
  amenities: ["Климатик", "Балкон"],
  full_price_for: null,
  conditions: ["Платете 100 € при настаняването."],
  nights: [],
  guest_count: 0,
  room_stays: [],
  free: 2,
};
const room = {
  id: ROOM,
  reservation: RESERVATION,
  room_type: TYPE,
  room_type_name: "Двойна",
  rate_plan: PLAN,
  rate_plan_name: "Със закуска",
  room: null,
  room_number: null,
  arrival: today,
  departure: tomorrow,
  adults: 2,
  children_ages: [5],
  status: "confirmed",
  cancellation_reason: "",
  policy: "00000000-0000-0000-0000-0000000000a1",
  policy_name: "Стандартна",
  policy_reason: "",
  conditions: ["Безплатен отказ до 18.03.2027."],
  price: "100.00",
  calculated_price: "100.00",
  manual_price: null,
  manual_price_reason: "",
  nights: [],
  guest_count: 0,
  room_stays: [],
  is_deleted: false,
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
  arrival: today,
  departure: tomorrow,
  total: "100.00",
  paid: "30.00",
  balance: "70.00",
  is_deleted: false,
};
const inquiry = { ...reservation, status: "inquiry", hold_until: today };
const maria = { id: CLIENT, display_name: "Мария Иванова", phone: "0888", email: "", is_deleted: false };
const BASIC = ["reservations.view", "reservations.manage", "clients.view"];

function open(path: string, handlers: Parameters<typeof mockApi>[0] = {}, permissions = BASIC) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions })),
    "GET /api/v1/properties/options/": () => json([{ id: HOTEL, name: "Хотел Море", is_active: true }]),
    "GET /api/v1/payment-methods/options/": () =>
      json([{ id: CASH, name: "В брой", translations: {}, is_active: true }]),
    "GET /api/v1/clients/": () => page([maria]),
    "GET /api/v1/reservations/": () => page([reservation]),
    [`GET ${ONE}`]: () => json(reservation),
    "GET /api/v1/reserved-rooms/": () => page([room]),
    "GET /api/v1/payments/": () => page([]),
    "POST /api/v1/room-offers/": () => json([offer]),
    ...handlers,
  });
  renderApp(path);
  return requests;
}
const dialog = () => within(screen.getByRole("dialog"));
const click = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));
const save = () => userEvent.click(dialog().getByRole("button", { name: "Запази" }));
const bodies = (requests: ReturnType<typeof mockApi>, method: string, path: string) =>
  requests.filter((request) => request.method === method && request.path === path).map(({ body }) => body);
const roomMenu = async (item: string) => {
  await userEvent.click(await screen.findByRole("button", { name: /^Още действия/ }));
  await userEvent.click(await screen.findByRole("menuitem", { name: item }));
};

describe("new reservation", () => {
  const start = async (handlers = {}) => {
    const requests = open("/reservations/new", handlers);
    await waitFor(() => expect(screen.getByRole("button", { name: "Търси стаи" })).toBeEnabled());
    await click("Търси стаи");
    await screen.findByText("свободни: 2");
    return requests;
  };
  const chooseClient = async () => {
    await userEvent.click(screen.getByRole("combobox", { name: /^Клиент/ }));
    await userEvent.click(await screen.findByRole("option", { name: "Мария Иванова · 0888" }));
  };

  it("forgets the room from the chart when another hotel is chosen", async () => {
    open(`/reservations/new?hotel=${HOTEL}&arrival=${today}&room=${NUMBER}&number=403&type=${TYPE}`, {
      "GET /api/v1/properties/options/": () =>
        json([
          { id: HOTEL, name: "Хотел Море", is_active: true },
          { id: id(99), name: "Хотел Рила", is_active: true },
        ]),
    });
    expect(await screen.findByText(/стая 403/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("combobox", { name: /^Хотел/ }));
    await userEvent.click(await screen.findByRole("option", { name: "Хотел Рила" }));
    expect(screen.queryByText(/стая 403/)).not.toBeInTheDocument();
  });

  it("reserves several rooms, but not more than the free ones", async () => {
    const requests = await start({ "POST /api/v1/reservations/": () => json(reservation, 201) });
    expect(screen.getByText("Климатик · Балкон")).toBeInTheDocument();
    await click("Избери");
    expect(screen.getByText("свободни: 1")).toBeInTheDocument();
    await click("Избери");
    expect(screen.getByText("няма свободни")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Избери" })).toBeDisabled();
    expect(screen.getByText(/^Общо: 200,00/)).toBeInTheDocument();

    await click("Запиши резервацията");
    expect(await screen.findByText("Полето е задължително.")).toBeInTheDocument();
    await chooseClient();
    await click("Запиши резервацията");
    expect(await screen.findByText("Резервация № 17")).toBeInTheDocument();

    const stay = { arrival: today, departure: tomorrow, adults: 2, children_ages: [] };
    const chosen = { ...stay, room_type: TYPE, rate_plan: PLAN };
    expect(bodies(requests, "POST", "/api/v1/reservations/")).toEqual([
      expect.objectContaining({
        property: HOTEL,
        client: CLIENT,
        payer: null,
        confirmed: true,
        hold_until: null,
        deposit_manual: false,
        rooms: [chosen, chosen],
      }),
    ]);
  });

  it("takes a payer who is created meanwhile, without saving the reservation", async () => {
    const petar = { ...maria, id: id(40), display_name: "Петър Петров", phone: "" };
    const requests = open(
      "/reservations/new",
      {
        "GET /api/v1/countries/options/": () => json([]),
        "POST /api/v1/clients/": () => json(petar, 201),
      },
      [...BASIC, "clients.manage"],
    );
    await waitFor(() => expect(screen.getByRole("button", { name: "Търси стаи" })).toBeEnabled());
    await click("Търси стаи");
    await userEvent.click(await screen.findByRole("button", { name: "Избери" }));
    await chooseClient();
    await click("Платец: Нов клиент");
    await userEvent.type(await dialog().findByLabelText(/^Име \*/), "Петър");
    await userEvent.type(dialog().getByLabelText(/^Фамилия/), "Петров");
    await save();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByRole("combobox", { name: /^Платец/ })).toHaveValue("Петър Петров");
    expect(bodies(requests, "POST", "/api/v1/reservations/")).toEqual([]);
  });

  it("asks for a term of an inquiry and shows why it is refused", async () => {
    const requests = await start({
      "POST /api/v1/reservations/": () =>
        apiError("validation_error", 400, { room_type: ["Няма свободна стая."] }),
    });
    await click("Избери");
    await chooseClient();
    await userEvent.click(screen.getByText("Запитване"));
    await click("Запиши резервацията");
    expect(await screen.findByText("Полето е задължително.")).toBeInTheDocument();
    expect(bodies(requests, "POST", "/api/v1/reservations/")).toEqual([]);

    await userEvent.type(screen.getByLabelText(/^Пази се до/), tomorrow);
    await click("Запиши резервацията");
    expect(await screen.findByText("Няма свободна стая.")).toBeInTheDocument();
    expect(bodies(requests, "POST", "/api/v1/reservations/")).toEqual([
      expect.objectContaining({ confirmed: false, hold_until: tomorrow }),
    ]);
  });
});

describe("reservation", () => {
  it("is listed and filtered", async () => {
    const requests = open("/reservations");
    expect(await screen.findByRole("link", { name: "17" })).toHaveAttribute(
      "href",
      `/reservations/${RESERVATION}`,
    );
    await userEvent.click(screen.getByRole("combobox", { name: "Период" }));
    await userEvent.click(await screen.findByRole("option", { name: "Пристигат днес" }));
    await waitFor(() =>
      expect(
        requests.some(({ path, query }) => path.endsWith("reservations/") && query.period === "arriving"),
      ).toBe(true),
    );
  });

  it("is confirmed from an inquiry", async () => {
    const requests = open(`/reservations/${RESERVATION}`, {
      [`GET ${ONE}`]: () => json(inquiry),
      [`POST ${ONE}confirm/`]: () => json(reservation),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Потвърди" }));
    expect(await screen.findByText("Резервацията е потвърдена.")).toBeInTheDocument();
    expect(bodies(requests, "POST", `${ONE}confirm/`)).toHaveLength(1);
  });

  it("shows that the term of an inquiry has passed", async () => {
    open(`/reservations/${RESERVATION}`, { [`GET ${ONE}`]: () => json({ ...inquiry, is_expired: true }) });
    expect(await screen.findByText("Изтекло запитване")).toBeInTheDocument();
  });

  it("tells the conditions, and another prepayment can be agreed", async () => {
    const requests = open(`/reservations/${RESERVATION}`, {
      [`GET ${ONE}`]: () => json({ ...reservation, deposit_text: "Платете 75 € до 18.03.2027." }),
      [`PATCH ${ONE}`]: () => json(reservation),
    });
    expect(await screen.findByText("Платете 75 € до 18.03.2027.")).toBeInTheDocument();
    expect(screen.getByText("Безплатен отказ до 18.03.2027.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Промени" }));
    expect(dialog().queryByLabelText("Предплащане")).not.toBeInTheDocument();
    await userEvent.click(dialog().getByLabelText(/^Друго предплащане за този клиент/));
    await userEvent.type(dialog().getByLabelText("Предплащане"), "30");
    await userEvent.type(dialog().getByLabelText("Причина за другото предплащане"), "Редовен гост");
    await save();
    await waitFor(() =>
      expect(bodies(requests, "PATCH", ONE)).toEqual([
        expect.objectContaining({
          deposit_manual: true,
          deposit_amount: "30",
          deposit_due: null,
          deposit_reason: "Редовен гост",
        }),
      ]),
    );
  });

  it("is cancelled with a reason", async () => {
    const requests = open(`/reservations/${RESERVATION}`, {
      [`POST ${ONE}cancel/`]: () => json({ ...reservation, status: "cancelled" }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Анулирай" }));
    await userEvent.type(await screen.findByLabelText("Причина"), "Болест");
    await userEvent.click(dialog().getByRole("button", { name: "Анулирай" }));
    await waitFor(() =>
      expect(bodies(requests, "POST", `${ONE}cancel/`)).toEqual([
        { reason: "Болест", penalties: [], penalty_reason: "" },
      ]),
    );
  });

  it("cannot be changed without the right", async () => {
    open(`/reservations/${RESERVATION}`, {}, ["reservations.view"]);
    expect(await screen.findByText("Мария Иванова")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Мария Иванова" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Анулирай" })).not.toBeInTheDocument();
  });
});

describe("reserved room", () => {
  it("gets one of the free rooms", async () => {
    const requests = open(`/reservations/${RESERVATION}`, {
      [`GET ${ROOM_URL}free-rooms/`]: () =>
        json([{ id: NUMBER, number: "101", floor: 1, amenities: ["Бюро"] }]),
      [`PATCH ${ROOM_URL}`]: () => json(room),
    });
    await roomMenu("Избери номер на стая");
    await userEvent.click(await screen.findByRole("combobox", { name: "Стая" }));
    await userEvent.click(await screen.findByRole("option", { name: "101 · Бюро" }));
    await save();
    await waitFor(() => expect(bodies(requests, "PATCH", ROOM_URL)).toEqual([{ room: NUMBER }]));
  });

  const edit = async (permissions: string[]) => {
    const requests = open(
      `/reservations/${RESERVATION}`,
      { [`PATCH ${ROOM_URL}`]: () => json(room) },
      permissions,
    );
    await userEvent.click(await screen.findByRole("button", { name: /^Редактирай.*Двойна/ }));
    expect(await dialog().findByText(/По ценовата листа: 100,00.*свободни: 2/)).toBeInTheDocument();
    return requests;
  };

  it("needs a reason for an agreed price", async () => {
    const requests = await edit([...BASIC, "reservations.price"]);
    await userEvent.type(dialog().getByLabelText(/^Договорена цена/), "80");
    await save();
    expect(await dialog().findByText("Полето е задължително.")).toBeInTheDocument();
    await userEvent.type(dialog().getByLabelText(/^Причина за цената/), "Постоянен гост");
    await save();
    await waitFor(() =>
      expect(bodies(requests, "PATCH", ROOM_URL)).toEqual([
        expect.objectContaining({ manual_price: "80", manual_price_reason: "Постоянен гост" }),
      ]),
    );
  });

  const POLICY = "00000000-0000-0000-0000-0000000000a2";
  const policies = () =>
    json([
      {
        id: POLICY,
        name: "Гъвкава",
        translations: {},
        is_active: true,
        is_default: false,
        description: ["Безплатен отказ до деня на пристигането."],
      },
    ]);

  it("gets another policy only with a reason, and otherwise keeps the agreed terms", async () => {
    const requests = open(
      `/reservations/${RESERVATION}`,
      { [`PATCH ${ROOM_URL}`]: () => json(room), "GET /api/v1/payment-policies/options/": policies },
      [...BASIC, "reservations.price"],
    );
    const openForm = async () =>
      userEvent.click(await screen.findByRole("button", { name: /^Редактирай.*Двойна/ }));
    await openForm();
    await dialog().findByText(/По ценовата листа/);
    await save();
    await waitFor(() => expect(bodies(requests, "PATCH", ROOM_URL)).toHaveLength(1));
    expect(bodies(requests, "PATCH", ROOM_URL)[0]).not.toHaveProperty("policy");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    await openForm();
    await userEvent.click(await dialog().findByRole("combobox", { name: "Плащане и отказ" }));
    await userEvent.click(await screen.findByRole("option", { name: "Гъвкава" }));
    expect(dialog().getByText("Безплатен отказ до деня на пристигането.")).toBeInTheDocument();
    await save();
    expect(await dialog().findByText("Полето е задължително.")).toBeInTheDocument();
    await userEvent.type(dialog().getByLabelText(/^Причина за другата политика/), "Редовен гост");
    await save();
    await waitFor(() =>
      expect(bodies(requests, "PATCH", ROOM_URL)[1]).toMatchObject({
        policy: POLICY,
        policy_reason: "Редовен гост",
      }),
    );
  });

  it("does not offer an agreed price without the right", async () => {
    const requests = await edit(BASIC);
    expect(dialog().queryByLabelText(/^Договорена цена/)).not.toBeInTheDocument();
    await save();
    await waitFor(() => expect(bodies(requests, "PATCH", ROOM_URL)).toHaveLength(1));
    const [body] = bodies(requests, "PATCH", ROOM_URL);
    expect(body).not.toHaveProperty("manual_price");
    expect(body).toMatchObject({ children_ages: [5], room_type: TYPE });
  });
});

describe("account", () => {
  const night = (day: string, paid: string, state: string) => ({
    day,
    description: "Двойна",
    room_number: "101",
    amount: "75.00",
    paid,
    state,
  });
  const folio = {
    total: "225.00",
    paid: "30.00",
    balance: "195.00",
    nights: [
      night("2027-03-25", "30.00", "partial"),
      night("2027-03-26", "0.00", "unpaid"),
      night("2027-03-27", "0.00", "unpaid"),
    ],
    charges: [],
    deposit: "45.00",
    next_nights: [
      { nights: 1, until: "2027-03-25", amount: "45.00" },
      { nights: 2, until: "2027-03-26", amount: "120.00" },
      { nights: 3, until: "2027-03-27", amount: "195.00" },
    ],
  };
  const handlers = {
    [`GET ${ONE}folio/`]: () => json(folio),
    "POST /api/v1/payments/": () => json({}, 201),
  };
  const sent = (requests: ReturnType<typeof mockApi>) => bodies(requests, "POST", "/api/v1/payments/");
  const inCash = async () => {
    await userEvent.click(dialog().getByRole("combobox", { name: /^Начин на плащане/ }));
    await userEvent.click(await screen.findByRole("option", { name: "В брой" }));
  };
  const accept = async (extra = {}) => {
    const requests = open(`/reservations/${RESERVATION}`, { ...handlers, ...extra });
    await userEvent.click(await screen.findByRole("button", { name: "Приеми плащане" }));
    await screen.findByRole("dialog", { name: "Приеми плащане" });
    return requests;
  };
  const submit = () => userEvent.click(dialog().getByRole("button", { name: "Запиши плащането" }));

  it("shows which nights are paid", async () => {
    open(`/reservations/${RESERVATION}?tab=payments`, handlers);
    expect(await screen.findByText(/^платени 30,00.€ от 75,00.€$/)).toBeInTheDocument();
    expect(screen.getAllByText("неплатено")).toHaveLength(2);
    expect(screen.getAllByText("Нощувка · 101 · Двойна")).toHaveLength(3);
  });

  it("proposes the prepayment", async () => {
    const requests = await accept();
    expect(await dialog().findByRole("radio", { name: /^Предплащането – 45,00/ })).toBeChecked();
    await inCash();
    await submit();
    await waitFor(() =>
      expect(sent(requests)).toEqual([
        {
          reservation: RESERVATION,
          paid_on: today,
          amount: "45.00",
          is_refund: false,
          method: CASH,
          notes: "",
        },
      ]),
    );
  });

  it("fills in the amount for the next nights", async () => {
    const requests = await accept();
    await userEvent.click(await dialog().findByRole("radio", { name: "Следващите нощувки" }));
    await userEvent.click(dialog().getByRole("combobox", { name: "Колко нощувки" }));
    await userEvent.click(await screen.findByRole("option", { name: /^2 нощувки/ }));
    expect(dialog().getByRole("radio", { name: "Следващите нощувки" })).toBeChecked();
    await inCash();
    await submit();
    await waitFor(() => expect(sent(requests)).toMatchObject([{ amount: "120.00" }]));
  });

  it("takes another amount and warns when it is too much", async () => {
    const requests = await accept();
    const amount = await dialog().findByLabelText(/^Сума/);
    await userEvent.clear(amount);
    await userEvent.type(amount, "200");
    expect(dialog().getByRole("radio", { name: "Друга сума" })).toBeChecked();
    expect(dialog().getByText(/^С 5,00.€ повече от дължимото/)).toBeInTheDocument();
    await inCash();
    await submit();
    await waitFor(() => expect(sent(requests)).toMatchObject([{ amount: "200" }]));
  });

  it("proposes everything when the guests are here", async () => {
    const here = { ...reservation, status: "checked_in" };
    await accept({ [`GET ${ONE}`]: () => json(here) });
    expect(await dialog().findByRole("radio", { name: /^Всичко, което остава – 195,00/ })).toBeChecked();
  });

  it("returns money", async () => {
    const requests = open(`/reservations/${RESERVATION}?tab=payments`, handlers);
    await userEvent.click(await screen.findByRole("button", { name: "Върни пари" }));
    await userEvent.type(await dialog().findByLabelText(/^Сума/), "30");
    await inCash();
    await save();
    await waitFor(() => expect(sent(requests)).toMatchObject([{ amount: "30", is_refund: true }]));
  });

  it("does not ask for money when everything is paid", async () => {
    open(`/reservations/${RESERVATION}`, { [`GET ${ONE}`]: () => json({ ...reservation, balance: "0.00" }) });
    expect(await screen.findByRole("tab", { name: "Сметка" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Приеми плащане" })).not.toBeInTheDocument();
  });
});

describe("a reservation without the prepayment", () => {
  const released = {
    ...reservation,
    is_expired: true,
    hold_until: "2026-01-01",
    paid: "0.00",
    deposit_text: "Не са платени 75 €.",
  };

  it("is shown as given up and can be taken back", async () => {
    const requests = open(`/reservations/${RESERVATION}`, {
      [`GET ${ONE}`]: () => json(released),
      [`POST ${ONE}take-back/`]: () => json(reservation),
    });
    expect((await screen.findAllByText("Изгоряла")).length).toBeGreaterThan(0);
    expect(screen.getByText("Не са платени 75 €.")).toBeInTheDocument();
    expect(screen.queryByText("Безплатен отказ до 18.03.2027.")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Настани" })).not.toBeInTheDocument();
    await click("Върни резервацията");
    await waitFor(() => expect(bodies(requests, "POST", `${ONE}take-back/`)).toHaveLength(1));
  });

  it("can be agreed to stay for one client", async () => {
    const agreed = {
      ...reservation,
      deposit_manual: true,
      deposit_amount: "75.00",
      deposit_due: tomorrow,
      deposit_reason: "Редовен",
      release_unpaid: true,
    };
    const requests = open(`/reservations/${RESERVATION}`, {
      [`GET ${ONE}`]: () => json(agreed),
      [`PATCH ${ONE}`]: () => json(agreed),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Промени" }));
    await userEvent.click(await dialog().findByRole("switch", { name: /^Изгаря, ако не се плати навреме/ }));
    await save();
    await waitFor(() => expect(bodies(requests, "PATCH", ONE)).toMatchObject([{ release_unpaid: false }]));
  });
});

describe("dashboard", () => {
  const item = {
    reservation: RESERVATION,
    number: 17,
    client_name: "Мария Иванова",
    property_name: "Хотел Море",
    arrival: "2027-03-25",
    kind: "releases",
    due: "2027-03-18",
    amount: "75.00",
    paid: "0.00",
    is_late: false,
  };
  const AWAITED = "GET /api/v1/reservations/awaited-payments/";

  it("shows who has to pay and what was given up", async () => {
    open("/", {
      [AWAITED]: () =>
        json([
          { ...item, reservation: id(20), number: 9, kind: "released", paid: "30.00", is_late: true },
          { ...item, reservation: id(21), number: 12, kind: "deposit", is_late: true },
          item,
          { ...item, reservation: id(22), number: 5, kind: "arrival", due: today },
        ]),
    });
    expect(await screen.findByRole("link", { name: "№ 17 · Мария Иванова" })).toHaveAttribute(
      "href",
      `/reservations/${RESERVATION}?tab=payments`,
    );
    expect(screen.getByText("изгаря след този ден")).toBeInTheDocument();
    expect(screen.getByText("плаща при настаняването")).toBeInTheDocument();
    expect(screen.getByText(/^платени 30,00.€, решете какво да стане$/)).toBeInTheDocument();
    expect(screen.getAllByText("просрочено")).toHaveLength(1);
  });

  it("says when nothing is waiting", async () => {
    open("/", { [AWAITED]: () => json([]) });
    expect(await screen.findByText("Няма плащания, които чакат.")).toBeInTheDocument();
  });

  it("asks nothing without the right for reservations", async () => {
    const requests = open("/", {}, ["guests.view"]);
    expect(await screen.findByText(/^Изберете от менюто/)).toBeInTheDocument();
    expect(requests.some(({ path }) => path.includes("awaited"))).toBe(false);
  });
});
