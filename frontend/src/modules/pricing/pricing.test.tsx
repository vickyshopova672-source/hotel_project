import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";

const HOTEL = "00000000-0000-0000-0000-0000000000b1";
const PLAN = "00000000-0000-0000-0000-0000000000f1";
const PLAN_URL = `/api/v1/rate-plans/${PLAN}/`;
const page = (results: unknown[]) => json({ count: results.length, results });
const named = (id: string, name: string, extra = {}) => ({
  id,
  name,
  translations: {},
  is_active: true,
  is_deleted: false,
  ...extra,
});
const plan = named(PLAN, "Стандартна", {
  property: HOTEL,
  code: "STD",
  meal_plan: "m1",
  policy: null,
  policy_name: "Плащане на място",
  conditions: ["Безплатен отказ до 2 дни преди пристигането."],
  description: "",
});
const types = [named("t1", "Двойна", { code: "DBL" }), named("t2", "Единична", { code: "SGL" })];

function open(
  path: string,
  handlers: Parameters<typeof mockApi>[0] = {},
  permissions = ["prices.view", "prices.manage"],
) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions: ["properties.view", ...permissions] })),
    [`GET /api/v1/properties/${HOTEL}/`]: () =>
      json({ id: HOTEL, name: "Хотел Море", property_type: "hotel", is_active: true }),
    "GET /api/v1/meal-plans/options/": () => json([named("m1", "Нощувка със закуска")]),
    "GET /api/v1/age-groups/options/": () => json([named("a1", "Дете")]),
    "GET /api/v1/room-types/options/": () => json(types),
    "GET /api/v1/rate-plans/": () => page([plan]),
    [`GET ${PLAN_URL}`]: () => json(plan),
    [`GET ${PLAN_URL}prices/`]: () => json([{ room_type: "t1", day: "2027-07-02", price: "130.50" }]),
    "GET /api/v1/extra-person-charges/": () => page([]),
    ...handlers,
  });
  renderApp(path);
  return requests;
}
const PLAN_PAGE = `/hotels/${HOTEL}/rate-plans/${PLAN}`;
const dialog = () => within(screen.getByRole("dialog"));
const click = async (name: string) => userEvent.click(await screen.findByRole("button", { name }));
const save = () => userEvent.click(dialog().getByRole("button", { name: "Запази" }));
const posted = (requests: ReturnType<typeof mockApi>) =>
  requests.find(({ method }) => method === "POST")?.body;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(2027, 6, 5) });
});
afterEach(() => {
  vi.useRealTimers();
});

