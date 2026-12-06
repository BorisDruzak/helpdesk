import { expect, test } from "playwright/test";

for (const viewport of [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }, { width: 390, height: 844 }]) {
  test(`КООРДИНАТА login and password recovery at ${viewport.width}`, async ({ page }, info) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    const unexpected: string[] = [];
    const passwordResets: unknown[] = [];

    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("requestfailed", (request) => unexpected.push(new URL(request.url()).pathname));
    page.on("response", (response) => {
      if (response.status() >= 400) unexpected.push(new URL(response.url()).pathname);
    });
    await page.route("**/api/**", (route) => {
      const path = new URL(route.request().url()).pathname;
      if (path === "/api/web/session/me") return route.fulfill({ json: { status: "success", data: null } });
      if (path === "/api/web/session/capabilities") {
        return route.fulfill({ json: { status: "success", data: { self_registration_enabled: true, sso_enabled: true, vk_teams_enabled: true } } });
      }
      if (path === "/api/web/session/password-reset-requests" && route.request().method() === "POST") {
        passwordResets.push(route.request().postDataJSON());
        return route.fulfill({ json: { status: "success", data: { accepted: true } } });
      }
      return route.fulfill({ status: 404, json: { status: "error" } });
    });

    await page.goto("/app/login?next=%2Fapp%2Frequester");
    await expect(page).toHaveTitle("КООРДИНАТА — служба поддержки");
    await expect(page.locator('link[rel="icon"]')).toHaveAttribute("href", /\/assets\/koordinata-green-gold-[\w-]+\.svg$/);
    await expect(page.getByRole("heading", { name: "Вход в систему" })).toBeVisible();
    await expect(page.getByText("КООРДИНАТА", { exact: true })).toBeVisible();
    await expect.poll(() => page.locator("main img").evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
    await expect(page.getByRole("link", { name: "Войти через AD" })).toHaveAttribute("href", "/api/web/session/oidc/login");
    await expect(page.getByRole("button", { name: "Войти через VK Teams" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Создать аккаунт" })).toHaveAttribute("href", "/app/register?next=%2Fapp%2Frequester");
    await expect(page.getByRole("button", { name: "Войти", exact: true })).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollHeight <= innerHeight)).toBe(true);
    await page.screenshot({ path: info.outputPath("login.png"), fullPage: true });

    const password = page.getByLabel("Пароль", { exact: true });
    await password.fill("fixture-password");
    await page.getByRole("button", { name: "Показать пароль" }).press("Enter");
    await expect(password).toHaveAttribute("type", "text");
    await page.getByRole("button", { name: "Скрыть пароль" }).press("Enter");
    await expect(password).toHaveAttribute("type", "password");
    await expect(password).toHaveValue("fixture-password");

    await page.getByRole("button", { name: "Забыли пароль?" }).click();
    await page.getByRole("button", { name: "Отправить заявку" }).click();
    await expect(page.getByText("Введите логин для восстановления.")).toBeVisible();
    await page.getByLabel("Логин для восстановления").fill("fixture-employee");
    await page.getByRole("button", { name: "Отправить заявку" }).click();
    await expect(page.getByText("Заявка отправлена администратору.")).toBeVisible();
    expect(passwordResets).toEqual([{ login: "fixture-employee" }]);
    expect(errors).toEqual([]);
    expect(unexpected).toEqual([]);
  });
}
