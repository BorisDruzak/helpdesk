import {expect,test,type Page} from "playwright/test";
import {installEndpointToolsFixture} from "./fixtures/endpoint-tools";
import type {ModuleOperationStepV1} from "../src/features/endpoint-tools/endpoint-module-types.generated";
async function login(page:Page) {
 const ticket = "/app/tickets/ticket-1?advanced=1";
 await page.goto("/app/login?next=" + encodeURIComponent(ticket));
 await page.getByLabel("Логин").fill("support");
 await page.getByLabel("Пароль", { exact: true }).fill("secret");
 await page.getByRole("button", { name: "Войти", exact: true }).click();
 await expect(page).toHaveURL(url => url.pathname === "/app/tickets/ticket-1");
 const workspace = page.getByTestId("support-workspace-root");
 await expect(workspace).toHaveAttribute("data-has-ticket", "true");
 await expect(workspace).toHaveAttribute("data-mode", "ticket");
 await expect(page.getByLabel("Сообщение в тикет")).toBeVisible();
}
async function openTools(page:Page) {
 const inspector=page.getByTestId("support-inspector-panel");if(!await inspector.isVisible())await page.getByRole("button",{name:"Inspector",exact:true}).click();
 await page.getByRole("button",{name:"Инструменты",exact:true}).click();await page.getByRole("tab",{name:"Диагностика",exact:true}).click();await expect(page.getByRole("heading",{name:"Инструменты Endpoint"})).toBeVisible();
}
test("operator can reopen application timing from the ticket history", async ({ page }) => {
  const {catalog, runs} = await installEndpointToolsFixture(page);
  const collected = "2026-12-04T10:10:00Z";
  const common = {
    schema_version: "endpoint_tool_run_v1", ticket_id: "ticket-1", device_ref: catalog.device_ref!,
    kind: "module", version: "1.0.1", profile: null, inputs: {}, status: "succeeded", remote_ref: null,
    created_at: collected, error_code: null, safe_result: null, batch_id: "application-timing",
  } as const;
  const process = {...common, run_id: "process", module_key: "process.presence.check", inputs: {name: "example.exe"}};
  const application = {...common, run_id: "application", module_key: "diagnostics.application.events"};
  const record = (run: typeof process | typeof application, step: ModuleOperationStepV1) => {
    runs.set(run.run_id, {...run, safe_result: {
      schema_version: "endpoint_module_operation_v1", operation_id: run.run_id, device_id: run.device_ref,
      module_key: run.module_key, version: run.version, status: "succeeded", created_at: collected,
      deadline_at: collected, expected_step_count: 1, steps: [step],
    }});
  };
  record(process, {sequence: 0, capability: "process.find", status: "succeeded", safe_result: {
    schema_version: "process_find_result_v1", status: "succeeded", collected_at: collected,
    present: false, process_count: 0, matches: [],
  }});
  record(application, {sequence: 0, capability: "eventlog.metadata", status: "succeeded", safe_result: {
    schema_version: "eventlog_metadata_result_v1", status: "succeeded", collected_at: collected,
    source: "windows_event_log", profile: "application", completeness: "complete", event_count: 1,
    events: [{provider: "Application Error", event_id: 1000, timestamp: "2026-12-04T10:00:00Z",
      severity: "error", message_code: "event_1000"}],
  }});
  await page.route("**/endpoint-tools/module-batches/application-timing", route => route.fulfill({json: {
    status: "success",
    data: {schema_version: "endpoint_tool_module_batch_v1", ticket_id: "ticket-1", batch_id: "application-timing",
      status: "succeeded", runs: [process, application]},
  }}));
  const verifyTiming = async () => {
    await openTools(page);
    await page.getByText("История запусков", {exact: true}).click();
    await page.getByRole("button", {name: /^process\.presence\.check/}).click();
    const comparison = page.getByRole("region", {name: "Сопоставление по времени"});
    await expect(comparison.getByText(/Заявка зарегистрирована/)).toBeVisible();
    await expect(comparison.getByText("За 10 мин до поиска процесса · example.exe")).toBeVisible();
    await expect(comparison.getByText(/Причина сбоя требует отдельной проверки/)).toBeVisible();
  };
  await login(page);
  await verifyTiming();
  await page.reload();
  await verifyTiming();
});

