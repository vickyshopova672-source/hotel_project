import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, json, makeUser, mockApi, noContent, renderApp } from "../test/utils";
import type { Role } from "./roles/api";
import type { User } from "./users/api";
import { generatePassword } from "./users/generatePassword";

const ME = "GET /api/v1/auth/me/";
const ALL = ["audit.view", "roles.manage", "roles.view", "users.manage", "users.view"];
const admin = (permissions = ALL) => json(makeUser({ permissions }));
const page = (results: unknown[], count = results.length) => json({ count, results });

const reception = { id: "00000000-0000-0000-0000-0000000000a1", name: "Рецепция" };

function makeRecord(overrides: Partial<User> = {}): User {
  return {
    id: "00000000-0000-0000-0000-000000000002",
    email: "maria@example.com",
    first_name: "Мария",
    last_name: "Иванова",
    full_name: "Мария Иванова",
    phone: "",
    language: "bg",
    is_active: true,
    roles: [reception],
    is_superadmin: false,
    is_locked: false,
    must_change_password: false,
    has_two_factor: false,
    last_login: null,
    created_at: "2026-12-01T10:00:00Z",
    is_deleted: false,
    ...overrides,
  };
}
const maria = makeRecord();
const mariaUrl = `/api/v1/users/${maria.id}/`;

async function openMenu(name: string, item: string) {
  await userEvent.click(await screen.findByRole("button", { name: `Още действия за ${name}` }));
  await userEvent.click(await screen.findByRole("menuitem", { name: item }));
}

describe("access", () => {
  it("shows only permitted modules in the menu and blocks the others", async () => {
    mockApi({ [ME]: () => admin(["users.view"]) });
    renderApp("/roles");

    expect(await screen.findByRole("alert")).toHaveTextContent("Нямате права за това действие.");
    expect(screen.getByRole("link", { name: "Потребители" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Роли" })).not.toBeInTheDocument();
  });

  it("gives viewers a read-only list", async () => {
    mockApi({ [ME]: () => admin(["users.view"]), "GET /api/v1/users/": () => page([maria]) });
    renderApp("/users");

    expect(await screen.findByText("Мария Иванова")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Нов потребител" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Редактирай Мария Иванова" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Само изтрити")).not.toBeInTheDocument();
  });
});

describe("list", () => {
  it("sends search, sorting, page and the deleted filter to the backend", async () => {
    const requests = mockApi({ [ME]: () => admin(), "GET /api/v1/users/": () => page([maria], 60) });
    renderApp("/users");
    const last = () => requests.filter((r) => r.path === "/api/v1/users/").at(-1)?.query;

    await userEvent.click(await screen.findByRole("button", { name: "3" }));
    await waitFor(() => expect(last()).toMatchObject({ page: "3", page_size: "25" }));

    await userEvent.click(screen.getByRole("button", { name: "Имейл" }));
    await waitFor(() => expect(last()).toMatchObject({ page: "1", ordering: "email" }));
    await userEvent.click(screen.getByRole("button", { name: "Имейл" }));
    await waitFor(() => expect(last()).toMatchObject({ ordering: "-email" }));

    await userEvent.type(screen.getByLabelText("Търсене"), "мария");
    await userEvent.click(screen.getByLabelText("Само изтрити"));
    await waitFor(() => expect(last()).toMatchObject({ search: "мария", deleted: "true" }));
  });

  it("deletes after confirmation", async () => {
    let rows = [maria];
    mockApi({
      [ME]: () => admin(),
      "GET /api/v1/users/": () => page(rows),
      [`DELETE ${mariaUrl}`]: () => {
        rows = [];
        return noContent();
      },
    });
    renderApp("/users");

    await openMenu("Мария Иванова", "Изтрий");
    const dialog = await screen.findByRole("dialog");
    expect(rows).toHaveLength(1);
    await userEvent.click(within(dialog).getByRole("button", { name: "Изтрий" }));

    expect(await screen.findByText("Няма записи.")).toBeInTheDocument();
  });

  it("removes the second code of a colleague after confirmation", async () => {
    const requests = mockApi({
      [ME]: () => admin(),
      "GET /api/v1/users/": () => page([makeRecord({ has_two_factor: true })]),
      [`POST ${mariaUrl}reset-two-factor/`]: noContent,
    });
    renderApp("/users");
    await openMenu("Мария Иванова", "Премахни втория код");
    const dialog = within(await screen.findByRole("dialog"));
    expect(requests.some((r) => r.method === "POST")).toBe(false);
    await userEvent.click(dialog.getByRole("button", { name: "Премахни втория код" }));

    expect(await screen.findByText("Вторият код е премахнат.")).toBeInTheDocument();
  });

  it("restores a deleted record", async () => {
    const requests = mockApi({
      [ME]: () => admin(),
      "GET /api/v1/users/": () => page([makeRecord({ is_deleted: true })]),
      [`POST ${mariaUrl}restore/`]: () => json(maria),
    });
    renderApp("/users");

    await openMenu("Мария Иванова", "Възстанови");

    expect(await screen.findByText("Записът е възстановен.")).toBeInTheDocument();
    expect(requests.some((r) => r.path === `${mariaUrl}restore/`)).toBe(true);
  });

  it("shows the change history with translated fields and values", async () => {
    mockApi({
      [ME]: () => admin(),
      "GET /api/v1/users/": () => page([maria]),
      [`GET ${mariaUrl}history/`]: () =>
        json([
          {
            id: 2,
            type: "changed",
            at: "2026-12-02T10:00:00Z",
            user: "Иван Петров",
            changes: [{ field: "is_active", old: true, new: false }],
          },
          { id: 1, type: "created", at: "2026-12-01T10:00:00Z", user: null, changes: [] },
        ]),
    });
    renderApp("/users");

    await openMenu("Мария Иванова", "История");
    const dialog = await screen.findByRole("dialog");

    const row = (await within(dialog).findByText("Активен")).closest("tr")!;
    expect(within(row).getByText("да")).toBeInTheDocument();
    expect(within(row).getByText("не")).toBeInTheDocument();
    expect(within(dialog).getByText(/Система/)).toBeInTheDocument();
  });
});

describe("user form", () => {
  it("creates a user with a generated password and shows backend errors on the field", async () => {
    let taken = true;
    const requests = mockApi({
      [ME]: () => admin(),
      "GET /api/v1/users/": () => page([]),
      "GET /api/v1/users/assignable-roles/": () => json([reception]),
      "POST /api/v1/users/": () =>
        taken ? apiError("validation_error", 400, { email: ["Вече се използва."] }) : json(maria, 201),
    });
    renderApp("/users");
    await userEvent.click(await screen.findByRole("button", { name: "Нов потребител" }));
    const dialog = within(await screen.findByRole("dialog"));

    await userEvent.type(dialog.getByRole("textbox", { name: /^Име( \*)?$/ }), "Мария");
    await userEvent.type(dialog.getByRole("textbox", { name: /^Фамилия/ }), "Иванова");
    await userEvent.type(dialog.getByRole("textbox", { name: /^Имейл/ }), "maria@example.com");
    await userEvent.click(dialog.getByRole("combobox", { name: "Роли" }));
    await userEvent.click(await screen.findByRole("option", { name: "Рецепция" }));
    await userEvent.click(dialog.getByRole("button", { name: "Генерирай" }));
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));

    expect(await dialog.findByText("Вече се използва.")).toBeInTheDocument();
    taken = false;
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    const body = requests.filter((r) => r.method === "POST").at(-1)?.body as Record<string, unknown>;
    expect(body).toMatchObject({ first_name: "Мария", role_ids: [reception.id], is_active: true });
    expect(body.password).toMatch(/^(\w{4}-){3}\w{4}$/);
  });

  it("does not offer own roles and status for editing", async () => {
    const me = makeUser();
    const requests = mockApi({
      [ME]: () => admin(),
      "GET /api/v1/users/": () => page([makeRecord({ id: me.id })]),
      [`PATCH /api/v1/users/${me.id}/`]: () => json(maria),
    });
    renderApp("/users");
    await userEvent.click(await screen.findByRole("button", { name: "Редактирай Мария Иванова" }));
    const dialog = within(await screen.findByRole("dialog"));

    expect(dialog.queryByLabelText("Активен")).not.toBeInTheDocument();
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));
    expect(await screen.findByText("Записано.")).toBeInTheDocument();

    const body = requests.find((r) => r.method === "PATCH")?.body;
    expect(body).not.toHaveProperty("role_ids");
    expect(body).not.toHaveProperty("is_active");
  });

  it("generates different passwords", () => {
    expect(generatePassword()).not.toBe(generatePassword());
  });
});

