import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { AdminMailIntegrationPage } from "./integrations-page";

const contact = {
  id: "aaaaaaaabbbbbbbbccccccccdddddddd", email: "sender@example.test", state: "pending", target_kind: null,
  display_name: null, person_id: null, organization: null, department: null,
  updated_at: null, updated_by: null,
};

function mountPage() {
  render(<QueryClientProvider client={new QueryClient()}>
    <AdminMailIntegrationPage />
  </QueryClientProvider>);
}

function success(data: object, status = "ok") {
  return Response.json({ status, data });
}

afterEach(() => vi.unstubAllGlobals());

it("shows incoming mail status and saves an organization mapping from the sender search", async () => {
  let mapped = false;
  const request = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/web/session/capabilities") {
      return success({ self_registration_enabled: false, mail_recovery_enabled: false }, "success");
    }
    if (url.pathname === "/api/web/admin/mail-intake") {
      return success({
        enabled: true, configured: true, inbox_address: "helpdesk@example.test",
        last_poll_at: "2026-12-08T10:00:00Z", last_success_at: "2026-12-08T10:00:00Z", last_error: null,
      });
    }
    const savedContact = { ...contact, state: "mapped", target_kind: "organization", organization: "Подрядчик" };
    if (url.pathname === "/api/web/admin/mail-intake/contacts") {
      return success({ contacts: url.searchParams.get("q") === "sender" ? [mapped ? savedContact : contact] : [], total: url.searchParams.get("q") === "sender" ? 1 : 0 });
    }
    if (url.pathname === "/api/web/admin/mail-intake/contacts/aaaaaaaabbbbbbbbccccccccdddddddd" && init?.method === "PUT") {
      expect(JSON.parse(String(init.body))).toEqual({
        state: "mapped", target_kind: "organization", display_name: null,
        person_id: null, organization: "Подрядчик", department: null,
      });
      mapped = true;
      return success({ contact: savedContact });
    }
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal("fetch", request);
  mountPage();

  expect(await screen.findByText("helpdesk@example.test")).toBeVisible();
  expect(screen.getByText("Проверка ящика прошла")).toBeVisible();
  fireEvent.change(screen.getByRole("searchbox", { name: "Поиск почтовых контактов" }), { target: { value: "sender" } });
  fireEvent.click(await screen.findByRole("button", { name: "Настроить контакт sender@example.test" }));
  const editor = screen.getByRole("form", { name: "Настройка почтового контакта" });
  fireEvent.change(within(editor).getByLabelText("Состояние"), { target: { value: "mapped" } });
  fireEvent.change(within(editor).getByLabelText("Тип контакта"), { target: { value: "organization" } });
  fireEvent.change(within(editor).getByLabelText("Организация"), { target: { value: "  Подрядчик  " } });
  fireEvent.click(within(editor).getByRole("button", { name: "Сохранить контакт" }));
  expect(await screen.findByText("Контакт сохранён.")).toBeVisible();
  expect(await screen.findByText("Подрядчик")).toBeVisible();
});

it("keeps the existing mail recovery settings visible when inbound administration is forbidden", async () => {
  vi.stubGlobal("fetch", async (input: RequestInfo | URL) => String(input).endsWith("/session/capabilities")
    ? success({ self_registration_enabled: false, mail_recovery_enabled: false }, "success")
    : Response.json({ status: "error", error: "forbidden" }, { status: 403 }));
  mountPage();
  expect(await screen.findByText("Почтовое восстановление отключено")).toBeVisible();
  expect(await screen.findByText("Доступ к приёму обращений по почте ограничен.")).toBeVisible();
  expect(screen.queryByRole("searchbox", { name: "Поиск почтовых контактов" })).not.toBeInTheDocument();
});

it("manages explicit shared history membership without changing the contact mapping", async () => {
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const { pathname } = new URL(String(input), "http://localhost");
    if (pathname === "/api/web/session/capabilities") {
      return success({ self_registration_enabled: false, mail_recovery_enabled: false }, "success");
    }
    if (pathname === "/api/web/admin/mail-intake") {
      return success({ enabled: false, configured: false, inbox_address: null, last_poll_at: null, last_success_at: null, last_error: null });
    }
    if (pathname === "/api/web/admin/mail-intake/contacts") {
      return success({ contacts: [{ ...contact, state: "mapped", target_kind: "organization", organization: "Подрядчик" }], total: 1 });
    }
    if (pathname === "/api/web/admin/mail-intake/contacts/aaaaaaaabbbbbbbbccccccccdddddddd/members") {
      if (init?.method === "PUT") {
        expect(JSON.parse(String(init.body))).toEqual({ logins: ["new account"] });
        return success({ logins: ["new account"] });
      }
      return success({ logins: ["existing.account"] });
    }
    return new Response(null, { status: 404 });
  });
  mountPage();

  fireEvent.click(await screen.findByRole("button", { name: "Доступ к истории sender@example.test" }));
  const members = screen.getByRole("region", { name: "Доступ к истории почтовых обращений" });
  fireEvent.click(await within(members).findByRole("button", { name: "Убрать доступ existing.account" }));
  fireEvent.change(within(members).getByLabelText("Логин учётной записи"), { target: { value: "  New Account " } });
  fireEvent.click(within(members).getByRole("button", { name: "Добавить в список" }));
  fireEvent.click(within(members).getByRole("button", { name: "Сохранить доступ" }));
  expect(await within(members).findByText("Список доступа сохранён.")).toBeVisible();
  expect(within(members).getByText("new account")).toBeVisible();
  expect(within(members).queryByText("existing.account")).not.toBeInTheDocument();
});
