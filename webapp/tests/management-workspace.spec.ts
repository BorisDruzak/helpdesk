import { expect, test, type Page } from "playwright/test";
import type { ScenarioDraftDefinition } from "../src/features/request-template-studio/scenario-contract";

const studioPath = "/app/admin/request-template-studio";
const manager = {
  user_login: "team-lead",
  actor_role: "manager",
  auth_type: "ui_token",
  default_workspace: "support",
  available_workspaces: ["support"],
  permissions: [
    "workspace.support.view", "service.catalog.author", "reports.view", "ticket.queue.view", "ticket.detail.view",
    "settings.view", "settings.manage_queues", "settings.manage_routing", "ticket.status.change", "ticket.assign", "ticket.queue.change",
    "ticket.comment.public", "ticket.comment.internal",
  ],
};

async function managerFixture(page: Page) {
  // The shared fixture supplies the ordinary support payloads from the real routes.
  // Override the browser session to run the candidate UI as a manager.
  const login = await page.request.post("/api/web/session/login", { data: { login: "support", password: "secret" } });
  expect(login.ok()).toBe(true);
  await page.route("**/api/web/session/me", route => route.fulfill({ json: { status: "success", data: manager } }));
  await page.route("**/api/web/notifications/unread_count", route => route.fulfill({ json: { status: "ok", unread_count: 0 } }));
  await page.addInitScript(() => localStorage.setItem("helpdesk-notification-intro-v1:team-lead", "1"));
}

test("manager uses the normal support ticket UI and keeps a legacy deep link", async ({ page }, info) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await managerFixture(page);
  const disallowed: string[] = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/api/web/management") || path.startsWith("/api/web/support/command-center") || path.endsWith("/read")) disallowed.push(path);
  });

  await page.goto("/app");
  await expect(page).toHaveURL("/app/tickets");
  await expect(page.getByRole("heading", { name: "Очередь обращений" })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Навигация поддержки" });
  await expect(nav.getByRole("link", { name: "Услуги" })).toHaveAttribute("href", studioPath);
  await expect(nav.getByRole("link", { name: "Настройки службы" })).toHaveAttribute("href", "/app/admin/settings");
  await expect(nav.getByRole("link", { name: "Отчёты" })).toHaveAttribute("href", "/app/reports");
  await expect(nav.getByRole("link", { name: "Согласования" })).toHaveCount(0);
  await expect(page.getByRole("tab", { name: "Действия" })).toHaveCount(0);
  await page.getByRole("button", { name: "Закрепить панель", exact: true }).click();
  await page.getByRole("button", { name: /T-200001/ }).click();
  await expect(page).toHaveURL("/app/tickets/ticket-1");
  await expect(page.getByRole("heading", { name: "Ошибка синхронизации профиля" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Диалог", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Диагностика", exact: true })).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("manager-shared-ticket-1366.png"), fullPage: true });

  await page.goto("/app/management?ticket=ticket-1");
  await expect(page).toHaveURL("/app/tickets/ticket-1");
  await expect(page.getByRole("heading", { name: "Ошибка синхронизации профиля" })).toBeVisible();
  await page.goto("/app/admin/settings/observer");
  await expect(page).toHaveURL("/app/tickets");
  expect(disallowed).toEqual([]);
});

test("manager creates a scoped draft in the same Studio and opens only authorized service tabs", async ({ page }, info) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await managerFixture(page);
  const writes: ScenarioDraftDefinition[] = [];
  const disallowed: string[] = [];
  let draft: ScenarioDraftDefinition | undefined;
  await page.route("**/api/web/admin/request-studio/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    let data: unknown;
    if (path.endsWith("/catalog")) data = {
      services: [{ code: "workplace", public_title: "Рабочее место", lifecycle_status: "published", visibility: "public" }],
      categories: [], offerings: [], scenarios: [], total: 0, offset: 0, limit: 100,
    };
    else if (path.endsWith("/authoring-options")) data = { policies: {}, request_templates: [] };
    else if (path.endsWith("/services") && method === "POST") {
      const definition: ScenarioDraftDefinition = route.request().postDataJSON().definition;
      writes.push(definition);
      draft = { ...definition, scenario_key: "draft-scoped-1", offering_full_code: "workplace.draft-1", process_binding: { request_template_key: "draft-1" } };
      data = { scenario: { id: "scenario-1", archived: false }, draft: { revision: 1, definition: draft } };
    } else if (path.endsWith("/scenarios/scenario-1/readiness")) data = {
      revision: 1, readiness: { can_publish: false, variants_checked: 0, issues: [] }, diff: [], outcomes: [],
    };
    else {
      disallowed.push(method + " " + path);
      return route.fulfill({ status: 403, json: { status: "error" } });
    }
    await route.fulfill({ json: { status: "success", data } });
  });
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/app/management/services");
  await expect(page).toHaveURL(studioPath);
  await expect(page.getByRole("region", { name: "Каталог услуг" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Создать категорию" })).toHaveCount(0);
  await page.getByRole("button", { name: "Создать услугу", exact: true }).click();
  await page.getByLabel("Название услуги", { exact: true }).fill("Восстановление доступа");
  await expect(page.getByText("Черновик сохранён. Ревизия 1.", { exact: true })).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatchObject({ title: "Восстановление доступа", service_code: "workplace" });
  await expect(page.getByRole("button", { name: "Опубликовать", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Архивировать сценарий", exact: true })).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("manager-studio-draft-1920.png"), fullPage: true });

  await page.goto("/app/admin/settings?section=notifications");
  const settings = page.getByRole("navigation", { name: "Разделы настроек службы" });
  await expect(settings.getByRole("button", { name: "Очереди" })).toHaveAttribute("aria-current", "page");
  await expect(settings.getByRole("button", { name: "Маршрутизация" })).toBeVisible();
  await expect(settings.getByRole("button", { name: "Состояние системы" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Удалить", exact: true })).toHaveCount(0);
  expect(errors).toEqual([]);
  expect(disallowed).toEqual([]);
});
