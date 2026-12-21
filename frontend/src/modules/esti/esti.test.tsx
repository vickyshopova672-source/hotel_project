import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, renderApp } from "../../test/utils";

const HOTEL = "00000000-0000-0000-0000-000000000001";
const FILE = "00000000-0000-0000-0000-000000000002";
const stateUrl = `/api/v1/esti/hotels/${HOTEL}/`;
const settings = { unique_number: "BG-123", start_on: "2027-01-01" };
const file = {
  id: FILE,
  created_at: "2027-07-05T10:00:00Z",
  created_by: "Иван Петров",
  state: "waiting",
  new_count: 2,
  changed_count: 1,
  cancelled_count: 0,
};
const change = (name: string, kind: string, missing: string[] = []) => ({
  guest: name,
  name,
  reservation: "00000000-0000-0000-0000-000000000003",
  reservation_number: 7,
  arrived_at: "2027-07-05T10:00:00Z",
  kind,
  missing,
});

function open(state: object, handlers: Parameters<typeof mockApi>[0] = {}, permissions = ["guests.esti"]) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions })),
    "GET /api/v1/properties/options/": () => json([{ id: HOTEL, name: "Хотел Море", is_active: true }]),
    [`GET ${stateUrl}`]: () => json({ settings, waiting: null, changes: [], ...state }),
    "GET /api/v1/esti/files/": () => json({ count: 1, next: null, previous: null, results: [file] }),
    ...handlers,
  });
  return { requests, ...renderApp("/esti") };
}

describe("ESTI", () => {
  it("shows what has to be submitted and leaves out the incomplete guests", async () => {
    const { requests } = open(
      {
        changes: [
          change("Мария Иванова", "NEW"),
          change("Hans Braun", "UPD"),
          change("Анна Петрова", "NEW", ["personal_number", "document_country"]),
        ],
      },
      { [`POST ${stateUrl}create-file/`]: () => json(file, 201) },
    );
    const row = within(await screen.findByRole("row", { name: /Анна Петрова/ }));
    expect(row.getByText(/Липсва: .*Издаден от държава/)).toBeInTheDocument();
    expect(within(screen.getByRole("row", { name: /Hans Braun/ })).getByText("Промяна")).toBeInTheDocument();
    expect(screen.getByText(/Гости с непълни данни: 1/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Направи файл (2)" }));
    expect(await screen.findByText("Файлът е готов за сваляне.")).toBeInTheDocument();
    expect(requests.some(({ path }) => path === `${stateUrl}create-file/`)).toBe(true);
  });

  it("asks for the answer about the waiting file", async () => {
    const { requests } = open(
      { waiting: file },
      {
        [`POST /api/v1/esti/files/${FILE}/accept/`]: () => json({ ...file, state: "accepted" }),
        [`POST /api/v1/esti/files/${FILE}/reject/`]: () => json({ ...file, state: "rejected" }),
      },
    );
    expect(await screen.findByRole("link", { name: "Свали файла" })).toHaveAttribute(
      "href",
      `/api/v1/esti/files/${FILE}/download/`,
    );
    expect(screen.queryByRole("button", { name: /Направи файл/ })).not.toBeInTheDocument();
    expect(await screen.findByText("нови: 2, променени: 1, анулирани: 0")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "ЕСТИ го отхвърли" }));
    const dialog = within(await screen.findByRole("dialog"));
    expect(requests.some(({ method }) => method === "POST")).toBe(false);
    await userEvent.click(dialog.getByRole("button", { name: "ЕСТИ го отхвърли" }));
    expect(await screen.findByText("Гостите ще влязат отново в следващия файл.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await userEvent.click(screen.getByRole("button", { name: "ЕСТИ го прие" }));
    expect(await screen.findByText("Отбелязано е, че ЕСТИ прие файла.")).toBeInTheDocument();
  });

  it("asks for the settings first", async () => {
    let answer = () => apiError("validation_error", 400, { unique_number: ["Номерът е грешен."] });
    const { requests } = open({ settings: null }, { [`PATCH ${stateUrl}`]: () => answer() });
    await userEvent.click(await screen.findByRole("button", { name: "Въведи настройките" }));
    const dialog = within(await screen.findByRole("dialog"));
    await userEvent.type(dialog.getByLabelText(/Уникален номер в НТР/), "BG-9");
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    expect(await dialog.findByText("Номерът е грешен.")).toBeInTheDocument();
    answer = () => json({ settings, waiting: null, changes: [] });
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(requests.findLast(({ method }) => method === "PATCH")?.body).toMatchObject({
      unique_number: "BG-9",
    });
  });

  it("is only for those who may submit", async () => {
    const { requests } = open({}, {}, ["guests.view", "guests.documents"]);
    expect(await screen.findByText("Гости")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "ЕСТИ" })).not.toBeInTheDocument();
    expect(requests.some(({ path }) => path.includes("/esti/"))).toBe(false);
  });
});
