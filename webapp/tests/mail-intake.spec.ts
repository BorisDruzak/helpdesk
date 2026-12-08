import { expect, test, type Page } from "playwright/test";

const sender = {
  id: "aaaaaaaabbbbbbbbccccccccdddddddd", email: "sender@example.test", state: "pending", target_kind: null, display_name: null,
  person_id: null, organization: null, department: null, updated_at: null, updated_by: null,
};
const success = (data: object) => ({ status: "ok", data });

async function login(page: Page, role: "admin" | "support", path: string) {
  await page.addInitScript(actor => localStorage.setItem("helpdesk-notification-intro-v1:" + actor, "1"), role);
  await page.goto("/app/login?next=" + path);
  await page.getByLabel("Логин").fill(role);
  await page.getByLabel("Пароль", { exact: true }).fill("secret");
  await page.getByRole("button", { name: "Войти", exact: true }).click();
}

function browserErrors(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  page.on("response", response => {
    if (response.status() >= 400 && new URL(response.url()).pathname.startsWith("/api/web/")) {
      errors.push(response.status() + " " + new URL(response.url()).pathname);
    }
  });
  return errors;
}

test.beforeEach(async ({ page }) => {
  await page.route("**/api/web/notifications/unread_count", route =>
    route.fulfill({ json: { status: "ok", unread_count: 0 } }));
  await page.route("**/api/web/problems?ticket_id=*", route => route.fulfill({ json: { status: "ok", items: [] } }));
  await page.route("**/api/web/support/tickets/*/read", route =>
    route.fulfill({ json: { status: "success", data: { last_read_event_id: 0 } } }));
});

