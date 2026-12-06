import { expect, test } from "playwright/test";

const scenarioBase = "/api/web/requester/request-scenarios/sessions";
const entry = (key: string, title: string) => ({ key, title, entry_point_key: key });
const print = entry("print", "Принтер не печатает");
const launch = entry("launch", "Программа не запускается");
const fallback = entry("not_found", "Не знаю, в чём проблема");
const offering = (code: string, title: string, item: typeof print) => ({
  offering_code: code, full_code: `it.${code}`, title, request_template_key: "general_request",
  guided_scenario_enabled: true, catalog_items: [item],
});
const printer = offering("printer", "Принтеры и сканеры", print);
const software = offering("software", "Программы на компьютере", launch);
const unknown = offering("unknown", "Любая проблема", fallback);
const guide = {
  offering_full_code: unknown.full_code, entry_point_key: fallback.key, description_field_key: "details",
  questions: [
    { key: "catalog_area", label: "Где возникла проблема?", options: [{ value: "printer", label: "Принтер или сканер" }] },
    { key: "catalog_symptom", label: "Что происходит?", options: [{ value: "unknown", label: "Не могу определить" }] },
  ],
};
const result = (item: typeof print, service: typeof printer) => ({
  ...item, category: "ИТ", description: "", offering_full_code: service.full_code,
  offering_title: service.title, help_mode: "guided", match_reason: "По запросу",
});
const descriptionField = { key: "details", type: "textarea", label: "Опишите проблему", required: true };
const block = (fallbackActive: boolean) => ({
  id: "intake", kind: "form_page", title: fallbackActive ? "Опишите любую проблему" : "Проблема печати",
  layout: "group", fields: fallbackActive
    ? [...guide.questions.map(question => ({ ...question, type: "select" })), descriptionField]
    : [descriptionField],
});