describe("role form", () => {
  it("links manage with view and disables rights the user does not have", async () => {
    const role: Role = { ...reception, description: "", permissions: [], user_count: 0, is_deleted: false };
    const requests = mockApi({
      [ME]: () => admin(ALL.filter((code) => code !== "audit.view")),
      "GET /api/v1/roles/": () => page([role]),
      "GET /api/v1/roles/permissions/": () =>
        json([
          { module: "users", permissions: ["users.view", "users.manage"] },
          { module: "audit", permissions: ["audit.view"] },
        ]),
      [`PATCH /api/v1/roles/${role.id}/`]: () => json(role),
    });
    renderApp("/roles");
    await userEvent.click(await screen.findByRole("button", { name: "Редактирай Рецепция" }));
    const dialog = within(await screen.findByRole("dialog"));
    const view = await dialog.findByRole("checkbox", { name: "Потребители: преглед" });
    const manage = dialog.getByRole("checkbox", { name: "Потребители: управление" });

    expect(dialog.getByRole("checkbox", { name: "Журнал: преглед" })).toBeDisabled();
    await userEvent.click(manage);
    expect(view).toBeChecked();
    await userEvent.click(view);
    expect(manage).not.toBeChecked();
    await userEvent.click(manage);
    await userEvent.click(dialog.getByRole("button", { name: "Запази" }));

    await waitFor(() =>
      expect(requests.find((r) => r.method === "PATCH")?.body).toMatchObject({
        permissions: ["users.manage", "users.view"],
      }),
    );
  });
});

describe("audit log", () => {
  it("translates events and filters by type", async () => {
    const requests = mockApi({
      [ME]: () => admin(),
      "GET /api/v1/audit-events/": () =>
        page([
          {
            id: 1,
            occurred_at: "2026-12-01T10:00:00Z",
            event_type: "users.roles_changed",
            success: true,
            actor_email: "ivan@example.com",
            target_type: "accounts.user",
            target_id: "2",
            ip_address: "127.0.0.1",
            user_agent: "",
            data: { user: "maria@example.com", added: ["Рецепция"], removed: [] },
          },
        ]),
    });
    renderApp("/audit");

    const table = within(await screen.findByRole("table"));
    expect(await table.findByText("Променени роли на потребител")).toBeInTheDocument();
    expect(table.getByText(/Рецепция/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("combobox", { name: "Събитие" }));
    await userEvent.click(await screen.findByRole("option", { name: "Неуспешен вход" }));
    await waitFor(() => expect(requests.at(-1)?.query).toMatchObject({ event_type: "auth.login_failed" }));
  });
});