for (const viewport of [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }]) {
  test(`administration can see inbox health and edit a sender at ${viewport.width}`, async ({ page }, info) => {
    await page.setViewportSize(viewport);
    const errors = browserErrors(page);
    let contact: object = sender;
    const shared = { ...sender, id: "eeeeeeeeffffffff1111111122222222", email: "team@example.test",
      state: "mapped", target_kind: "organization", organization: "Команда подрядчика" };
    await page.route("**/api/web/admin/mail-intake", route => route.fulfill({ json: success({
      enabled: true, configured: true, inbox_address: "helpdesk@example.test",
      last_poll_at: "2026-12-08T10:00:00Z", last_success_at: "2026-12-08T10:00:00Z", last_error: null,
    }) }));
    await page.route("**/api/web/admin/mail-intake/contacts?*", route =>
      route.fulfill({ json: success({ contacts: [contact, shared], total: 2 }) }));
    await page.route("**/api/web/admin/mail-intake/contacts/eeeeeeeeffffffff1111111122222222/members", route => {
      if (route.request().method() === "GET") return route.fulfill({ json: success({ logins: [] }) });
      expect(route.request().method()).toBe("PUT");
      expect(route.request().postDataJSON()).toEqual({ logins: ["new account"] });
      return route.fulfill({ json: success({ logins: ["new account"] }) });
    });
    await page.route("**/api/web/admin/mail-intake/contacts/aaaaaaaabbbbbbbbccccccccdddddddd", route => {
      expect(route.request().method()).toBe("PUT");
      expect(route.request().postDataJSON()).toMatchObject({ state: "mapped", target_kind: "external", display_name: "Дежурный подрядчика" });
      contact = { ...sender, ...route.request().postDataJSON() };
      return route.fulfill({ json: success({ contact }) });
    });

    await login(page, "admin", "/app/admin/settings/integrations/mail");
    await expect(page.getByText("Проверка ящика прошла")).toBeInViewport();
    const edit = page.getByRole("button", { name: "Настроить контакт sender@example.test" });
    await expect(edit).toBeInViewport();
    await edit.click();
    const form = page.getByRole("form", { name: "Настройка почтового контакта" });
    await form.getByLabel("Состояние").selectOption("mapped");
    await form.getByLabel("Тип контакта").selectOption("external");
    await form.getByLabel("Отображаемое имя").fill("Дежурный подрядчика");
    await form.getByRole("button", { name: "Сохранить контакт" }).click();
    await expect(page.getByText("Контакт сохранён.")).toBeVisible();
    await expect(page.getByText("Дежурный подрядчика")).toBeVisible();
    await page.getByRole("button", { name: "Доступ к истории team@example.test" }).click();
    const members = page.getByRole("region", { name: "Доступ к истории почтовых обращений" });
    await members.getByLabel("Логин учётной записи").fill(" New Account ");
    await members.getByRole("button", { name: "Добавить в список" }).click();
    await members.getByRole("button", { name: "Сохранить доступ" }).click();
    await expect(members.getByText("Список доступа сохранён.")).toBeVisible();
    await expect(members.getByText("new account")).toBeVisible();
    await members.getByRole("button", { name: "Закрыть" }).click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
    expect(errors).toEqual([]);
    await page.screenshot({ path: info.outputPath(`mail-admin-${viewport.width}.png`), fullPage: true });
  });

  test(`the operator filters and classifies an email ticket at ${viewport.width}`, async ({ page }, info) => {
    await page.setViewportSize(viewport);
    const errors = browserErrors(page);
    let offering: string | null = null;
    let contact: object = sender;
    let canEditContact = true;
    await page.route(/\/api\/web\/session\/(login|me)$/, async route => {
      const response = await route.fetch();
      const payload = await response.json();
      if (payload.data?.actor_role === "support") payload.data.permissions.push("ticket.queue.change");
      await route.fulfill({ response, json: payload });
    });
    await page.route("**/api/web/support/queue?*", async route => {
      const response = await route.fetch();
      const payload = await response.json();
      const search = new URL(route.request().url()).searchParams;
      payload.data.tickets = payload.data.tickets.map((row: { ticket_id: string }) =>
        row.ticket_id === "ticket-1" ? { ...row, source: "email", requires_triage: !offering } : row);
      if (search.get("source") === "email") {
        expect(search.get("requires_triage")).toBe("true");
        payload.data.tickets = payload.data.tickets.filter((row: { requires_triage?: boolean }) => row.requires_triage);
        payload.data.summary.visible_count = payload.data.tickets.length;
      }
      await route.fulfill({ response, json: payload });
    });
    await page.route("**/api/web/support/tickets/ticket-1/workspace", async route => {
      const response = await route.fetch();
      const payload = await response.json();
      Object.assign(payload.data.detail.ticket, {
        source: "email", requires_triage: !offering,
        mail_classification: offering ? { service_label: "Печать", offering_label: "Не печатает" } : null,
      });
      await route.fulfill({ response, json: payload });
    });
    await page.route("**/api/web/support/tickets/ticket-1/mail-contact", route => {
      if (route.request().method() === "PUT") {
        expect(route.request().postDataJSON()).toMatchObject({
          state: "mapped", target_kind: "external", display_name: "Внешний отправитель",
        });
        contact = { ...sender, ...route.request().postDataJSON() };
        canEditContact = false;
      }
      return route.fulfill({ json: success({ contact, requires_triage: !offering, sender_authenticated: false,
        can_edit_contact: canEditContact, can_manage_contact_state: false }) });
    });
    await page.route("**/api/web/support/tickets/ticket-1/mail-classification", route => {
      if (route.request().method() === "PUT") {
        expect(route.request().postDataJSON()).toEqual({ offering_id: "print" });
        offering = "print";
      }
      return route.fulfill({ json: success({ offering_id: offering, offerings: [{ offering_id: "print", label: "Не печатает", service_label: "Печать" }] }) });
    });

    await login(page, "support", "/app/tickets");
    await expect(page.getByRole("heading", { name: "Очередь обращений", exact: true })).toBeVisible();
    const filtered = page.waitForResponse(response => {
      const search = new URL(response.url()).searchParams;
      return search.get("source") === "email" && search.get("requires_triage") === "true";
    });
    await page.getByRole("combobox", { name: "Источник обращения" }).selectOption("triage");
    await filtered;
    const row = page.getByRole("row", { name: /T-200001/ });
    await expect(row.getByText("Требует разбора")).toBeVisible();
    await row.getByRole("button", { name: "T-200001" }).click();
    const mail = page.getByRole("region", { name: "Почтовое обращение" });
    await expect(mail.getByText("Подлинность отправителя не подтверждена")).toBeVisible();
    await mail.getByRole("button", { name: "Сопоставить отправителя" }).click();
    const editor = mail.getByRole("form", { name: "Настройка почтового контакта" });
    await expect(editor.getByLabel("Состояние", { exact: true })).toHaveCount(0);
    await expect(editor.getByText("Сопоставлен", { exact: true })).toBeVisible();
    await editor.getByLabel("Тип контакта").selectOption("external");
    await editor.getByLabel("Отображаемое имя").fill("Внешний отправитель");
    await editor.getByRole("button", { name: "Сохранить контакт" }).click();
    await expect(mail.getByText("Контакт сохранён.")).toBeVisible();
    await expect(mail.getByRole("button", { name: "Изменить почтовый контакт" })).toHaveCount(0);
    const classify = mail.getByRole("button", { name: "Классифицировать обращение" });
    await expect(classify).toBeInViewport();
    await classify.click();
    await mail.getByLabel("Вариант услуги").selectOption("print");
    await mail.getByRole("button", { name: "Сохранить классификацию" }).click();
    await expect(mail.getByText("Классификация сохранена.")).toBeVisible();
    await expect(mail.getByText("Требует разбора")).toHaveCount(0);
    const context = page.getByRole("region", { name: "Контекст обращения" });
    await expect(context.getByRole("heading", { name: "Печать" })).toBeVisible();
    await expect(context.getByText("Не печатает")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
    expect(errors).toEqual([]);
    await page.screenshot({ path: info.outputPath(`mail-support-${viewport.width}.png`), fullPage: true });
  });
}
