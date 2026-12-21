import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";

const HOTEL = "00000000-0000-0000-0000-000000000001";
const COMPANY = "00000000-0000-0000-0000-000000000002";
const RESERVATION = "00000000-0000-0000-0000-000000000003";

const daily = {
  name: "daily",
  title: "За деня",
  description: "Кой пристига",
  period: "day",
  subject: "hotel",
};
const occupancy = {
  name: "occupancy",
  title: "Заетост",
  description: "Продадени стаи",
  period: "range",
  subject: "hotel",
};
const invoices = {
  name: "invoices",
  title: "Издадени фактури",
  description: "За счетоводителя",
  period: "range",
  subject: "company",
};
const table = {
  title: "Всички",
  note: "Сумите са с ДДС.",
  link_to: "reservation",
  columns: [
    { title: "Клиент", type: "text" },
    { title: "Дата", type: "date" },
    { title: "Сума", type: "money" },
    { title: "Заетост", type: "percent" },
    { title: "Брой", type: "number" },
  ],
  rows: [{ link: RESERVATION, cells: ["Мария Иванова", "2027-07-05", "1200.50", "28.6", "2.00"] }],
  total: ["Общо", null, "1200.50", null, null],
};

function open(
  path: string,
  handlers: Parameters<typeof mockApi>[0] = {},
  reports: unknown[] = [daily, occupancy],
) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions: ["reports.view"] })),
    "GET /api/v1/properties/options/": () => json([{ id: HOTEL, name: "Хотел Море", is_active: true }]),
    "GET /api/v1/companies/options/": () => json([{ id: COMPANY, name: "Морски хотели", is_active: true }]),
    "GET /api/v1/reports/": () => json(reports),
    "GET /api/v1/reports/daily/": () => json([table]),
    "GET /api/v1/reports/occupancy/": () => json([{ ...table, rows: [], link_to: "" }]),
    "GET /api/v1/reports/invoices/": () => json([table]),
    ...handlers,
  });
  return { requests, ...renderApp(path) };
}
const lastQuery = (requests: ReturnType<typeof mockApi>, name: string) =>
  requests.filter(({ path }) => path === `/api/v1/reports/${name}/`).at(-1)?.query;

describe("reports", () => {
  it("formats the cells by the type of the column", async () => {
    open("/reports?day=2027-07-05");
    const section = within(await screen.findByRole("region", { name: "Всички" }));
    const row = within(section.getByRole("row", { name: /Мария Иванова/ }));
    const texts = row.getAllByRole("cell").map(({ textContent }) => textContent?.replace(/\s/g, " "));
    expect(texts.slice(0, 5)).toEqual(["Мария Иванова", "5.07.2027 г.", "1200,50 €", "28,6 %", "2"]);
    expect(row.getByRole("link", { name: "Отвори" })).toHaveAttribute("href", `/reservations/${RESERVATION}`);
    expect(section.getByText("Сумите са с ДДС.")).toBeInTheDocument();
  });

  it("asks for what the report needs and keeps the choice", async () => {
    const { requests } = open("/reports/occupancy?from=2027-07-01&to=2027-07-31");
    expect(await screen.findByText("Няма данни.")).toBeInTheDocument();
    expect(lastQuery(requests, "occupancy")).toEqual({
      property: HOTEL,
      date_from: "2027-07-01",
      date_to: "2027-07-31",
    });
    await userEvent.click(screen.getByRole("tab", { name: "За деня" }));
    await screen.findByText("Мария Иванова");
    expect(Object.keys(lastQuery(requests, "daily") ?? {})).toEqual(["property", "date_from"]);
    await userEvent.click(screen.getByRole("tab", { name: "Заетост" }));
    expect(await screen.findByLabelText("От дата")).toHaveValue("2027-07-01");
  });

  it("offers the same report as an Excel file", async () => {
    open("/reports/invoices?from=2027-07-01&to=2027-07-31", {}, [invoices]);
    expect(await screen.findByRole("link", { name: "Excel" })).toHaveAttribute(
      "href",
      `/api/v1/reports/invoices/excel/?company=${COMPANY}&date_from=2027-07-01&date_to=2027-07-31&language=bg`,
    );
  });

  it("says what is wrong with the period", async () => {
    open("/reports/occupancy?from=2027-07-31&to=2027-07-01", {
      "GET /api/v1/reports/occupancy/": () =>
        apiError("validation_error", 400, { date_to: ["Краят е преди началото."] }),
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("Краят е преди началото.");
    expect(screen.queryByRole("link", { name: "Excel" })).not.toBeInTheDocument();
  });

  it("are in the menu only with a right", async () => {
    open("/", { "GET /api/v1/auth/me/": () => json(makeUser({ permissions: ["reports.finance"] })) });
    expect(await screen.findByRole("link", { name: "Справки" })).toBeInTheDocument();
  });

  it("are refused without a right", async () => {
    open("/reports", { "GET /api/v1/auth/me/": () => json(makeUser()) }, []);
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.queryByRole("link", { name: "Справки" })).not.toBeInTheDocument();
  });
});
