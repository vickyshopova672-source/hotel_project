import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { json, makeUser, mockApi, renderApp } from "../../test/utils";

const HOTEL = "00000000-0000-0000-0000-0000000000b1";
const page = (results: unknown[]) => json({ count: results.length, results });
const type = { id: "t1", code: "DBL", name: "Двойна", translations: {}, is_active: true };
const makeRoom = (id: string, number: string, extra = {}) => ({
  id,
  property: HOTEL,
  number,
  floor: 1,
  building: null,
  building_name: null,
  room_type: type.id,
  amenities: [],
  is_active: true,
  out_of_order: false,
  notes: "",
  is_deleted: false,
  ...extra,
});

function open(handlers: Parameters<typeof mockApi>[0] = {}, permissions = ["rooms.view", "rooms.manage"]) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions: ["properties.view", ...permissions] })),
    [`GET /api/v1/properties/${HOTEL}/`]: () =>
      json({ id: HOTEL, name: "Хотел Море", property_type: "hotel", is_active: true }),
    "GET /api/v1/room-types/options/": () => json([type]),
    "GET /api/v1/buildings/": () => page([]),
    "GET /api/v1/amenities/options/": () => json([]),
    "GET /api/v1/amenity-categories/options/": () => json([]),
    "GET /api/v1/rooms/": () => page([makeRoom("r1", "101"), makeRoom("r2", "102", { out_of_order: true })]),
    "GET /api/v1/property-operators/": () => page([]),
    ...handlers,
  });
  renderApp(`/hotels/${HOTEL}`);
  return requests;
}
const button = (name: string | RegExp) => screen.findByRole("button", { name });

describe("rooms of a hotel", () => {
  it("shows the rooms, read-only for viewers", async () => {
    open({}, ["rooms.view"]);
    const row = (await screen.findByText("102")).closest("tr")!;
    expect(within(row).getByText("Извън употреба")).toBeInTheDocument();
    expect(await within(row).findByText("DBL – Двойна")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Много стаи наведнъж" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Избери 101")).not.toBeInTheDocument();
  });

  it("asks for a room type first", async () => {
    open({ "GET /api/v1/room-types/options/": () => json([]) });
    expect(await screen.findByText(/Първо добавете поне един вид стая/)).toBeInTheDocument();
  });

  it("creates only the rooms left in the preview", async () => {
    const requests = open({
      "POST /api/v1/rooms/bulk-create/": ({ body }) =>
        (body as { dry_run: boolean }).dry_run
          ? json({ created: 0, errors: [{ index: 0, message: "Вече има стая с този номер." }] })
          : json({ created: 1, errors: [] }),
    });
    await userEvent.click(await button("Много стаи наведнъж"));
    await userEvent.click(await screen.findByRole("tab", { name: "От Excel" }));
    fireEvent.change(screen.getByLabelText("Редове от Excel"), {
      target: { value: "101\t1\tDBL\n103\t1\tDBL\n104\t1\tDBL" },
    });
    await userEvent.click(
      within(within(screen.getByRole("dialog")).getByRole("tabpanel")).getByRole("button", {
        name: "Преглед",
      }),
    );

    expect(await screen.findByText("Вече има стая с този номер.")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Избери 104"));
    await userEvent.click(await button("Създай стаите: 1"));

    expect(await screen.findByText("Стаите са създадени.")).toBeInTheDocument();
    expect(requests.filter(({ method }) => method === "POST").at(-1)?.body).toEqual({
      property: HOTEL,
      dry_run: false,
      rooms: [{ number: "103", floor: 1, room_type: "t1", building: null }],
    });
  });

  it("changes the selected rooms and sends only what is filled in", async () => {
    const requests = open({ "POST /api/v1/rooms/bulk-update/": () => json({ updated: 2 }) });
    await userEvent.click(await screen.findByLabelText("Избери всички на страницата"));
    await userEvent.click(await button("Промени избраните"));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Запази" }));
    expect(await within(dialog).findByText("Изберете поне една промяна.")).toBeInTheDocument();

    await userEvent.type(within(dialog).getByLabelText("Етаж"), "3");
    await userEvent.click(within(dialog).getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(screen.queryByText("Избрани: 2")).not.toBeInTheDocument());
    expect(requests.find(({ path }) => path.endsWith("bulk-update/"))?.body).toEqual({
      rooms: ["r1", "r2"],
      floor: 3,
      add_amenities: [],
      remove_amenities: [],
    });
  });

  it("puts a room out of order", async () => {
    const requests = open({ "POST /api/v1/room-outages/": () => json({}, 201) });
    await userEvent.click(await button("Още действия за 101"));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Извън употреба" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/^От/), { target: { value: "2026-12-20" } });
    await userEvent.type(within(dialog).getByLabelText(/Причина/), "Ремонт");
    await userEvent.click(within(dialog).getByRole("button", { name: "Запази" }));
    await waitFor(() =>
      expect(requests.find(({ method }) => method === "POST")?.body).toEqual({
        room: "r1",
        valid_from: "2026-12-20",
        valid_to: null,
        reason: "Ремонт",
      }),
    );
  });
});