test("operator can read the original age of each resource sample after reload", async ({ page }) => {
  const {catalog, runs} = await installEndpointToolsFixture(page);
  const older = new Date(Date.now() - 430_000).toISOString();
  const newer = new Date(Date.now() - 190_000).toISOString();
  const sample = {
    schema_version: "system_resource_snapshot_result_v1", status: "succeeded", collected_at: older,
    cpu_percent: 8, memory_available_bytes: 4096, system_drive_free_bytes: 8192,
  } as const;
  const recipe = "diagnostics.resources.series";
  runs.set("resources", {
    schema_version: "endpoint_tool_run_v1", run_id: "resources", ticket_id: "ticket-1",
    device_ref: catalog.device_ref!, kind: "module", module_key: recipe, version: "1.0.0", profile: null,
    inputs: {}, status: "succeeded", remote_ref: "operation", created_at: older, batch_id: null, error_code: null,
    safe_result: {
      schema_version: "endpoint_module_operation_v1", operation_id: "operation", device_id: catalog.device_ref!,
      module_key: recipe, version: "1.0.0", status: "succeeded", created_at: older, deadline_at: newer,
      expected_step_count: 1, steps: [{sequence: 0, capability: "system.resource_series", status: "succeeded",
        safe_result: {schema_version: "system_resource_series_result_v1", status: "succeeded", completeness: "complete",
          collected_at: newer, samples: [sample, {...sample, collected_at: newer}]}}],
    },
  });
  const verifyAges = async () => {
    await openTools(page);
    await page.getByText("История запусков", {exact: true}).click();
    await page.getByRole("button", {name: /^diagnostics\.resources\.series/}).click();
    const result = page.getByRole("region", {name: "Выбранный результат"});
    await expect(result.getByText("7 минут назад", {exact: true})).toBeVisible();
    await expect(result.getByText("3 минуты назад", {exact: true})).toBeVisible();
  };
  await login(page);
  await verifyAges();
  await page.reload();
  await verifyAges();
});

test("operator can distinguish an incomplete process scan after a reload", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("response", response => {
    const path = new URL(response.url()).pathname;
    if (response.status() >= 400 && path.includes("/endpoint-tools")) errors.push(`${response.status()} ${path}`);
  });
  const fixture = await installEndpointToolsFixture(page);
  const collectedAt = "2026-12-03T10:00:00Z";
  const moduleKey = "process.presence.check";
  const deviceId = fixture.catalog.device_ref!;
  fixture.runs.set("process-check", {
    schema_version: "endpoint_tool_run_v1", run_id: "process-check", ticket_id: "ticket-1",
    device_ref: deviceId, kind: "module", module_key: moduleKey, version: "1.0.0", profile: null,
    inputs: { name: "example.exe" }, status: "failed", remote_ref: "process-operation", error_code: null,
    created_at: collectedAt, batch_id: null, attached_steps: [],
    safe_result: {
      schema_version: "endpoint_module_operation_v1", operation_id: "process-operation", device_id: deviceId,
      module_key: moduleKey, version: "1.0.0", status: "failed", created_at: collectedAt,
      deadline_at: collectedAt, expected_step_count: 1, steps: [{
        sequence: 0, capability: "process.find", status: "failed", safe_result: {
          schema_version: "process_find_result_v1", status: "failed", present: true, process_count: 1,
          error_code: "process_find_timed_out", collected_at: collectedAt,
          matches: [{ pid: 123, name: "example.exe", state: "running" }],
        },
      }],
    },
  });
  await login(page);
  await openTools(page);
  const inspectResult = async () => {
    await page.getByText("История запусков", { exact: true }).click();
    await page.getByRole("button", { name: /process\.presence\.check/ }).click();
    const details = page.getByRole("region", { name: "Выбранный результат" });
    await expect(details.getByText("Не удалось установить", { exact: true })).toBeVisible();
    await expect(details.getByText("Не менее 1", { exact: true })).toBeVisible();
    await expect(details.getByText("Истекло время поиска процессов", { exact: true })).toBeVisible();
    await expect(details.getByText(/Собрано:/)).toBeVisible();
  };
  await inspectResult();
  await page.reload();
  await openTools(page);
  await inspectResult();
  expect(errors).toEqual([]);
});

