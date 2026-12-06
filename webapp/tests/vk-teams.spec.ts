import { expect, test } from "playwright/test";

test("offers browser and app links and confirms a private-chat handoff", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  let confirmed = false;
  const messenger = "https://app.workspace.vk.ru/messenger";
  await page.context().route(messenger, route => route.fulfill({ body: "VK Teams fixture" }));
  await page.route("**/api/web/**", async route => {
    const path = new URL(route.request().url()).pathname;
    let data: unknown = {};
    if (path.endsWith("/session/me")) data = confirmed ? {
      user_login: "employee", actor_role: "user", default_workspace: "requester", available_workspaces: ["requester"],
      permissions: ["workspace.requester.view"],
    } : null;
    if (path === "/api/web/session/capabilities") data = { self_registration_enabled: false, vk_teams_enabled: true };
    if (path.endsWith("/vk-teams/start")) data = { bot_url: "https://teams.vk.com/profile/1011946761?start=hl_fixture" };
    if (path.endsWith("/vk-teams/inspect")) data = { mode: "confirm", user_login: "employee", vk_user_id: "1234" };
    if (path.endsWith("/vk-teams/complete")) {
      expect(route.request().postDataJSON()).toEqual({ fragment: "#proof=fixture" });
      confirmed = true;
      data = { signed_in: true, connected: true };
    }
    await route.fulfill({ json: { status: "success", data } });
  });
  await page.goto("/app/login");
  await page.getByRole("button", { name: "Войти через VK Teams" }).click();
  await expect(page).toHaveURL(/\/app\/login$/);
  const browserLink = page.getByRole("link", { name: "Открыть VK Teams в браузере" });
  await expect(page.getByText("1011946761", { exact: true })).toBeVisible();
  await expect(page.getByText("/login", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Открыть приложение VK Teams" })).toHaveAttribute(
    "href", "https://teams.vk.com/profile/1011946761?start=hl_fixture",
  );
  const [messengerTab] = await Promise.all([page.waitForEvent("popup"), browserLink.click()]);
  await expect(messengerTab).toHaveURL(messenger);
  await messengerTab.close();
  await expect(page).toHaveURL(/\/app\/login$/);
  await page.goto("/app/auth/vk-teams#proof=fixture");
  await expect(page.getByText("employee", { exact: true })).toBeVisible();
  await expect(page).not.toHaveURL(/#proof/);
  await page.getByRole("button", { name: "Подтвердить", exact: true }).click();
  await expect(page).toHaveURL(/\/app\/requester/);
  expect(confirmed).toBe(true);
  expect(errors).toEqual([]);
});

for (const flow of ["password", "registration", "authenticated", "linked"] as const) {
  test(`VK Teams handoff uses the standard login page with ${flow}`, async ({ page }) => {
    const errors: string[] = [];
    let authenticated = flow === "authenticated";
    let registered = false;
    let confirmed = false;
    const ticketPath = "/app/requester/tickets/T-009999";
    const ticketTitle = "Печать в кабинете";
    const user = {
      user_login: "employee", actor_role: "user", auth_type: "ui_token",
      default_workspace: "requester", available_workspaces: ["requester"],
      permissions: ["workspace.requester.view"],
    };
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/api/web/**", async route => {
      const { pathname } = new URL(route.request().url());
      let data: unknown = {};
      if (pathname === "/api/web/session/vk-teams/open") {
        return route.fulfill({ status: 303, headers: { Location: "/app/login?vk_teams=1" } });
      }
      if (pathname === "/api/web/session/me") data = authenticated ? user : null;
      if (pathname === "/api/web/session/capabilities") data = {
        self_registration_enabled: true, sso_enabled: true, vk_teams_enabled: true,
      };
      if (pathname === "/api/web/session/registration-options") data = {
        departments: [{ value: "it", label: "ИТ" }], profile_schema: { fields: [] }, registration_mail_enabled: true,
      };
      if (pathname === "/api/web/session/register-requester") {
        registered = true;
        data = { user_login: user.user_login, actor_role: "user", profile_complete: true };
      }
      if (pathname === "/api/web/session/login") {
        authenticated = true;
        data = user;
      }
      if (pathname === "/api/web/session/vk-teams/inspect") {
        expect(route.request().postDataJSON()).toEqual({});
        const confirmable = authenticated || flow === "linked";
        data = {
          mode: confirmable ? "confirm" : "existing_login_required",
          confirmation_id: "fixture-intent", vk_user_id: "1234", user_login: confirmable ? user.user_login : null,
        };
      }
      if (pathname === "/api/web/session/vk-teams/complete") {
        expect(route.request().postDataJSON()).toEqual({ confirmation_id: "fixture-intent" });
        expect(authenticated || flow === "linked").toBe(true);
        authenticated = true;
        confirmed = true;
        data = { signed_in: flow === "linked", connected: true };
      }
      if (pathname === "/api/web/requester/tickets/T-009999") {
        expect(authenticated).toBe(true);
        data = {
          ticket: { ticket_id: "ticket-fixture", ticket_code: "T-009999", title: ticketTitle, status: "new" },
          messages: [], events: [],
        };
      }
      await route.fulfill({ json: { status: "success", data } });
    });

    if (flow === "linked") {
      await page.goto(ticketPath);
      await expect(page).toHaveURL("/app/login?next=" + encodeURIComponent(ticketPath));
    }
    await page.goto("/api/web/session/vk-teams/open");
    const login = /\/app\/login\?vk_teams=1$/;
    await expect(page).toHaveURL(login);
    if (flow === "password" || flow === "registration") {
      await expect(page.getByRole("link", { name: "Создать аккаунт" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Войти через VK Teams" })).toHaveCount(0);
      const sso = page.getByRole("link", { name: "Войти через AD" });
      await expect(sso).toHaveAttribute("href", "/api/web/session/oidc/login?next=%2Fapp%2Flogin%3Fvk_teams%3D1");
    }
    if (flow === "password") {
      await page.getByLabel("Логин", { exact: true }).fill("employee");
      await page.getByLabel("Пароль", { exact: true }).fill("fixture-password");
      await page.getByRole("button", { name: "Войти", exact: true }).click();
    }
    if (flow === "registration") {
      await page.getByRole("link", { name: "Создать аккаунт" }).click();
      await expect(page.getByRole("heading", { name: "Регистрация сотрудника" })).toBeVisible();
      await page.getByLabel("Фамилия", { exact: true }).fill("Иванов");
      await page.getByLabel("Имя", { exact: true }).fill("Иван");
      await page.getByRole("button", { name: "Продолжить", exact: true }).click();
      await page.getByRole("combobox", { name: "Отдел" }).click();
      await page.getByRole("option", { name: "ИТ", exact: true }).click();
      await page.getByLabel("Телефон или внутренний номер", { exact: true }).fill("1234");
      await page.getByRole("button", { name: "Продолжить", exact: true }).click();
      await page.getByLabel("Пароль", { exact: true }).fill("fixture-password-123");
      await page.getByLabel("Повторите пароль", { exact: true }).fill("fixture-password-123");
      await page.getByLabel("Почта", { exact: true }).fill("requester@example.test");
      await page.getByLabel("Код из письма").fill("01234567");
      await page.getByRole("button", { name: "Зарегистрироваться", exact: true }).click();
    }
    await expect(page).toHaveURL(login);
    await expect(page.getByText("employee", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Подтвердить", exact: true }).click();
    await expect(page).toHaveURL(/\/app\/requester/);
    if (flow === "linked") {
      await page.goto(ticketPath);
      await expect(page).toHaveURL(ticketPath);
      await expect(page.getByRole("heading", { name: ticketTitle })).toBeVisible();
    }
    expect(registered).toBe(flow === "registration");
    expect(confirmed).toBe(true);
    expect(errors).toEqual([]);
  });
}

test("administrator can inspect saved accounts and error history", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/api/web/**", async route => {
    const url = new URL(route.request().url());
    let data: unknown = {};
    if (url.pathname.endsWith("/session/me")) data = {
      user_login: "fixture-admin", actor_role: "admin", default_workspace: "admin", available_workspaces: ["admin"],
      permissions: ["workspace.admin.view"],
    };
    if (url.pathname === "/api/web/admin/vk-teams") {
      const next = url.searchParams.get("activity_page") === "1";
      data = {
        enabled: true, bot_id: "1011946761", last_poll_at: new Date().toISOString(), last_error_code: null,
        accounts: [{ id: "linked", user_login: "employee", linked_at: "2026-11-30T14:00:00Z", last_login_at: null, revoked_at: null }],
        more_activity: !next,
        activity: [{ id: 1, at: "2026-11-30T14:00:00Z", action: "notification", outcome: "error",
          user_login: "employee", error_code: next ? "delivery_unconfirmed" : "http_429" }],
      };
    }
    await route.fulfill({ json: { status: "success", data } });
  });
  await page.goto("/app/admin/vk-teams");
  await expect(page.getByRole("heading", { name: "Бот VK Teams" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Активна" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "http_429" })).toBeVisible();
  await page.getByRole("navigation", { name: "Страницы журнала" }).getByRole("button", { name: "Далее" }).click();
  await expect(page.getByRole("cell", { name: "delivery_unconfirmed" })).toBeVisible();
  expect(errors).toEqual([]);
});
