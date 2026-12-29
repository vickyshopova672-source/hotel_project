import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";
import { addDays, toIso } from "../pricing/dates";

const id = (number: number) => `00000000-0000-0000-0000-${String(number).padStart(12, "0")}`;
const [HOTEL, DOUBLE, SUITE, R101, R102, R201, STAY, WAITING] = [1, 2, 3, 4, 5, 6, 7, 8].map(id);
const day = (number: number) => toIso(addDays(new Date(), number));
const URL = "/api/v1/room-chart/";

const stay = {
  id: STAY,
  reservation: id(70),
  number: 17,
  client_name: "Мария Иванова",
  room: R101,
  room_type: DOUBLE,
  arrival: day(0),
  departure: day(2),
  adults: 2,
  children_ages: [],
  status: "confirmed",
  room_since: day(0),
  earlier_rooms: [],
};
const waiting = { ...stay, id: WAITING, number: 18, client_name: "Петър Петров", room: null };
const chart = {
  types: [
    { id: DOUBLE, name: "Двойна", free: Array(14).fill(1) },
    { id: SUITE, name: "Апартамент", free: Array(14).fill(0) },
  ],
  rooms: [
    { id: R101, number: "101", floor: 1, room_type: DOUBLE },
    { id: R102, number: "102", floor: 1, room_type: DOUBLE },
    { id: R201, number: "201", floor: 2, room_type: SUITE },
  ],
  stays: [stay, waiting],
  outages: [{ id: id(80), room: R201, valid_from: day(-5), valid_to: null, reason: "Ремонт" }],
};
const ALL = ["reservations.view", "reservations.manage"];

async function open(handlers: Parameters<typeof mockApi>[0] = {}, permissions = ALL, path = "/room-chart") {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions })),
    "GET /api/v1/properties/options/": () => json([{ id: HOTEL, name: "Хотел Море", is_active: true }]),
    [`GET ${URL}`]: () => json(chart),
    ...handlers,
  });
  const app = renderApp(path);
  await screen.findByRole("group", { name: "Стая 101" });
  return { requests, ...app };
}
const row = (name: string) => screen.getByRole("group", { name });
const drag = (name: string, target: string) => {
  const dataTransfer = {};
  fireEvent.dragStart(screen.getByRole("link", { name }), { dataTransfer });
  fireEvent.dragOver(row(target), { dataTransfer });
  fireEvent.drop(row(target), { dataTransfer });
  fireEvent.dragEnd(screen.getByRole("link", { name }), { dataTransfer });
};
const patches = (requests: ReturnType<typeof mockApi>) =>
  requests.filter(({ method }) => method === "PATCH").map(({ path, body }) => ({ path, body }));

describe("room chart", () => {
  it("shows who is in which room", async () => {
    const { requests } = await open();
    const link = within(row("Стая 101")).getByRole("link", { name: "Мария Иванова" });
    expect(link).toHaveAttribute("href", `/reservations/${id(70)}`);
    expect(within(row("без номер")).getByRole("link", { name: "Петър Петров" })).toBeInTheDocument();
    expect(within(row("Стая 201")).getByText("Ремонт")).toBeInTheDocument();
    expect(requests.find(({ path }) => path === URL)?.query).toEqual({
      property: HOTEL,
      date_from: day(0),
      days: "14",
    });
  });

  it("moves to other days", async () => {
    const { requests, router } = await open();
    await userEvent.click(screen.getByRole("button", { name: "Напред" }));
    await waitFor(() => expect(requests.some(({ query }) => query.date_from === day(14))).toBe(true));
    expect(router.state.location.search).toContain(`from=${day(14)}`);
  });

  it("gives another room by dragging, only within the room type", async () => {
    const { requests } = await open({
      [`PATCH /api/v1/reserved-rooms/${WAITING}/`]: () => json({}),
      [`PATCH /api/v1/reserved-rooms/${STAY}/`]: () => json({}),
    });
    drag("Петър Петров", "Стая 201");
    drag("Мария Иванова", "Стая 101");
    expect(patches(requests)).toEqual([]);

    drag("Петър Петров", "Стая 102");
    expect(await screen.findByText("Стаята е сменена.")).toBeInTheDocument();
    drag("Мария Иванова", "без номер");
    await waitFor(() =>
      expect(patches(requests)).toEqual([
        { path: `/api/v1/reserved-rooms/${WAITING}/`, body: { room: R102 } },
        { path: `/api/v1/reserved-rooms/${STAY}/`, body: { room: null } },
      ]),
    );
  });

  it("says why a move is refused", async () => {
    await open({
      [`PATCH /api/v1/reserved-rooms/${WAITING}/`]: () =>
        apiError("validation_error", 400, { room: ["Стаята не е свободна за целия престой."] }),
    });
    drag("Петър Петров", "Стая 101");
    expect(await screen.findByText("Стаята не е свободна за целия престой.")).toBeInTheDocument();
  });

  it("starts a reservation in the chosen room from a free day", async () => {
    const offer = {
      room_type: DOUBLE,
      room_type_name: "Двойна",
      rate_plan: id(9),
      rate_plan_name: "Със закуска",
      total: "100.00",
      problems: [],
      amenities: [],
      full_price_for: null,
      conditions: [],
      nights: [],
      free: 2,
    };
    const { requests } = await open(
      {
        "POST /api/v1/room-offers/": () => json([offer]),
        "GET /api/v1/clients/": () =>
          json({ count: 1, results: [{ id: id(10), display_name: "Мария", phone: "", email: "" }] }),
        "POST /api/v1/reservations/": () => apiError("validation_error", 400, { room: ["Заета е."] }),
      },
      [...ALL, "clients.view"],
    );
    // Taken until the day of departure.
    expect(screen.queryByRole("button", { name: `Нова резервация, стая 101, ${day(1)}` })).toBeNull();
    expect(screen.queryByRole("button", { name: `Нова резервация, стая 201, ${day(1)}` })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: `Нова резервация, стая 101, ${day(2)}` }));

    expect(await screen.findByLabelText(/^Пристигане/)).toHaveValue(day(2));
    expect(screen.getByLabelText(/^Заминаване/)).toHaveValue(day(3));
    await userEvent.click(screen.getByRole("button", { name: "Търси стаи" }));
    await userEvent.click(await screen.findByRole("button", { name: "Избери" }));
    await userEvent.click(screen.getByRole("button", { name: "Избери" }));
    expect(screen.getByText("Двойна, Стая 101")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("combobox", { name: /^Клиент/ }));
    await userEvent.click(await screen.findByRole("option", { name: "Мария" }));
    await userEvent.click(screen.getByRole("button", { name: "Запиши резервацията" }));
    expect(await screen.findByText("Заета е.")).toBeInTheDocument();
    const sent = requests.find(({ method, path }) => method === "POST" && path === "/api/v1/reservations/");
    const rooms = (sent?.body as { rooms: { room?: string }[] }).rooms;
    expect(rooms.map(({ room }) => room)).toEqual([R101, undefined]);
  });

  it("only shows without the right to manage", async () => {
    await open({}, ["reservations.view"]);
    expect(screen.queryByRole("button", { name: /^Нова резервация/ })).toBeNull();
    expect(screen.getByRole("link", { name: "Мария Иванова" })).toHaveAttribute("draggable", "false");
  });
});
