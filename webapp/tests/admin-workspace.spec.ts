import { expect, test, type Page } from "playwright/test";

import type { AdminDeviceUserBinding } from "../src/features/admin/api";
import { catalogFixture, registryFixture, summaryFixture } from "../src/features/users/users-fixtures";

const statusEndpoint = "**/api/web/admin/tech/status";
const desktopViewports = [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }];

const systemStatus = {
  generated_at: "2026-12-03T08:00:00Z",
  resources: {
    cpu_count: 4, load: [0.5, 0.6, 0.7],
    memory: { used_bytes: 8589934592, total_bytes: 17179869184 },
    disk: { used_bytes: 10737418240, total_bytes: 53687091200 },
  },
  services: { helpdesk: "ok", postgresql: "ok", observer: "degraded" },
};

function binding(device: string, person: string, hostname: string, status = "active"): AdminDeviceUserBinding {
  return {
    binding_id: device, device_id: device, asset_id: null, hostname,
    person_id: person, person_name: null, relationship_type: "primary_user",
    status, confirmed_at: null, confirmed_by_admin: null,
  };
}

async function mockUserBindings(page: Page) {
  const registry = {
    ...registryFixture,
    active_bindings: [
      binding("pc-marina", "person-marina", "Компьютер Марины"),
      binding("pc-ivan", "person-ivan", "Компьютер Ивана"),
      binding("pc-revoked", "person-marina", "Старый компьютер", "revoked"),
    ],
  };
  await page.route("**/api/web/admin/registry", route => route.fulfill({ json: { status: "success", data: registry } }));
  await page.route("**/api/web/admin/access/catalog", route => route.fulfill({ json: { status: "success", data: catalogFixture } }));
  await page.route("**/api/web/admin/access/summary", route => route.fulfill({ json: { status: "success", data: summaryFixture } }));
  await page.route("**/api/web/admin/users/*/account", route => route.fulfill({ json: { status: "success", data: { accounts: [] } } }));
}

test.beforeEach(async ({ page }) => {
  // Notification onboarding has its own scenarios.
  await page.addInitScript(() => localStorage.setItem("helpdesk-notification-intro-v1:admin", "1"));
  await page.route("**/api/web/notifications/unread_count", route => route.fulfill({
    json: { status: "ok", unread_count: 0 },
  }));
  await page.route(statusEndpoint, route => route.fulfill({ json: systemStatus }));
});

async function loginAsAdmin(page: Page) {
  await page.goto("/app/admin");
  await expect(page.getByRole("heading", { name: "Вход в систему" })).toBeVisible();
  await page.getByLabel("Логин").fill("admin");
  await page.getByLabel("Пароль", { exact: true }).fill("secret");
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page).toHaveURL(/\/app\/admin$/);
  await expect(page.getByRole("heading", { name: "Состояние системы" })).toBeVisible();
}

test("administration starts with server status and groups its tools by purpose", async ({ page }, info) => {
  await mockUserBindings(page);
  await page.route("**/api/web/admin/observer/integrity?*", route => route.fulfill({
    json: { status: "success", data: { summary: { active_by_severity: {} }, items: [] } },
  }));
  await loginAsAdmin(page);
  const adminNav = page.getByRole("navigation", { name: "Навигация администрирования" });
  for (const viewport of desktopViewports) {
    await page.setViewportSize(viewport);
    const brand = page.getByRole("link", { name: /^КООРДИНАТА/ }).filter({ visible: true });
    await expect(brand).toHaveAttribute("href", "/app/admin");
    const logo = brand.locator("img");
    await expect(logo).toHaveAttribute("src", /\/assets\/koordinata-green-gold-[\w-]+\.svg$/);
    await expect.poll(() => logo.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
    await expect(adminNav.getByRole("link", { name: "Состояние системы" })).toBeInViewport();
    await expect(page.getByRole("heading", { name: "Оперативная память" })).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: info.outputPath("admin-" + viewport.width + ".png"), fullPage: true });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  const mobileNav = page.getByRole("navigation", { name: "Разделы администрирования", exact: true });
  await expect(mobileNav.getByRole("link", { name: "Техническая поддержка" })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath("admin-390.png"), fullPage: true });
  await mobileNav.getByRole("link", { name: "Техническая поддержка" }).click();
  await expect(page).toHaveURL("/app/admin/users");
  await expect(page.getByRole("heading", { name: "Пользователи", exact: true })).toBeVisible();

  await page.setViewportSize(desktopViewports[0]);
  await expect(adminNav.getByRole("link", { name: "Пользователи", exact: true })).toBeVisible();
  await expect(adminNav.getByRole("link", { name: "Реестры", exact: true })).toBeVisible();
  await expect(adminNav.getByRole("link", { name: /^(Устройства|Карточка устройства|Приглашения)$/ })).toHaveCount(0);
  await adminNav.getByRole("button", { name: "Услуги", exact: true }).click();
  await expect(adminNav.getByRole("link", { name: "Студия обращений" })).toHaveAttribute("href", "/app/admin/request-template-studio");
  await expect(adminNav.getByRole("link", { name: "Возможности" })).toHaveAttribute("href", "/app/admin/capabilities");
  await expect(adminNav.getByRole("link", { name: "Сценарии" })).toHaveAttribute("href", "/app/admin/playbooks");

  const settings = adminNav.getByRole("button", { name: "Настройки", exact: true });
  await settings.focus();
  await expect(settings).toBeFocused();
  await settings.press("Enter");
  await expect(adminNav.getByRole("link", { name: "Техпанель" })).toHaveAttribute("href", "/app/admin/settings/tech");
  await expect(adminNav.getByRole("link", { name: "Интеграции" })).toHaveAttribute("href", "/app/admin/settings/integrations");
  await adminNav.getByRole("link", { name: "Журнал Observer" }).click();
  await expect(page).toHaveURL("/app/admin/settings/observer");
  await expect(page.getByRole("heading", { name: "Журнал Observer", exact: true })).toBeVisible();
});