describe("rate plans", () => {
  it("lists the plans with their conditions", async () => {
    open(`/hotels/${HOTEL}?tab=prices`);
    expect(await screen.findByRole("link", { name: "Стандартна" })).toHaveAttribute("href", PLAN_PAGE);
    expect(await screen.findByText("Нощувка със закуска")).toBeInTheDocument();
    expect(screen.getByText("Плащане на място")).toBeInTheDocument();
    expect(screen.getByText("Безплатен отказ до 2 дни преди пристигането.")).toBeInTheDocument();
  });

  it("shows the prices by month", async () => {
    const requests = open(PLAN_PAGE);
    expect(await screen.findByText("130,5")).toBeInTheDocument();
    expect(screen.getAllByTitle("не се продава")).toHaveLength(61);
    await click("Следващ месец");
    await waitFor(() =>
      expect(requests[requests.length - 1]?.query).toEqual({
        date_from: "2027-08-01",
        date_to: "2027-08-31",
      }),
    );
  });

  it("sets the prices of a season, only for the filled room types", async () => {
    const requests = open(PLAN_PAGE, { [`POST ${PLAN_URL}set-prices/`]: () => json({ nights: 10 }) });
    await screen.findByText("130,5");
    await click("Задай цени");
    await screen.findByRole("dialog");
    await save();
    expect(await dialog().findByText("Въведете поне една цена.")).toBeInTheDocument();
    expect(posted(requests)).toBeUndefined();

    for (const day of ["пн", "вт", "ср", "чт", "нд"]) await userEvent.click(dialog().getByLabelText(day));
    await userEvent.type(dialog().getByLabelText("DBL – Двойна"), "130,50");
    await save();
    await waitFor(() =>
      expect(posted(requests)).toEqual({
        date_from: "2027-07-01",
        date_to: "2027-07-31",
        weekdays: [5, 6],
        prices: [{ room_type: "t1", price: "130.5" }],
      }),
    );
  });

  it("stops the sale of a room type", async () => {
    const requests = open(PLAN_PAGE, { [`POST ${PLAN_URL}set-prices/`]: () => json({ nights: 31 }) });
    await screen.findByText("130,5");
    await click("Задай цени");
    await userEvent.click(await screen.findByLabelText("SGL – Единична – не се продава"));
    await save();
    await waitFor(() =>
      expect(posted(requests)).toMatchObject({ prices: [{ room_type: "t2", price: null }] }),
    );
  });

  it("adds a percent charge for an extra guest", async () => {
    const requests = open(PLAN_PAGE, { "POST /api/v1/extra-person-charges/": () => json({}, 201) });
    await userEvent.click(await screen.findByRole("tab", { name: "Допълнителни гости" }));
    await click("Ново доплащане");
    await screen.findByRole("dialog");
    await userEvent.click(dialog().getByRole("combobox", { name: /^Възрастова група/ }));
    await userEvent.click(await screen.findByRole("option", { name: "Дете" }));
    await userEvent.click(dialog().getByText("Процент от стаята"));
    await userEvent.type(dialog().getByLabelText(/^Процент от цената на стаята/), "50");
    await userEvent.clear(dialog().getByLabelText(/^Колко от тях са безплатни/));
    await userEvent.type(dialog().getByLabelText(/^Колко от тях са безплатни/), "1");
    await save();
    await waitFor(() =>
      expect(posted(requests)).toEqual({
        rate_plan: PLAN,
        room_type: null,
        age_group: "a1",
        free_guests: 1,
        mode: "percent",
        value: "50",
        valid_from: null,
        valid_to: null,
      }),
    );
  });

  it("adds a discount for a child, a percent of the price of one bed", async () => {
    const requests = open(PLAN_PAGE, {
      "GET /api/v1/child-discounts/": () => page([]),
      "POST /api/v1/child-discounts/": () => json({}, 201),
    });
    await userEvent.click(await screen.findByRole("tab", { name: "Деца на редовно легло" }));
    await click("Нова отстъпка");
    await screen.findByRole("dialog");
    expect(dialog().getByText("Процент от леглото")).toBeInTheDocument();
    await userEvent.click(dialog().getByRole("combobox", { name: /^Възрастова група/ }));
    await userEvent.click(await screen.findByRole("option", { name: "Дете" }));
    await userEvent.type(dialog().getByLabelText(/^Процент от цената на едно легло/), "50");
    await save();
    await waitFor(() =>
      expect(posted(requests)).toEqual({
        rate_plan: PLAN,
        room_type: null,
        age_group: "a1",
        mode: "percent",
        value: "50",
        valid_from: null,
        valid_to: null,
      }),
    );
  });

  it("is read-only without the right to manage", async () => {
    open(PLAN_PAGE, {}, ["prices.view"]);
    expect(await screen.findByText("130,5")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Задай цени" })).not.toBeInTheDocument();
  });
});

describe("price calculator", () => {
  const CALCULATOR = `/hotels/${HOTEL}?tab=calculator`;
  const offer = (extra: object) => ({
    room_type: "t1",
    room_type_name: "Двойна",
    rate_plan: PLAN,
    rate_plan_name: "Стандартна",
    total: null,
    nights: [],
    problems: [],
    amenities: [],
    full_price_for: null,
    conditions: [],
    ...extra,
  });

  it("shows the price, how it adds up and what cannot be sold", async () => {
    const requests = open(CALCULATOR, {
      "POST /api/v1/price-quotes/": () =>
        json([
          offer({
            total: "125.00",
            nights: [
              {
                day: "2027-07-05",
                total: "125.00",
                lines: [
                  { kind: "room", amount: "100.00", guests: null, age_group_name: null },
                  { kind: "child", amount: "-18.00", guests: null, age_group_name: "Дете" },
                  { kind: "extra", amount: "25.00", guests: null, age_group_name: "Дете" },
                ],
              },
            ],
          }),
          offer({ room_type: "t2", room_type_name: "Единична", problems: ["Гостите са повече."] }),
        ]),
    });
    await click("Добави дете");
    await click("Изчисли");
    expect(await screen.findByText("Полето е задължително.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/^Дете 1, години/), "5");
    await click("Изчисли");

    const card = within(await screen.findByRole("region", { name: "Двойна, Стандартна" }));
    expect(card.getByText(/^125,00/)).toBeInTheDocument();
    await userEvent.click(card.getByRole("button", { name: "Как е изчислено" }));
    expect(card.getByText(/Отстъпка за дете \(Дете\): -18,00/)).toBeInTheDocument();
    expect(card.getByText(/Допълнителен гост \(Дете\): 25,00/)).toBeInTheDocument();
    expect(screen.getByText("Гостите са повече.")).toBeInTheDocument();
    expect(posted(requests)).toEqual({
      property: HOTEL,
      arrival: "2027-07-05",
      departure: "2027-07-06",
      adults: 2,
      children_ages: [5],
    });
  });

  it("leads to where the missing price or charge is entered", async () => {
    open(CALCULATOR, {
      "POST /api/v1/price-quotes/": () =>
        json([
          offer({ problems: ["Няма цена."], missing: "price", missing_day: "2027-08-05" }),
          offer({ room_type: "t2", problems: ["Няма доплащане."], missing: "charge", missing_day: null }),
          offer({ room_type: "t3", problems: ["Гостите са повече."], missing: null, missing_day: null }),
        ]),
    });
    await click("Изчисли");
    const plan = `/hotels/${HOTEL}/rate-plans/${PLAN}`;
    expect(await screen.findByRole("link", { name: "Въведи цени" })).toHaveAttribute(
      "href",
      `${plan}?tab=calendar&month=2027-08`,
    );
    expect(screen.getByRole("link", { name: "Въведи доплащане" })).toHaveAttribute(
      "href",
      `${plan}?tab=extra`,
    );
  });

  it("opens the calendar on the asked month", async () => {
    open(`${PLAN_PAGE}?tab=calendar&month=2028-02`);
    expect(await screen.findByRole("heading", { name: /февруари 2028/ })).toBeInTheDocument();
  });

  it("says that one guest pays for a full room and where to change it", async () => {
    open(CALCULATOR, {
      "POST /api/v1/price-quotes/": () => json([offer({ total: "100.00", full_price_for: 1 })]),
    });
    await click("Изчисли");
    expect(await screen.findByText(/Гости: 1, но цената е за пълна стая/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Задай отстъпка" })).toHaveAttribute(
      "href",
      `/hotels/${HOTEL}/rate-plans/${PLAN}?tab=discounts`,
    );
  });

  it("shows what is wrong with the dates", async () => {
    open(CALCULATOR, {
      "POST /api/v1/price-quotes/": () =>
        apiError("validation_error", 400, { departure: ["Заминаването трябва да е след пристигането."] }),
    });
    await click("Изчисли");
    expect(await screen.findByRole("alert")).toHaveTextContent("Заминаването трябва да е след пристигането.");
  });
});
