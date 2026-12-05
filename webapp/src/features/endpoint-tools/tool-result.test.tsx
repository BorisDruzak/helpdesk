import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { PeripheralSummaryResultV1 } from "./endpoint-module-types.generated";
import { EndpointToolResult, primitiveFacts } from "./tool-result";
import type { ToolRun } from "./types";

const collectedAt = "2026-12-04T08:00:00Z";

it("shows the verified TLS handshake and the observed HTTP response", () => {
  expect(primitiveFacts({
    schema_version: "https_head_result_v1",
    status: "succeeded",
    target: "fixture.example.test",
    tls_verified: true,
    http_status: 204,
    collected_at: collectedAt,
  })).toEqual([
    ["Адрес", "fixture.example.test"],
    ["TLS проверен", "Да"],
    ["Код HTTP", 204],
  ]);
});

it("shows Windows display counts and omits the Windows-only counter for Linux", () => {
  const display: PeripheralSummaryResultV1 = {
    schema_version: "peripheral_summary_result_v1",
    status: "succeeded",
    kind: "display",
    source: "windows_pnp",
    detected_count: 2,
    problem_count: 0,
    collected_at: collectedAt,
  };
  expect(primitiveFacts(display)).toEqual([
    ["Класс устройств", "Дисплеи"],
    ["Обнаружено", 2],
    ["С ошибками Windows", 0],
  ]);
  expect(primitiveFacts({ ...display, source: "linux_sysfs", problem_count: null })).toEqual([
    ["Класс устройств", "Дисплеи"],
    ["Обнаружено", 2],
  ]);
});

it("shows the failed TLS step and the skipped HTTP step separately", () => {
  const steps = (["dns", "route", "tcp"] as const).map(stage => ({
    stage, status: "succeeded" as const, duration_ms: 4, collected_at: collectedAt,
  }));
  const facts = primitiveFacts({
    schema_version: "network_service_path_result_v1",
    source: "endpoint_agent",
    status: "succeeded",
    outcome: "unhealthy",
    destination_key: "endpoint_health",
    collected_at: collectedAt,
    steps: [
      ...steps,
      { stage: "tls", status: "failed", duration_ms: 7, reason: "tls_certificate_untrusted", collected_at: collectedAt },
      { stage: "http", status: "skipped", duration_ms: 0, reason: "dependency_failed", collected_at: collectedAt },
    ],
  });

  expect(facts).toContainEqual(["Доступность сервиса", "Обнаружен сбой"]);
  expect(facts).toContainEqual(["TLS", "Сбой · 7 мс · Сертификат не доверен"]);
  expect(facts).toContainEqual(["HTTP", "Пропущено · Предыдущий этап завершился сбоем"]);
});

const now = "2026-12-04T10:00:00Z";
const run: ToolRun = {
  schema_version: "endpoint_tool_run_v1", run_id: "run", ticket_id: "ticket", device_ref: "device",
  kind: "module", module_key: "diagnostics.endpoint.path", version: "1.0.0", profile: null,
  inputs: {}, status: "succeeded", remote_ref: "operation", safe_result: null, error_code: null,
  created_at: now, batch_id: null,
  delivery_snapshot: {
    schema_version: "endpoint_diagnostic_delivery_v1", operation_id: "operation", device_id: "device",
    observed_at: now, last_transition_at: now, state: "succeeded",
    steps: [{sequence: 0, step_id: "path", capability: "network.service_path", command_id: "command",
      state: "succeeded", execution: "finished", last_transition_at: now,
      gateway_elapsed_ms: 20, collection_elapsed_ms: 3, evidence_state: "available",
      observation: {source: "endpoint_agent", collected_at: now, outcome: "negative", completeness: "complete", reason: "http_status_unhealthy"},
    }],
  },
};

it("shows the received delivery timings and the observed failure independently", () => {
  render(<EndpointToolResult run={run}/>);
  const delivery = within(screen.getByRole("region", {name: "Доставка Endpoint"}));
  expect(delivery.getByText("Сбор на агенте: 3 мс")).toBeVisible();
  expect(delivery.getByText("Доставка и выполнение: 20 мс")).toBeVisible();
  expect(delivery.getByText(/Отрицательный · Агент Endpoint/)).toBeVisible();
  expect(delivery.getByText(/Состояние получено/)).toBeVisible();
});

it("identifies a retained delivery snapshot from before the local result expired", () => {
  render(<EndpointToolResult run={{...run, status: "failed", error_code: "endpoint_result_expired"}}/>);
  expect(screen.getByText(/Предыдущий снимок доставки/)).toBeVisible();
  expect(screen.getByText("Результат на Endpoint больше недоступен")).toBeVisible();
});

it("labels an expired observation without making up missing timings", () => {
  const saved = run.delivery_snapshot!;
  const step = saved.steps[0]!;
  render(<EndpointToolResult run={{
    ...run,
    delivery_snapshot: {
      ...saved, last_transition_at: null, reason: "endpoint_result_expired",
      steps: [{...step, command_id: null, last_transition_at: null, gateway_elapsed_ms: null,
        collection_elapsed_ms: null, observation: null, evidence_state: "expired", reason: "dns_not_found"}],
    },
  }}/>);
  const delivery = within(screen.getByRole("region", {name: "Доставка Endpoint"}));
  expect(delivery.getByText("Срок хранения результата в Endpoint истёк")).toBeVisible();
  expect(delivery.getByText("Нет ответа DNS")).toBeVisible();
  expect(delivery.queryByText(/Сбор на агенте/)).not.toBeInTheDocument();
});
