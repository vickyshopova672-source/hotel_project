import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import i18n from "../../i18n";
import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";

const HOTEL = "00000000-0000-0000-0000-000000000001";
const PLAN = "00000000-0000-0000-0000-000000000002";
const PUBLIC = "/api/v1/public/hotels/more/";
const hotel = {
  name: "Хотел Море",
  stars: 3,
  city: "Варна",
  address: "ул. Морска 1",
  phone: "+359 52 123 456",
  email: "hotel@example.com",
  check_in_time: "14:00:00",
  check_out_time: "12:00:00",
  privacy_url: "https://example.com/privacy",
};
const offer = {
  room_type: "00000000-0000-0000-0000-000000000003",
  room_type_name: "Двойна стая",
  amenities: ["Климатик"],
  rate_plan: PLAN,
  rate_plan_name: "Със закуска",
  conditions: ["Без предплащане: плаща се на място.", "Безплатен отказ до 04.07.2027."],
  total: "200.00",
};

function openPage(handlers: Parameters<typeof mockApi>[0] = {}, path = "/book/more") {
  const requests = mockApi({
    [`GET ${PUBLIC}`]: () => json(hotel),
    [`POST ${PUBLIC}offers/`]: () => json([offer]),
    [`POST ${PUBLIC}requests/`]: () => json({ number: 7, hold_until: "2027-07-07" }, 201),
    ...handlers,
  });
  return { requests, ...renderApp(path) };
}

async function chooseRoom() {
  await userEvent.click(await screen.findByRole("button", { name: "Търси" }));
  const room = within(await screen.findByRole("region", { name: "Двойна стая, Със закуска" }));
  expect(room.getByText(/200,00/)).toBeInTheDocument();
  await userEvent.click(room.getByRole("button", { name: "Избери" }));
}

async function fillIn() {
  await userEvent.type(screen.getByLabelText(/^Име( \*)?$/), "Елена");
  await userEvent.type(screen.getByLabelText(/Фамилия/), "Стоянова");
  await userEvent.type(screen.getByLabelText(/Имейл/), "elena@example.com");
  await userEvent.type(screen.getByLabelText(/Телефон/), "0888123456");
}

const send = () => userEvent.click(screen.getByRole("button", { name: "Изпрати заявката" }));

afterEach(async () => {
  localStorage.clear();
  await i18n.changeLanguage("bg");
});

describe("the page for guests", () => {
  it("takes a request without login", async () => {
    const { requests } = openPage();
    await chooseRoom();
    expect(screen.getAllByText("Безплатен отказ до 04.07.2027.").length).toBeGreaterThan(0);
    await send();
    expect(screen.getByText("Въведете валиден имейл.")).toBeInTheDocument();
    expect(requests.some(({ path }) => path.endsWith("/requests/"))).toBe(false);

    await fillIn();
    expect(screen.getByRole("link", { name: "Политика за личните данни" })).toHaveAttribute(
      "href",
      hotel.privacy_url,
    );
    await send();
    expect(await screen.findByText("Получихме заявка № 7")).toBeInTheDocument();
    expect(screen.getByText(/още не е потвърдена/)).toBeInTheDocument();
    expect(requests.at(-1)?.body).toMatchObject({
      room_type: offer.room_type,
      rate_plan: PLAN,
      expected_total: "200.00",
      adults: 2,
      email: "elena@example.com",
      website: "",
    });
    // Nothing of the system is asked for.
    expect(requests.every(({ path }) => path.startsWith("/api/v1/public/") || path.endsWith("/csrf/"))).toBe(
      true,
    );
  });

  it("offers to search again when the price has changed", async () => {
    const { requests } = openPage({ [`POST ${PUBLIC}requests/`]: () => apiError("price_changed", 409) });
    await chooseRoom();
    await fillIn();
    await send();
    const alert = within(await screen.findByRole("alert"));
    await userEvent.click(alert.getByRole("button", { name: "Потърси отново" }));
    expect(await screen.findByRole("region", { name: "Двойна стая, Със закуска" })).toBeInTheDocument();
    expect(requests.filter(({ path }) => path.endsWith("/offers/"))).toHaveLength(2);
  });

  it("says when nothing is free and when the page is closed", async () => {
    const { unmount } = openPage({ [`POST ${PUBLIC}offers/`]: () => json([]) });
    await userEvent.click(await screen.findByRole("button", { name: "Търси" }));
    expect(await screen.findByText(/няма свободни стаи/)).toBeInTheDocument();
    unmount();
    openPage({ [`GET ${PUBLIC}`]: () => apiError("not_found", 404) });
    expect(await screen.findByText(/не съществува или в момента не приема/)).toBeInTheDocument();
  });

  it("opens in the language of the site that links to it", async () => {
    const { requests } = openPage({}, "/book/more?lang=en");
    expect(await screen.findByRole("button", { name: "Search" })).toBeInTheDocument();
    expect(requests.at(-1)?.headers.get("Accept-Language")).toBe("en");
  });
});

describe("the settings of the page", () => {
  const url = `/api/v1/booking-pages/${HOTEL}/`;
  const plans = [
    { id: PLAN, name: "Със закуска" },
    { id: "00000000-0000-0000-0000-000000000009", name: "За агенции" },
  ];
  const record = {
    id: HOTEL,
    name: "Хотел Море",
    property_type: "hotel",
    is_active: true,
    is_deleted: false,
    check_in_time: "14:00:00",
    check_out_time: "12:00:00",
  };

  function openSettings(permissions: string[], page: object | null = null) {
    const requests = mockApi({
      "GET /api/v1/auth/me/": () => json(makeUser({ permissions })),
      [`GET /api/v1/properties/${HOTEL}/`]: () => json(record),
      [`GET ${url}`]: () => json({ page, plans }),
      [`PATCH ${url}`]: () => json({ page, plans }),
      "GET /api/v1/property-operators/": () => json({ count: 0, next: null, previous: null, results: [] }),
    });
    renderApp(`/hotels/${HOTEL}`);
    return requests;
  }

  it("shows to guests only the chosen plans", async () => {
    const requests = openSettings(["properties.view", "properties.manage"]);
    await userEvent.click(await screen.findByRole("tab", { name: "Резервации от сайта" }));
    await userEvent.click(await screen.findByRole("button", { name: "Направи страница" }));
    const dialog = within(await screen.findByRole("dialog"));
    await userEvent.type(dialog.getByLabelText(/^Адрес/), "more");
    await userEvent.click(dialog.getByRole("checkbox", { name: "Със закуска" }));
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(requests.find(({ method }) => method === "PATCH")?.body).toMatchObject({
      is_open: true,
      slug: "more",
      rate_plans: [PLAN],
      hold_days: 2,
    });
  });

  it("links to the open page and cannot be changed without the right", async () => {
    const page = { is_open: true, slug: "more", rate_plans: [PLAN], hold_days: 2 };
    openSettings(["properties.view"], { ...page, notify_email: "", privacy_url: "" });
    await userEvent.click(await screen.findByRole("tab", { name: "Резервации от сайта" }));
    expect(await screen.findByRole("link", { name: /\/book\/more$/ })).toBeInTheDocument();
    expect(screen.getByText(/Със закуска/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Промени" })).not.toBeInTheDocument();
  });
});
