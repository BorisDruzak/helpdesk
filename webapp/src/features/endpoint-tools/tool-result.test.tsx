import { expect, it } from "vitest";

import type { PeripheralSummaryResultV1 } from "./endpoint-module-types.generated";
import { primitiveFacts } from "./tool-result";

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
