import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { TicketDeviceAgentPanel } from "./ticket-device-agent-panel";
import type { SupportTicketInventoryContext } from "../../../features/queues/api";
import type { EndpointDiagnosticSessionV1 } from "../../../features/endpoint-tools/endpoint-module-types.generated";

const id = "00000000-0000-0000-0000-000000000001";
const context: SupportTicketInventoryContext = { status: "available", error_code: null, registry: { status: "unmapped", bindings: [] }, context: { device: { id, device_identifier: "pc", display_name: "PC", online: true, retired_at: null, last_seen_at: null }, profiles: [], snapshots: [] } };
const checkedAt = "2026-12-04T10:00:00Z";
const earlier = "2026-12-04T09:30:00Z";
const diagnostic: EndpointDiagnosticSessionV1 = {
  device_id: id,
  observed_at: checkedAt,
  service_presence: { device_id: id, observed_at: checkedAt, last_seen_at: checkedAt, state: "current",
    agent_version: "3.2.298", effective_capabilities: ["network.service_path"] },
  interactive: { state: "absent", observed_at: earlier },
  browsers: [
    { browser_family: "chrome", state: "active", observed_at: checkedAt, extension_seen_at: checkedAt },
    { browser_family: "yandex", state: "unknown", observed_at: earlier, extension_seen_at: earlier, reason: "stale" },
  ],
};

describe("Ticket Endpoint device context", () => {
  it("links to Endpoint Console from confirmed device context", () => {
    render(<MemoryRouter><TicketDeviceAgentPanel inventoryContext={context} /></MemoryRouter>);
    expect(screen.getAllByText("Неизвестно")).toHaveLength(2);
    const consoleLink = screen.getByRole("link", { name: "Открыть Endpoint Console" });
    expect(consoleLink).toHaveAttribute("href", "https://endpoint.sosnadmin.local/admin");
    expect(consoleLink).toHaveAttribute("rel", "noreferrer");
    expect(screen.getByText("Версия агента")).toBeInTheDocument();
  });
  it.each(["unmapped", "unavailable"] as const)("shows UNKNOWN for %s without a device reference", (status) => {
    render(<MemoryRouter><TicketDeviceAgentPanel inventoryContext={{ status, error_code: "unavailable", context: null, registry: null }} /></MemoryRouter>);
    expect(screen.getByText(status === "unmapped" ? "Нет подтверждённой привязки Endpoint" : "Контекст устройства временно недоступен")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Открыть Endpoint Console" })).not.toBeInTheDocument();
  });
  it("does not use a historical ticket snapshot as current diagnostic evidence", () => {
    render(<MemoryRouter><TicketDeviceAgentPanel deviceSnapshot={{ device_id: id, hostname: "PC", os: "Windows", agent_version: "3.2.172", last_seen_at: null, online: false, connection_state: "unknown" }} /></MemoryRouter>);
    expect(screen.getByText("PC")).toBeInTheDocument();
    expect(screen.queryByText("3.2.172")).not.toBeInTheDocument();
    expect(screen.getAllByText("Неизвестно")).toHaveLength(2);
    expect(screen.queryByText("Не в сети")).not.toBeInTheDocument();
  });

  it("shows Gateway presence independently of the user and Browser Sensor observations", () => {
    render(<MemoryRouter><TicketDeviceAgentPanel inventoryContext={{ ...context, diagnostic_session: diagnostic }} /></MemoryRouter>);
    expect(screen.getByText(/Подключён · Gateway/)).toBeVisible();
    expect(screen.getByText("3.2.298")).toBeVisible();
    expect(screen.getByText("network.service_path")).toBeInTheDocument();
    expect(screen.getByText(/Сеанс отсутствует · session_v1/)).toBeVisible();
    expect(screen.getByText(/Активен · Browser Sensor/)).toBeVisible();
    expect(screen.getByText(/Неизвестно · Browser Sensor.*Данные устарели/)).toBeVisible();
    expect(screen.getAllByText(/Последний сигнал расширения/)).toHaveLength(2);
    expect(screen.getByText("Яндекс Браузер").nextElementSibling?.querySelector("time")).toHaveAttribute("datetime", earlier);
  });

  it("shows a historical version but no capabilities for stale Gateway presence", () => {
    render(<MemoryRouter><TicketDeviceAgentPanel inventoryContext={{ ...context, diagnostic_session: {
      ...diagnostic, service_presence: { ...diagnostic.service_presence, state: "stale" },
      interactive: { state: "unknown", observed_at: earlier, reason: "stale" },
    } }} /></MemoryRouter>);
    expect(screen.getByText(/Присутствие устарело · Gateway/)).toBeVisible();
    expect(screen.getByText("Последняя известная версия агента").nextElementSibling).toHaveTextContent("3.2.298");
    expect(screen.queryByText("network.service_path")).not.toBeInTheDocument();
    expect(screen.getByText(/Неизвестно · session_v1.*Данные устарели/)).toBeVisible();
  });

  it("retains dated context observations when the Gateway projection is unavailable", () => {
    const datedContext = { ...context.context!, device: { ...context.context!.device, last_seen_at: earlier } };
    render(<MemoryRouter><TicketDeviceAgentPanel inventoryContext={{ ...context, context: datedContext }}
      deviceSnapshot={{ device_id: id, hostname: "PC", os: "Windows", agent_version: "3.2.172", last_seen_at: earlier, online: true }}
    /></MemoryRouter>);
    expect(screen.getByText("Служебное подключение агента").nextElementSibling).toHaveTextContent("Неизвестно");
    expect(screen.getByText("Последняя связь").nextElementSibling).toHaveTextContent("Контекст Endpoint");
    const version = screen.getByText("Последняя известная версия агента").nextElementSibling;
    expect(version).toHaveTextContent("3.2.172 · Снимок заявки");
    expect(version?.querySelector("time")).toHaveAttribute("datetime", earlier);
  });
});
