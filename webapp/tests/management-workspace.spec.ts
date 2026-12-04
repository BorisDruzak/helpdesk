import { expect, test } from "playwright/test";

const manager = {
  user_login: "team-lead",
  actor_role: "manager",
  auth_type: "ui_token",
  default_workspace: "management",
  available_workspaces: ["management"],
  permissions: ["workspace.management.view", "service.catalog.author", "reports.view", "ticket.queue.view", "ticket.detail.view"],
};

const timestamp = "2026-12-03T08:30:00Z";
const ticket = {
  id: "ticket-1", code: "T-000012", title: "Восстановить доступ к системе",
  status: "in_progress", status_label: "В работе", priority: "P2",
  queue: "Техническая поддержка", assignee: "operator", created_at: timestamp, updated_at: timestamp,
  resolution_due_at: "2026-12-03T12:30:00Z", sla_breached: false,
};

for (const viewport of [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }, { width: 390, height: 844 }]) {
  test(`manager tracks work and creates a service draft at ${viewport.width}px`, async ({ page }, info) => {
    const errors: string[] = [];
    const unsupportedRequests: string[] = [];
    const serviceWrites: Array<Record<string, unknown>> = [];
    const responseFailures: string[] = [];
    await page.setViewportSize(viewport);
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
    page.on("response", response => { if (response.status() >= 400) responseFailures.push(new URL(response.url()).pathname); });

    await page.route("**/api/**", async route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      let data: unknown;
      if (path === "/api/web/session/me") data = manager;
      else if (path === "/api/web/notifications/unread_count") return route.fulfill({ json: { status: "ok", unread_count: 0 } });
      else if (path === "/api/web/notifications/push/config") data = { enabled: false, public_key: null };
      else if (path === "/api/web/management/tickets") data = { tickets: [ticket], statuses: [{ value: "in_progress", label: "В работе" }] };
      else if (path === "/api/web/management/tickets/ticket-1") {
        data = { ticket, timeline: [{ id: 1, type: "status_changed", at: timestamp, from_status_label: "В очереди", to_status_label: "В работе" }] };
      } else if (path === "/api/web/management/services") {
        const draft = { code: "workplace.map_record", title: "Восстановление доступа", status: "draft", section: "Рабочее место" };
        if (request.method() === "POST") { serviceWrites.push(request.postDataJSON()); data = draft; }
        else data = { sections: [{ code: "workplace", title: "Рабочее место" }], services: serviceWrites.length ? [draft] : [] };
      } else if (path === "/api/web/reports/summary") {
        data = {
          period: { days: 14, start_at: "2026-11-19T08:30:00Z", end_at: timestamp, queue_id: null },
          filters: { queue_options: [] },
          summary: { open_backlog_count: 1, closed_in_period_count: 0, avg_resolution_minutes: null,
            first_response_compliance_percent: null, resolution_compliance_percent: null, reopen_rate_percent: null },
          daily_trend: [], backlog_by_priority: [], aging_buckets: [], status_age: [], top_queues: [],
          top_requesters: [], request_kinds: [], tickets_by_service: [], tickets_by_offering: [], recent_tickets: [],
        };
      } else {
        unsupportedRequests.push(path);
        return route.fulfill({ status: 404, json: { status: "error" } });
      }
      return route.fulfill({ json: { status: "success", data } });
    });

    await page.goto("/app");
    await expect(page).toHaveURL(/\/app\/management$/);
    await page.getByRole("link", { name: "T-000012 Восстановить доступ к системе" }).click();
    const progress = page.getByRole("region", { name: "Ход выполнения T-000012" });
    await expect(progress.getByText("В очереди → В работе")).toBeVisible();
    await expect(progress.getByRole("button")).toHaveCount(0);
    await page.screenshot({ path: info.outputPath(`management-ticket-${viewport.width}.png`), fullPage: true });

    const navigation = page.getByRole("navigation", { name: "Раздел: Управление поддержкой" });
    await navigation.getByRole("link", { name: "Услуги" }).click();
    await page.getByLabel("Раздел каталога").selectOption("workplace");
    await page.getByLabel("Название услуги").fill("Восстановление доступа");
    const create = page.getByRole("button", { name: "Создать черновик" });
    await expect(create).toBeInViewport();
    await create.click();
    await expect(page.getByRole("status")).toHaveText("Черновик услуги «Восстановление доступа» создан.");
    expect(serviceWrites).toHaveLength(1);
    expect(serviceWrites[0]).toMatchObject({ title: "Восстановление доступа", service_code: "workplace" });
    await page.screenshot({ path: info.outputPath(`management-services-${viewport.width}.png`), fullPage: true });

    await navigation.getByRole("link", { name: "Отчёты" }).click();
    await expect(page.getByText("Закрыто за период")).toBeVisible();
    await page.goto("/app/admin");
    await expect(page).toHaveURL(/\/app\/management$/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(viewport.width);
    expect(unsupportedRequests).toEqual([]);
    expect(responseFailures).toEqual([]);
    expect(errors).toEqual([]);
  });
}
