import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { json, makeUser, mockApi, renderApp } from "../../test/utils";

const ID = "00000000-0000-0000-0000-0000000000c1";
const URL_ONE = `/api/v1/clients/${ID}/`;
const page = (results: unknown[]) => json({ count: results.length, results });
const maria = {
  id: ID,
  kind: "person",
  display_name: "Мария Иванова",
  first_name: "Мария",
  middle_name: "",
  last_name: "Иванова",
  birth_date: "1990-05-01",
  citizenship: "BG",
  company_name: "",
  eik: null,
  vat_number: "",
  manager_name: "",
  country: "BG",
  city: "",
  postal_code: "",
  address: "",
  phone: "",
  email: "maria@example.com",
  website: "",
  language: "bg",
  marketing_consent: false,
  marketing_consent_at: null,
  marketing_consent_source: "",
  is_active: true,
  notes: "",
  is_anonymized: false,
  is_deleted: false,
};
const erased = { ...maria, display_name: "", first_name: "", last_name: "", is_anonymized: true };
const ALL = ["clients.view", "clients.manage", "clients.privacy"];

function open(path: string, handlers: Parameters<typeof mockApi>[0] = {}, permissions = ALL) {
  const requests = mockApi({
    "GET /api/v1/auth/me/": () => json(makeUser({ permissions })),
    "GET /api/v1/countries/options/": () =>
      json([{ id: "1", code: "BG", name: "България", translations: {}, is_active: true }]),
    "GET /api/v1/clients/": () => page([maria]),
    [`GET ${URL_ONE}`]: () => json(maria),
    ...handlers,
  });
  renderApp(path);
  return requests;
}
const dialog = () => within(screen.getByRole("dialog"));
const save = () => userEvent.click(dialog().getByRole("button", { name: "Запази" }));
const posts = (requests: ReturnType<typeof mockApi>) => requests.filter(({ method }) => method === "POST");

describe("clients", () => {
  it("asks for different fields for a person and a company", async () => {
    const requests = open("/clients", { "POST /api/v1/clients/": () => json(maria, 201) });
    await userEvent.click(await screen.findByRole("button", { name: "Нов клиент" }));
    await screen.findByRole("dialog");
    await save();
    expect(await dialog().findAllByText("Полето е задължително.")).toHaveLength(2);

    await userEvent.click(dialog().getByText("Фирма"));
    expect(dialog().queryByLabelText(/^Фамилия/)).not.toBeInTheDocument();
    await userEvent.type(dialog().getByLabelText(/^Име на фирмата/), "Турист ООД");
    await userEvent.type(dialog().getByLabelText(/^ЕИК/), "123456786");
    await save();
    await waitFor(() =>
      expect(posts(requests)[0]?.body).toMatchObject({
        kind: "company",
        company_name: "Турист ООД",
        eik: "123456786",
        birth_date: null,
      }),
    );
  });

  it("needs to know how the consent to advertising was given", async () => {
    const requests = open("/clients", { [`PATCH ${URL_ONE}`]: () => json(maria) });
    await userEvent.click(await screen.findByRole("button", { name: "Редактирай Мария Иванова" }));
    await userEvent.click(await screen.findByLabelText("Съгласие за реклама"));
    await save();
    expect(await dialog().findByText("Полето е задължително.")).toBeInTheDocument();
    await userEvent.type(dialog().getByLabelText(/^Как е дадено съгласието/), "Формуляр");
    await save();
    await waitFor(() =>
      expect(requests.find(({ method }) => method === "PATCH")?.body).toMatchObject({
        marketing_consent: true,
        marketing_consent_source: "Формуляр",
      }),
    );
  });

  it("anonymizes only after confirmation", async () => {
    let current: object = maria;
    const requests = open(`/clients/${ID}`, {
      [`GET ${URL_ONE}`]: () => json(current),
      [`POST ${URL_ONE}anonymize/`]: () => {
        current = erased;
        return json(erased);
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Анонимизирай" }));
    await screen.findByRole("dialog");
    expect(posts(requests)).toHaveLength(0);
    await userEvent.click(dialog().getByRole("button", { name: "Анонимизирай" }));

    expect(await screen.findByRole("heading", { name: "Анонимизиран клиент" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Копие на данните" })).not.toBeInTheDocument();
  });

  it("downloads a copy of the data", async () => {
    const createObjectURL = vi.fn(() => "blob:x");
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    open(`/clients/${ID}`, {
      [`POST ${URL_ONE}export-data/`]: () => json({ client: maria, history: [] }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Копие на данните" }));
    expect(await screen.findByText("Файлът с данните е изтеглен.")).toBeInTheDocument();
    expect(createObjectURL).toHaveBeenCalledOnce();
  });

  it("hides the personal data actions without the right for them", async () => {
    open(`/clients/${ID}`, {}, ["clients.view", "clients.manage"]);
    expect(await screen.findByRole("heading", { name: "Мария Иванова" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Анонимизирай" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Доставчици" })).not.toBeInTheDocument();
  });

  it("does not offer to edit an anonymized client", async () => {
    open("/clients", { "GET /api/v1/clients/": () => page([erased]) });
    expect(await screen.findByRole("link", { name: "Анонимизиран клиент" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Редактирай/ })).not.toBeInTheDocument();
  });
});