test("an admin opens a device through its assigned employee and follows Endpoint Console separately", async ({ page }) => {
  await mockUserBindings(page);
  const fleetRequests: string[] = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (/^\/api\/web\/admin\/(?:(?:devices|inventory|device-tokens)(?:\/|$)|endpoint\/devices(?:\/|$))/.test(path)) {
      fleetRequests.push(path);
    }
  });
  await loginAsAdmin(page);
  await page.goto("/app/admin/inventory");
  await expect(page).toHaveURL("/app/admin/users");
  await expect(page.getByRole("heading", { name: "Марина Заваруха", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Устройства", exact: true }).click();

  const devices = page.getByRole("region", { name: "Закреплённые устройства" });
  await expect(devices.getByText("Компьютер Ивана", { exact: true })).toHaveCount(0);
  await expect(devices.getByText("Старый компьютер", { exact: true })).toHaveCount(0);
  await devices.getByRole("link", { name: "Компьютер Марины" }).click();
  await expect(page).toHaveURL("/app/admin/users?person=person-marina&card_tab=devices&device=pc-marina");
  await expect(devices.getByRole("heading", { name: "Компьютер Марины" })).toBeVisible();
  await expect(devices.getByRole("link", { name: "Открыть Endpoint Console" })).toHaveAttribute("href", "https://endpoint.sosnadmin.local/admin");

  await page.goto("/app/admin/users?person=person-marina&card_tab=devices&device=pc-ivan");
  await expect(devices.getByRole("alert")).toContainText("нет активной привязки");
  await expect(devices.getByText("Компьютер Ивана", { exact: true })).toHaveCount(0);
  expect(fleetRequests).toEqual([]);
});

test("admin keeps authenticated personal and service settings", async ({ page }) => {
  await loginAsAdmin(page);
  const prefsResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === "/api/web/notifications/preferences" && response.status() === 200,
  );
  await page.goto("/app/settings");
  await expect(page.getByRole("heading", { name: "Мои настройки" })).toBeVisible();
  await prefsResponse;

  await page.goto("/app/admin/settings");
  await expect(page.getByRole("heading", { name: "Настройки службы" })).toBeVisible();
  const alertsResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === "/api/web/admin/tech/alerts" && response.status() === 200,
  );
  await page.getByRole("button", { name: "Состояние системы" }).click();
  await alertsResponse;
  await expect(page.getByRole("region", { name: "Состояние системы" }).getByText("Техническое событие", { exact: true })).toBeVisible();
});

for (const viewport of desktopViewports) {
  test("system status retains the last measurement when refresh fails at " + viewport.width, async ({ page }, info) => {
    await page.setViewportSize(viewport);
    const pageErrors: string[] = [];
    const consoleErrors: string[] = [];
    const badResponses: string[] = [];
    page.on("pageerror", error => pageErrors.push(error.message));
    page.on("console", message => {
      if (message.type() === "error" && !message.text().includes("503")) consoleErrors.push(message.text());
    });
    page.on("response", response => {
      const path = new URL(response.url()).pathname;
      if (response.status() >= 400 && path !== "/api/web/session/me"
        && !(response.status() === 503 && path === "/api/web/admin/tech/status")) {
        badResponses.push(response.status() + " " + path);
      }
    });
    await loginAsAdmin(page);
    const memory = page.getByRole("meter", { name: "Занято памяти, %" });
    await expect(memory).toHaveAttribute("value", "50");
    const refresh = page.getByRole("button", { name: "Обновить", exact: true });
    await expect(refresh).toBeInViewport();
    await page.route(statusEndpoint, route => route.fulfill({ status: 503, json: { status: "error" } }));
    await refresh.click();
    await expect(page.getByRole("alert")).toContainText("Показаны последние полученные данные");
    await expect(memory).toHaveAttribute("value", "50");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: info.outputPath("system-status-degraded.png"), fullPage: true });
    expect(pageErrors).toEqual([]);
    expect(badResponses).toEqual([]);
    expect(consoleErrors).toEqual([]);
  });
}
