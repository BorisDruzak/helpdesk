import { expect, test } from "playwright/test";

test("opens the bot from Helpdesk and confirms a private-chat handoff", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  let confirmed = false;
  let openedBot = false;
  await page.route("https://teams.vk.com/profile/1011946761?start=hl_fixture", route => {
    openedBot = true;
    return route.fulfill({ body: "VK Teams fixture" });
  });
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
  await expect(page).toHaveURL(/teams\.vk\.com\/profile\/1011946761/);
  expect(openedBot).toBe(true);
  await page.goto("/app/auth/vk-teams#proof=fixture");
  await expect(page.getByText("employee", { exact: true })).toBeVisible();
  await expect(page).not.toHaveURL(/#proof/);
  await page.getByRole("button", { name: "Подтвердить", exact: true }).click();
  await expect(page).toHaveURL(/\/app\/requester/);
  expect(confirmed).toBe(true);
  expect(errors).toEqual([]);
});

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
