import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { catalogFixture, registryFixture, summaryFixture } from "../../features/users/users-fixtures";
import { AdminUsersPage } from "./users-page";

const json = (data: unknown) => new Response(JSON.stringify({ status: "success", data }), { headers: { "Content-Type": "application/json" } });

function setup(initialPath = "/app/admin/users") {
  const registry = structuredClone(registryFixture);
  registry.ui_users = [{ ...registry.ui_users![0], user_login: "marina", linked_person_id: "person-marina", linked_person_name: "Марина Заваруха" }];
  let account = { user_login: "marina", actor_role: "user", is_active: true, queue_ids: [7], group_ids: [] };
  const writes: Array<Record<string, unknown>> = [];
  const resetWrites: Array<Record<string, unknown>> = [];
  const resetRequest = { request_id: "reset-1", login: "marina@example.test", person_id: "person-marina", target_login: "marina", status: "pending" };
  const unmatched = { request_id: "manual-reset", login: "unregistered@example.test", manual_match_allowed: true, status: "pending" };
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/password-reset-requests?status=pending") || url.endsWith("/password-reset-requests?status=pending&request_id=manual-reset")) {
      return json({ items: resetWrites.length ? [] : [unmatched] });
    }
    if (url.endsWith("/password-reset-requests/manual-reset/complete")) {
      resetWrites.push(JSON.parse(String(init?.body)));
      return json({ ...unmatched, status: "completed" });
    }
    if (url.endsWith("/password-reset-requests/reset-1/complete")) {
      resetWrites.push(JSON.parse(String(init?.body)));
      return json({ ...resetRequest, status: "completed" });
    }
    if (url === "/api/web/admin/registry/password-reset-requests?status=pending&person_id=person-marina") {
      return json({ items: resetWrites.length ? [] : [
        { ...resetRequest, request_id: "reset-2", target_login: "marina-other-account" },
        { ...resetRequest, request_id: "reset-3", person_id: "other", target_login: "other" },
        resetRequest,
      ] });
    }
    if (url.endsWith("/ui-users/marina/disable") && init?.method === "POST") {
      account = { ...account, is_active: false };
      registry.ui_users![0].is_active = false;
      return json({ updated: true });
    }
    if (url.endsWith("/account") && init?.method === "PUT") {
      writes.push(JSON.parse(String(init.body)));
      return json({ account });
    }
    if (url.endsWith("/registry")) return json(registry);
    if (url.endsWith("/catalog")) return json(catalogFixture);
    if (url.endsWith("/summary")) return json({ ...summaryFixture, users: [{ ...summaryFixture.users[0], user_login: "marina", is_active: account.is_active }] });
    if (url.endsWith("/account")) return json({ accounts: [account] });
    if (url.includes("/effective?")) return json({ actor_id: "marina", actor_role: "user", role_label: "Сотрудник", permissions: [], workspaces: [], groups: [], queues: [], sources: {} });
    throw new Error(`Unexpected request: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false, staleTime: Infinity } } });
  const invalidations = vi.spyOn(client, "invalidateQueries");
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[initialPath]}><AdminUsersPage /></MemoryRouter></QueryClientProvider>);
  return { writes, resetWrites, invalidations };
}

afterEach(() => vi.unstubAllGlobals());

describe("Users and advanced Registry operations", () => {
  it("offers individual operations and password recovery inside the selected card", async () => {
    setup();
    const card = await screen.findByRole("article", { name: "Карточка пользователя" });
    const person = within(card);
    fireEvent.click(person.getByRole("button", { name: "Операции с карточкой" }));
    expect(await person.findByRole("button", { name: "Отключить вход marina" })).toBeVisible();
    expect(person.queryByText("Массовое назначение подразделения")).not.toBeInTheDocument();
    expect(person.getByRole("button", { name: "Смена пароля" })).toBeVisible();
  });

  it("completes an email request for the card's login and confirms closure", async () => {
    const { resetWrites } = setup();
    fireEvent.click(await screen.findByRole("button", { name: "Учётная запись" }));
    fireEvent.click(screen.getByRole("button", { name: "Сменить пароль" }));
    expect(await screen.findByText("Логин для входа — marina")).toBeVisible();
    expect(screen.queryByLabelText("Выберите заявку")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Новый пароль"), { target: { value: "Only-Test-Password_839!" } });
    fireEvent.change(screen.getByLabelText("Причина"), { target: { value: "Проверено по телефону" } });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить пароль" }));
    expect(await screen.findByText("Пароль для marina изменён. Заявка закрыта.")).toBeVisible();
    expect(resetWrites).toEqual([{ password: "Only-Test-Password_839!", reason: "Проверено по телефону", target_login: "marina", person_id: "person-marina" }]);
  });

  it("lets an admin resolve an unrecognized email after choosing a profile and confirming its login", async () => {
    const { resetWrites } = setup("/app/admin/users?tab=settings&operation_tab=password_reset");
    fireEvent.click(await screen.findByRole("link", { name: "Выбрать пользователя" }));
    expect(await screen.findByRole("heading", { name: "Выбор карточки для смены пароля" })).toBeVisible();
    expect(screen.queryByLabelText("Новый пароль")).not.toBeInTheDocument();

    const list = within(screen.getByRole("complementary", { name: "Список пользователей" }));
    fireEvent.click(list.getByRole("button", { name: /Марина Заваруха/ }));
    const card = within(await screen.findByRole("article", { name: "Карточка пользователя" }));
    const choice = await card.findByLabelText("Логин для смены пароля");
    expect(card.queryByLabelText("Новый пароль")).not.toBeInTheDocument();
    fireEvent.change(choice, { target: { value: "marina" } });
    fireEvent.change(card.getByLabelText("Новый пароль"), { target: { value: "Only-Test-Password_839!" } });
    fireEvent.change(card.getByLabelText("Причина"), { target: { value: "Личность подтверждена" } });
    fireEvent.click(card.getByRole("button", { name: "Сохранить пароль" }));

    expect(await card.findByText("Пароль для marina изменён. Заявка закрыта.")).toBeVisible();
    expect(resetWrites).toEqual([{ password: "Only-Test-Password_839!", reason: "Личность подтверждена", target_login: "marina", person_id: "person-marina", manual_match: true }]);
  });

  it("refreshes account and access caches after disabling a login and uses the disabled state on the next save", async () => {
    const { writes, invalidations } = setup();
    fireEvent.click(await screen.findByRole("button", { name: "Учётная запись" }));
    expect(screen.getByLabelText("Учётная запись активна")).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Операции с карточкой" }));
    fireEvent.click(await screen.findByRole("button", { name: "Отключить вход marina" }));
    fireEvent.change(screen.getByLabelText("Причина"), { target: { value: "Временное отключение" } });
    fireEvent.click(screen.getByRole("button", { name: "Применить" }));
    await waitFor(() => {
      for (const key of ["admin-user-accounts", "admin-access-summary", "admin-access-effective", "admin-access-audit"]) {
        expect(invalidations).toHaveBeenCalledWith({ queryKey: [key] });
      }
    });
    fireEvent.click(screen.getByRole("button", { name: "Учётная запись" }));
    await waitFor(() => expect(screen.getByLabelText("Учётная запись активна")).not.toBeChecked());
    fireEvent.change(screen.getByLabelText("Причина изменения"), { target: { value: "Подтверждение состояния" } });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить доступ" }));
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0].is_active).toBe(false);
  });

  it("preserves an edited card across advanced operations but blocks stale access until the administrator reloads it", async () => {
    const { writes, invalidations } = setup();
    fireEvent.click(await screen.findByRole("button", { name: "Учётная запись" }));
    fireEvent.change(screen.getByLabelText("Роль"), { target: { value: "support" } });
    fireEvent.change(screen.getByLabelText("Причина изменения"), { target: { value: "Назначение поддержки" } });
    fireEvent.click(screen.getByRole("button", { name: "Операции с карточкой" }));
    fireEvent.click(await screen.findByRole("button", { name: "Отключить вход marina" }));
    fireEvent.click(screen.getByRole("button", { name: "Применить" }));
    await waitFor(() => expect(invalidations).toHaveBeenCalledWith({ queryKey: ["admin-user-accounts"] }));
    fireEvent.click(screen.getByRole("button", { name: "Учётная запись" }));
    expect(screen.getByLabelText("Роль")).toHaveValue("support");
    expect(screen.getByLabelText("Причина изменения")).toHaveValue("Назначение поддержки");
    await waitFor(() => expect(screen.getByRole("button", { name: "Сохранить доступ" })).toBeDisabled());
    expect(writes).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Отменить черновик и загрузить актуальные данные" }));
    expect(screen.getByLabelText("Роль")).toHaveValue("user");
    expect(screen.getByLabelText("Учётная запись активна")).not.toBeChecked();
  });
});
