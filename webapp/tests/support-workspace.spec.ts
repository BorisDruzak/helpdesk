import { expect, type Page, test } from "playwright/test";
import { endpointContext, endpointDeviceId, registryContext } from "./fixtures/endpoint-context";
import type { EndpointDiagnosticSessionV1 } from "../src/features/endpoint-tools/endpoint-module-types.generated";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.route("**/api/web/notifications/unread_count", route => route.fulfill({ json: { status: "ok", unread_count: 0 } }));
});

async function loginSupport(page: Page) {
  await page.goto("/app/support");

  await expect(page).toHaveURL(/\/app\/login/);
  await expect(page.getByRole("heading", { name: "Вход в систему" })).toBeVisible();

  await page.getByLabel("Логин").fill("support");
  await page.getByLabel("Пароль", { exact: true }).fill("secret");
  await page.getByRole("button", { name: "Войти" }).click();
}

for (const viewport of [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }]) {
  test(`operator sees Endpoint session observations and unknown on provider outage at ${viewport.width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
    page.on("response", response => {
      if (response.status() >= 400) errors.push(`${response.status()} ${new URL(response.url()).pathname}`);
    });
    await page.addInitScript(() => localStorage.setItem("helpdesk-notification-intro-v1:support", "1"));
    let healthy = true;
    const observed = "2026-12-04T10:00:00Z";
    const earlier = "2026-12-04T09:30:00Z";
    const diagnostic: EndpointDiagnosticSessionV1 = {
      device_id: endpointDeviceId, observed_at: observed,
      service_presence: { device_id: endpointDeviceId, observed_at: observed, last_seen_at: observed,
        state: "current", agent_version: "3.2.298", effective_capabilities: ["network.service_path"] },
      interactive: { state: "absent", observed_at: observed },
      browsers: [
        { browser_family: "chrome", state: "active", observed_at: observed, extension_seen_at: observed },
        { browser_family: "yandex", state: "unknown", observed_at: earlier, extension_seen_at: earlier, reason: "stale" },
      ],
    };
    await page.route("**/api/web/support/tickets/ticket-1/workspace*", async route => {
      const response = await route.fetch();
      const payload = await response.json();
      payload.data.inventory_context = healthy
        ? { status: "available", error_code: null, context: endpointContext, registry: registryContext, diagnostic_session: diagnostic }
        : { status: "unavailable", error_code: "unavailable", context: null, registry: null, diagnostic_session: null };
      await route.fulfill({ response, json: payload });
    });
    await loginSupport(page);
    await page.goto("/app/tickets/ticket-1");
    const panel = page.getByRole("heading", { name: "Устройство и агент", exact: true }).locator("..");
    await expect(page.getByRole("button", { name: "Взять в работу", exact: true })).toBeInViewport();
    await expect(panel).toBeVisible();
    await expect(panel.getByText("Windows fixture", { exact: true })).toBeVisible();
    await expect(panel.getByRole("link", { name: "Открыть Endpoint Console", exact: true })).toHaveAttribute("href", "https://endpoint.sosnadmin.local/admin");
    await expect(panel.getByText(/Подключён · Gateway/)).toBeVisible();
    await expect(panel.getByText("3.2.298", { exact: true })).toBeVisible();
    await panel.getByText("Доступно 1", { exact: true }).click();
    await expect(panel.getByText("network.service_path", { exact: true })).toBeVisible();
    await expect(panel.getByText(/Сеанс отсутствует · session_v1/)).toBeVisible();
    await expect(panel.getByText(/Активен · Browser Sensor/)).toBeVisible();
    await expect(panel.getByText(/Неизвестно · Browser Sensor.*Данные устарели/)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(2);
    await page.screenshot({ path: testInfo.outputPath("operator-endpoint-session.png"), fullPage: true });
    healthy = false;
    await page.reload();
    await expect(panel.getByText("Контекст устройства временно недоступен", { exact: true })).toBeVisible();
    await expect(panel.getByText("Неизвестно", { exact: true })).toHaveCount(2);
    await expect(panel.getByText(/Подключён · Gateway/)).toHaveCount(0);
    await expect(panel.getByText("3.2.298", { exact: true })).toHaveCount(0);
    await page.screenshot({ path: testInfo.outputPath("operator-endpoint-unknown.png"), fullPage: true });
    expect(errors).toEqual([]);
  });
}

test("operator sees unavailable reads instead of an empty healthy workspace", async ({ page }, testInfo) => {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  const unexpectedResponses: string[] = [];
  const expectedFailures: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("console", (message) => { if (message.type() === "error") consoleErrors.push(message.text()); });
  page.on("response", (response) => {
    if (response.status() < 400) return;
    const path = new URL(response.url()).pathname;
    const evidence = `${response.status()} ${path}`;
    if (response.status() === 503 && ["/api/web/support/command-center", "/api/web/support/workspace/summary"].includes(path)) {
      expectedFailures.push(evidence);
    } else unexpectedResponses.push(evidence);
  });
  // The shared fixture has no notification endpoint; keep this unrelated read healthy.
  await page.route("**/api/web/notifications/unread_count", (request) => request.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({ status: "ok", unread_count: 0 }),
  }));
  for (const route of ["**/api/web/support/command-center*", "**/api/web/support/workspace/summary*"]) {
    await page.route(route, (request) => request.fulfill({
      status: 503, contentType: "application/json",
      body: JSON.stringify({ status: "error", error: "Сервис временно недоступен", error_code: "DB_UNAVAILABLE" }),
    }));
  }

  await loginSupport(page);
  await page.goto("/app/support/advanced");
  await expect(page).toHaveURL(/\/app\/tickets\?view=actions$/);
  await expect(page.getByRole("alert")).toContainText("Не удалось загрузить действия");
  await expect(page.getByText("Нет срочных действий")).toBeHidden();
  await expect(page.getByText("Нет задач после фильтра")).toBeHidden();
  await expect(page.getByText("0 в summary")).toHaveCount(0);
  await expect(page.getByText("0 SLA risk")).toHaveCount(0);
  expect(pageErrors).toEqual([]);
  expect(unexpectedResponses).toEqual([]);
  expect(expectedFailures).toContain("503 /api/web/support/command-center");
  // The integrated view no longer issues a separate workspace-summary read.
  expect(consoleErrors.filter((message) => !message.includes("503"))).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("support-read-unavailable.png"), fullPage: true });
  await testInfo.attach("read-degradation-evidence", {
    body: JSON.stringify({ pageErrors, consoleErrors, unexpectedResponses, expectedFailures }), contentType: "application/json",
  });
});

test("оператор открывает tickets workspace через новый shell", async ({ page }) => {
  await loginSupport(page);

  await expect(page).toHaveURL(/\/app\/tickets$/);
  await expect(page.getByRole("heading", { name: "Тикеты" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Навигация поддержки" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Очередь обращений" })).toBeVisible();
  await expect(page.getByRole("row", { name: /T-200001/ })).toBeVisible();

  await page.getByRole("button", { name: /T-200001/ }).click();

  await expect(page).toHaveURL(/\/app\/tickets\/ticket-1$/);
  await expect(page.getByRole("heading", { name: "Ошибка синхронизации профиля" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Диалог", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Взять в работу", exact: true })).toBeVisible();
  await expect(page.getByTestId("support-command-strip")).toHaveCount(0);

  await page.locator("summary").filter({ hasText: "Действия" }).click();
  await page.getByRole("button", { name: "Диагностика", exact: true }).click();
  await expect(page.getByText("Диагностика синхронизации профиля")).toBeVisible();
  await expect(page.getByText("Право: запуск безопасных инструментов")).toBeVisible();
});

test("оператор видит безопасное состояние диагностики Endpoint Platform", async ({ page }, testInfo) => {
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("response", (response) => {
    if (response.status() >= 400) failedRequests.push(
      [response.status(), response.request().method(), new URL(response.url()).pathname].join(" "),
    );
  });

  await loginSupport(page);
  await page.goto("/app/tickets/ticket-1?advanced=1");
  await expect(page.getByText(/T-200001 Ошибка синхронизации/)).toBeVisible();
  await page.getByRole("button", { name: "Инструменты", exact: true }).click();
  await page.getByRole("tab", { name: "Диагностика", exact: true }).click();

  await expect(page.getByText("Endpoint Platform", { exact: true })).toBeVisible();
  await expect(page.getByText("Поставлено в очередь Endpoint")).toBeVisible();
  await expect(page.getByText("Операция поставлена в очередь и будет доставлена при подключении агента.")).toBeVisible();
  await expect(page.getByText("Для обращения не определено устройство Endpoint Platform.")).toBeVisible();
  expect(failedRequests).toEqual([]);
  expect(consoleErrors).toEqual([]);

  await page.setViewportSize({ width: 1366, height: 900 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(2);
  await page.screenshot({ path: testInfo.outputPath("endpoint-diagnostics-1366.png"), fullPage: true });

  await page.setViewportSize({ width: 1920, height: 1080 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(2);
  await page.screenshot({ path: testInfo.outputPath("endpoint-diagnostics-1920.png"), fullPage: true });
});

for (const width of [1366, 1440, 1920]) {
  test(`tickets workspace сохраняет читаемость на ${width}px в dark/light`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await loginSupport(page);

    await page.goto("/app/tickets/ticket-1?advanced=1");
    await expect(page.getByText(/T-200001 Ошибка синхронизации/)).toBeVisible();
    await expect(page.getByText("СЛЕДУЮЩЕЕ ДЕЙСТВИЕ")).toBeVisible();
    if (width < 1460) await page.getByRole("button", { name: "Inspector", exact: true }).click();
    await expect(page.getByRole("button", { name: "Паспорт", exact: true })).toBeVisible();
    const returnToChat = page.getByRole("button", { name: "Вернуться к переписке", exact: true });
    if (await returnToChat.isVisible()) await returnToChat.click();

    const root = page.getByTestId("support-workspace-root");
    await expect(root).toHaveAttribute("data-theme", "light");

    await page.getByRole("button", { name: "Тёмная тема" }).click();
    await expect(root).toHaveAttribute("data-theme", "dark");
    await page.getByRole("button", { name: "Светлая тема" }).click();
    await expect(root).toHaveAttribute("data-theme", "light");
    await expect(page.getByRole("button", { name: "Выполнить действие" })).toBeVisible();

    const horizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(horizontalOverflow).toBeLessThanOrEqual(2);
  });
}