test("an independent recipe failure preserves successful evidence in the group", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  const fixture = await installEndpointToolsFixture(page);
  await login(page);
  await openTools(page);
  await page.getByRole("combobox", { name: "Инструмент Endpoint" }).selectOption("helpdesk.dns:1.0.0");
  const target = page.getByLabel(/Адрес или имя/);
  const group = page.getByRole("region", { name: "Группа проверок" });
  await target.fill("group-fails.example.test");
  await page.getByRole("button", { name: "Добавить в группу" }).click();
  await expect(group.getByRole("button", { name: "Запустить группу (1)" })).toBeDisabled();
  await target.fill("group-succeeds.example.test");
  await page.getByRole("button", { name: "Добавить в группу" }).click();
  await group.getByRole("button", { name: "Запустить группу (2)" }).click();
  await expect(group.getByRole("status")).toHaveText("Частичный результат");
  await expect(group.getByRole("button", { name: /group-fails\.example\.test.*Ошибка/ })).toBeVisible();
  expect(fixture.receipts[0].recipes).toEqual([
    { module_key: "helpdesk.dns", version: "1.0.0", inputs: { target: "group-fails.example.test" } },
    { module_key: "helpdesk.dns", version: "1.0.0", inputs: { target: "group-succeeds.example.test" } },
  ]);
  const successfulChild = group.getByRole("button", { name: /group-succeeds\.example\.test/ });
  await successfulChild.click();
  const result = page.getByRole("region", { name: "Выбранный результат" });
  await expect(result.getByText(/203\.0\.113\.7/)).toBeVisible();
  await result.getByRole("button", { name: "Приложить к паспорту", exact: true }).click();
  await expect(result.getByRole("button", { name: "В паспорте", exact: true })).toBeDisabled();
  await page.reload();
  await openTools(page);
  await page.getByText("История запусков", { exact: true }).click();
  await page.getByRole("button", { name: /helpdesk\.dns ·/ }).first().click();
  await expect(group.getByRole("status")).toHaveText("Частичный результат");
  await successfulChild.click();
  await expect(result.getByRole("button", { name: "В паспорте", exact: true })).toBeDisabled();
});