for (const viewport of [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }, { width: 390, height: 844 }]) {
  test(`two optional catalog questions and explicit fallback submission at ${viewport.width}`, async ({ page }, info) => {
    const errors: string[] = [];
    const unexpected: string[] = [];
    const searches: string[] = [];
    const starts: unknown[] = [];
    const answers: unknown[] = [];
    const submits: unknown[] = [];
    const rewinds: unknown[] = [];
    const initial = { revision: 1, state: "active", back_targets: [] };
    const fallbackStep = { ...initial, id: "intake-session", block: block(true) };
    let activeStep: { id: string; state: string; revision: number; back_targets: { id: string; title: string }[]; block: object } = fallbackStep;
    let savedAnswers: Record<string, string> = {};
    await page.setViewportSize(viewport);
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
    page.on("response", response => { if (response.status() >= 400) errors.push(`${response.status()} ${new URL(response.url()).pathname}`); });
    await page.route("**/api/**", async route => {
      const request = route.request();
      const url = new URL(request.url());
      const path = url.pathname;
      let data: unknown = {};
      if (path === "/api/web/session/me") data = { user_login: "employee", actor_role: "user", default_workspace: "requester", available_workspaces: ["requester"], permissions: ["workspace.requester.view"] };
      else if (path === "/api/web/session/capabilities") data = {};
      else if (path === "/api/web/requester/bootstrap") data = {
        workspace: "requester", profile: { person_id: "guide-person", display_name: "Тестовый сотрудник" },
        profile_completion: { complete: true, blocks: {} }, devices: [], primary_device: null,
        feature_flags: { requester_ticket_create: true, requester_no_device_create: true },
      };
      else if (path === "/api/web/notifications/unread_count") return route.fulfill({ json: { status: "ok", unread_count: 0 } });
      else if (path === "/api/web/notifications/push/config") data = { enabled: false, public_key: null };
      else if (path === "/api/web/requester/catalog-events") data = {};
      else if (path === "/api/service-catalog/current") {
        if (!url.search) return route.fulfill({ json: { status: "ok", services: [{ service_code: "it", title: "ИТ", offerings: [printer, software, unknown] }], catalog_guide: guide } });
        searches.push(url.search);
        const q = url.searchParams.get("q") ?? "";
        const area = url.searchParams.get("area");
        const results = !q || q === "не работает"
          ? [result(print, printer), ...(area ? [] : [result(launch, software)])] : [];
        return route.fulfill({ json: { status: "ok", search: { results, suggestions: [], corrected_query: null } } });
      } else if (path === scenarioBase) {
        const body = request.postDataJSON();
        starts.push(body);
        data = body.entry_point_key === fallback.key ? fallbackStep : { ...initial, id: "print-session", block: block(false) };
      } else if (path === `${scenarioBase}/intake-session`) data = activeStep;
      else if (path === `${scenarioBase}/intake-session/answer`) {
        const answer = request.postDataJSON();
        answers.push(answer);
        savedAnswers = answer.answers;
        data = activeStep = { ...fallbackStep, revision: activeStep.revision + 1, back_targets: [{ id: "intake", title: "Опишите любую проблему" }], block: {
          id: "submit", kind: "submit_ticket", title: "Проверьте обращение", answers: [
            { key: "details", label: "Описание", type: "textarea", value: answer.answers.details, display_value: answer.answers.details },
          ],
        } };
      } else if (path === `${scenarioBase}/intake-session/back`) {
        rewinds.push(request.postDataJSON());
        data = activeStep = { ...fallbackStep, revision: activeStep.revision + 1, block: {
          ...block(true), fields: block(true).fields.map(field => ({ ...field, value: savedAnswers[field.key] })),
        } };
      } else if (path === `${scenarioBase}/intake-session/ticket-preview`) data = { ok: true, expected_first_response: "Сегодня", blockers: [], warnings: [] };
      else if (path === `${scenarioBase}/intake-session/submit`) {
        submits.push(request.postDataJSON());
        data = { ...activeStep, state: "ticket_created", linked_ticket_id: "ticket-1" };
      } else if (path.startsWith("/api/web/requester/tickets/") && request.method() === "GET") data = {};
      else { unexpected.push(`${request.method()} ${path}`); return route.fulfill({ status: 404, json: { status: "error" } }); }
      return route.fulfill({ json: { status: "success", data } });
    });
    await page.route("**/public_api/ticket_forms/current**", route => route.fulfill({ json: { status: "ok", pack: {
      key: "request_forms", version: "fixture", forms: [{ key: "general_request", title: "Помощь", availability_policy: { available_without_agent_binding: true }, fields: [] }],
    } } }));

    await page.goto("/app/requester/new");
    const search = page.getByRole("searchbox", { name: "Найти проблему во всём каталоге" });
    const intake = page.getByRole("region", { name: "Поиск по каталогу" });
    const area = intake.getByRole("combobox", { name: "Где возникла проблема?" });
    const symptom = intake.getByRole("combobox", { name: "Что происходит?" });
    const fallbackButton = intake.getByRole("button", { name: fallback.title });
    await expect(area).toHaveValue("");
    await expect(symptom).toHaveValue("");
    await expect(fallbackButton).toBeInViewport();
    expect(searches).toEqual([]);
    await search.fill("не работает");
    await expect(intake.getByRole("button", { name: /Программа не запускается/ })).toBeVisible();
    await area.selectOption("printer");
    await expect(intake.getByRole("button", { name: /Программа не запускается/ })).toHaveCount(0);
    await expect(intake.getByRole("button", { name: /Принтер не печатает/ })).toBeVisible();
    expect(searches.some(value => {
      const params = new URLSearchParams(value);
      return params.get("q") === "не работает" && params.get("area") === "printer";
    })).toBe(true);
    await page.screenshot({ path: info.outputPath("catalog-filtered.png"), fullPage: true });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await intake.getByRole("button", { name: /Принтер не печатает/ }).click();
    await expect(page.getByRole("heading", { name: "Проблема печати" })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Опишите проблему" })).toHaveValue("");
    expect(starts).toEqual([{ offering_full_code: "it.printer", entry_point_key: "print" }]);

    await page.goBack();
    await area.selectOption("printer");
    await symptom.selectOption("unknown");
    await search.fill("Бумага мнётся только с лотка");
    await expect(intake.getByText(/Услуга или проблема не найдена/)).toBeVisible();
    expect(searches.every(query => !new URLSearchParams(query).has("symptom"))).toBe(true);
    await fallbackButton.click();
    const detail = page.getByRole("textbox", { name: "Опишите проблему" });
    await expect(detail).toHaveValue("Бумага мнётся только с лотка");
    await expect(area).toHaveCount(0);
    await expect(page.getByRole("combobox", { name: "Где возникла проблема?" })).toHaveCount(1);
    await expect(page.getByRole("combobox", { name: "Что происходит?" })).toHaveCount(1);
    await search.focus();
    await expect(area).toBeVisible();
    await expect(detail).not.toBeVisible();
    await expect(page.getByRole("combobox", { name: "Где возникла проблема?" })).toHaveCount(1);
    await intake.getByRole("button", { name: "Закрыть каталог" }).click();
    await expect(detail).toHaveValue("Бумага мнётся только с лотка");
    expect(page.url()).not.toContain("description=");
    expect(starts).toEqual([{ offering_full_code: "it.printer", entry_point_key: "print" }, { offering_full_code: "it.unknown", entry_point_key: "not_found" }]);
    await page.reload();
    await expect(detail).toHaveValue("Бумага мнётся только с лотка");
    await expect(page.getByRole("combobox", { name: "Где возникла проблема?" })).toHaveValue("printer");
    await expect(page.getByRole("combobox", { name: "Что происходит?" })).toHaveValue("unknown");
    await page.screenshot({ path: info.outputPath("catalog-prefilled.png"), fullPage: true });
    await detail.fill("Бумага мнётся в нижнем лотке");
    await page.getByRole("button", { name: "Продолжить" }).click();
    const submit = page.getByRole("button", { name: "Создать обращение" });
    await expect(submit).toBeVisible();
    expect(answers).toEqual([{ expected_block_id: "intake", revision: 1, answers: {
      catalog_area: "printer", catalog_symptom: "unknown", details: "Бумага мнётся в нижнем лотке",
    } }]);
    expect(submits).toEqual([]);
    const reuse = page.getByRole("button", { name: "Подставить новые ответы из каталога" });
    await page.reload();
    await expect(submit).toBeVisible();
    await expect(reuse).toHaveCount(0);
    await search.fill("Теперь принтер не виден в системе");
    await area.selectOption("printer");
    await fallbackButton.click();
    await expect(reuse).toBeEnabled();
    await expect(page.getByText("Бумага мнётся в нижнем лотке")).toBeVisible();
    expect(rewinds).toEqual([]);
    await page.screenshot({ path: info.outputPath("catalog-resume.png"), fullPage: true });
    await reuse.click();
    await expect(detail).toHaveValue("Теперь принтер не виден в системе");
    expect(rewinds).toEqual([{ revision: 2, target_block_id: "intake" }]);
    await page.getByRole("button", { name: "Продолжить" }).click();
    await expect(submit).toBeVisible();
    expect(answers).toHaveLength(2);
    expect(answers[1]).toEqual({ expected_block_id: "intake", revision: 3, answers: {
      catalog_area: "printer", catalog_symptom: "unknown", details: "Теперь принтер не виден в системе",
    } });
    expect(submits).toEqual([]);
    expect(errors).toEqual([]);
    expect(unexpected).toEqual([]);
    await submit.click();
    await expect(page).toHaveURL(/\/app\/requester\/tickets\/ticket-1$/);
    expect(submits).toEqual([{ revision: 4, confirm: true, device_scope: "none" }]);
  });
}