test("operator can read the automatic display inventory result", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  page.on("response", response => {
    if (response.status() >= 400) errors.push(`${response.status()} ${new URL(response.url()).pathname}`);
  });
  await page.route("**/api/web/session/vk-teams/capability", route => route.fulfill({
    json: { status: "success", data: { enabled: false } },
  }));
  const fixture = await installEndpointToolsFixture(page);
  const now = "2026-12-03T10:00:00Z";
  const moduleKey = "helpdesk.staging.peripheral.display";
  const deviceId = fixture.catalog.device_ref!;
  fixture.runs.set("display-check", {
    schema_version: "endpoint_tool_run_v1", run_id: "display-check", ticket_id: "ticket-1",
    device_ref: deviceId, kind: "module", module_key: moduleKey, version: "1.0.0", profile: null,
    inputs: {}, status: "succeeded", remote_ref: "display-operation", error_code: null,
    created_at: now, batch_id: null, attached_steps: [],
    safe_result: {
      schema_version: "endpoint_module_operation_v1", operation_id: "display-operation", device_id: deviceId,
      module_key: moduleKey, version: "1.0.0", status: "succeeded", created_at: now,
      deadline_at: now, expected_step_count: 1, steps: [{
        sequence: 0, capability: "peripheral.summary", status: "succeeded", safe_result: {
          schema_version: "peripheral_summary_result_v1", kind: "display", source: "windows_pnp",
          status: "succeeded", detected_count: 3, problem_count: 0, collected_at: now,
        },
      }],
    },
  });
  const summary = "Дисплеи — обнаружено 3, с ошибками Windows 0.";
  await page.route("**/api/web/support/tickets/ticket-1/diagnostics/overview", async route => {
    const response = await route.fetch();
    const payload = await response.json();
    payload.data.latest_evidence = [{
      id: "display-evidence", kind: "catalog.endpoint_result", status: "ok",
      title: "Дисплеи в системной инвентаризации", summary, observed_at: now,
      source_type: "operation", source_id: "display-check", perspective: "device", domain: "support",
    }];
    await route.fulfill({ response, json: payload });
  });
  await login(page);
  await openTools(page);
  await expect(page.getByText(summary, { exact: true })).toBeVisible();
  await page.getByText("История запусков", { exact: true }).click();
  await page.getByRole("button", { name: /helpdesk\.staging\.peripheral\.display/ }).click();
  const details = page.getByRole("region", { name: "Выбранный результат" });
  await expect(details.getByText("Дисплеи", { exact: true })).toBeVisible();
  await expect(details.getByText("3", { exact: true })).toBeVisible();
  await expect(details.getByText("С ошибками Windows", { exact: true })).toBeVisible();
  await expect(details.getByText("0", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
  await details.screenshot({ path: info.outputPath("automatic-display-inventory.png") });
});
for (const width of [1366, 1920]) {
 test(`VPN workflow follows Endpoint presence and keeps results at ${width}`, async ({ page }, info) => {
  await page.setViewportSize({ width, height: width === 1366 ? 768 : 1080 });
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  page.on("response", response => { if (response.status() >= 400) errors.push(`${response.status()} ${new URL(response.url()).pathname}`); });
  await page.addInitScript(() => localStorage.setItem("helpdesk-notification-intro-v1:support", "1"));
  await page.route("**/api/web/session/vk-teams/capability", route => route.fulfill({
   json: { status: "success", data: { enabled: false } },
  }));
  await installEndpointToolsFixture(page);
  let agentOnline = false;
  let dispatched = false;
  let reads = 0;
  const capability = "endpoint.context.diagnostic.collect";
  await page.route("**/api/web/support/tickets/ticket-1/diagnostics/overview", async route => {
   const response = await route.fetch();
   const body = await response.json();
   const status = dispatched ? (++reads > 1 ? "succeeded" : "queued") : null;
   body.data.vpn_workflow = {
    route: { status: "route_found", summary: "На сервере UI_VPN найден маршрут до настроенной цели." },
    endpoint_operation: status ? { operation_id: "vpn-diagnostic", status, result_available: status === "succeeded" } : null,
   };
   await route.fulfill({ response, json: body });
  });
  await page.route("**/api/web/support/tickets/ticket-1/diagnostics/capabilities", route => route.fulfill({ json: {
   status: "ok", capabilities: [{
    id: capability, title: "Endpoint", provider_id: "endpoint_platform", execution_target: "endpoint_operation",
    risk_level: "low", readiness: agentOnline ? "available" : "agent_offline", actions: agentOnline ? ["run"] : [],
   }],
  } }));
  await page.route(`**/api/web/support/tickets/ticket-1/diagnostics/capabilities/${capability}/run`, async route => {
   expect(route.request().method()).toBe("POST");
   expect(route.request().postDataJSON()).toEqual({ params: {}, idempotency_key: expect.any(String) });
   expect(dispatched).toBe(false);
   dispatched = true;
   await route.fulfill({ status: 202, json: { status: "queued", operation_id: "vpn-diagnostic" } });
  });
  await login(page);
  await openTools(page);
  const workflow = page.getByRole("region", { name: "Диагностика подключения к VPN" });
  await expect(workflow).toContainText("На сервере UI_VPN найден маршрут до настроенной цели.");
  await expect(workflow).toContainText("Endpoint Agent на привязанном компьютере не в сети.");
  const run = workflow.getByRole("button", { name: "Проверить через Endpoint Agent" });
  await expect(run).toBeDisabled();
  agentOnline = true;
  await workflow.getByRole("button", { name: "Обновить состояния" }).click();
  await expect(run).toBeEnabled();
  await expect(run).toBeInViewport();
  await run.click();
  await expect(workflow).toContainText("В очереди Endpoint");
  await expect(workflow).toContainText("Результат сохранён в заявке.");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(errors).toEqual([]);
  await page.screenshot({ path: info.outputPath(`vpn-workflow-${width}.png`) });
 });
}

test("shows a registration inventory suggestion in the operator ticket", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await installEndpointToolsFixture(page);
  await page.route("**/api/web/support/tickets/ticket-1/inventory-devices", route => route.fulfill({ json: {
    status: "success", data: { sync_state: "suggested", assignments: [{
      assignment_id: "assigned-pc", name: "Inventory PC", role: "primary", endpoint_binding_state: "confirmed",
      endpoint_status: "online", diagnostic_target: false,
    }] },
  } }));
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await login(page);
  const inspector = page.getByTestId("support-inspector-panel");
  await inspector.getByText("Назначенные компьютеры", { exact: true }).click();
  await expect(inspector.getByText("Inventory PC", { exact: true })).toBeVisible();
  await expect(inspector.getByText(/Личность заявителя ещё не подтверждена/)).toBeVisible();
  expect(errors).toEqual([]);
});

for(const width of [390,1366,1920,2582]) {
 test(`published tool input/result, passport and panels at ${width}`,async({page},info)=>{
  await page.setViewportSize({width,height:width===390?844:width===1366?768:1080});
  const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});page.on("response",r=>{if(r.status()>=400)errors.push(`${r.status()} ${new URL(r.url()).pathname}`);});
  const fixture=await installEndpointToolsFixture(page);await login(page);
  if(width>767){await page.mouse.move(width / 2, 100);await expect(page.getByTestId("support-navigation")).toHaveAttribute("data-expanded","false");await page.getByRole("button",{name:"Скрыть список заявок"}).click();await expect(page.getByPlaceholder("Поиск по моим тикетам...")).toHaveCount(0);await expect(page.getByLabel("Сообщение в тикет")).toBeVisible();await page.screenshot({path:info.outputPath(`collapsed-${width}.png`)});await page.getByRole("button",{name:"Показать список заявок"}).click();}
  await openTools(page);
  await page.getByRole("combobox",{name:"Инструмент Endpoint"}).selectOption("helpdesk.ping:1.0.0");await expect(page.getByRole("button",{name:"Запустить проверку"})).toBeDisabled();
  await page.getByRole("combobox",{name:"Инструмент Endpoint"}).selectOption("helpdesk.dns:1.0.0");await page.getByLabel(/Адрес или имя/).fill("router.example.test");
  const run=page.getByRole("button",{name:"Запустить проверку"});await expect(run).toBeInViewport();await run.click();
  await expect(page.getByText("203.0.113.7 · IPv4",{exact:true})).toBeVisible();expect(fixture.receipts).toHaveLength(1);expect(fixture.receipts[0].inputs).toEqual({target:"router.example.test"});expect(fixture.receipts[0].expected_device_ref).toBe(fixture.catalog.device_ref);
  await page.getByRole("button",{name:"Приложить к паспорту",exact:true}).click();await expect(page.getByRole("button",{name:"В паспорте"})).toBeDisabled();expect(fixture.attached.size).toBe(1);
  await page.screenshot({path:info.outputPath(`tool-result-${width}.png`)});
  await page.getByRole("button",{name:"Собрать общий контекст"}).click();await expect(page.getByText("Частичный результат",{exact:true})).toBeVisible();await expect(page.getByRole("button",{name:/Выбрать результат/})).toHaveCount(6);
  await page.getByRole("button",{name:"Выбрать результат: Сеть",exact:true}).click();await expect(page.getByText(/Сохранённый результат отсутствует/)).toBeVisible();await page.screenshot({path:info.outputPath(`partial-${width}.png`)});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(2);expect(errors).toEqual([]);
 });
}
test("a provider failure keeps the ticket chat available",async({page},info)=>{
 await page.setViewportSize({width:1366,height:768});await installEndpointToolsFixture(page);await login(page);
 await page.route("**/api/web/support/tickets/ticket-1/endpoint-tools",route=>route.fulfill({status:502,json:{status:"error",error_code:"endpoint_forbidden",error:"Инструменты временно недоступны"}}));
 await openTools(page);await expect(page.getByRole("alert").filter({hasText:"Не удалось получить инструменты Endpoint"})).toBeVisible();
 await page.getByRole("button",{name:"Вернуться к чату",exact:true}).click();await expect(page.getByLabel("Сообщение в тикет")).toBeVisible();await expect(page).not.toHaveURL(/\/app\/login/);await page.screenshot({path:info.outputPath("endpoint-degraded-chat.png")});
});

test("a late response for run B cannot replace selected historical run A",async({page})=>{
 await page.setViewportSize({width:1920,height:1080});const fixture=await installEndpointToolsFixture(page);await login(page);await openTools(page);
 await page.getByRole("combobox",{name:"Инструмент Endpoint"}).selectOption("helpdesk.dns:1.0.0");
 await page.getByLabel(/Адрес или имя/).fill("first.example.test");await page.getByRole("button",{name:"Запустить проверку"}).click();
 await expect(page.getByText("203.0.113.7 · IPv4",{exact:true})).toBeVisible();
 const first=[...fixture.runs.keys()][0];let release!:()=>void;const delayed=new Promise<void>(resolve=>{release=resolve;});let secondRead=false;
 await page.route(/\/endpoint-tools\/runs\/[^/?]+$/,async route=>{
  const id=new URL(route.request().url()).pathname.split("/").at(-1)!;
  if(id===first){await route.fallback();return;}
  secondRead=true;await delayed;
  await route.fulfill({json:{status:"success",data:fixture.runs.get(id)}});
 });
 await page.getByLabel(/Адрес или имя/).fill("second.example.test");await page.getByRole("button",{name:"Запустить проверку"}).click();
 await expect.poll(()=>secondRead).toBe(true);
 await page.getByText("История запусков",{exact:true}).click();
 const history=page.getByRole("button",{name:/helpdesk\.dns ·/});await expect(history).toHaveCount(2);await history.first().click();
 const result=page.getByRole("region",{name:"Выбранный результат"});await expect(result).toContainText("first.example.test");
 release();await expect(result).not.toContainText("second.example.test");await expect(result).toContainText("203.0.113.7");
});
