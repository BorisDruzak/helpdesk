import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { TicketDeviceAgentPanel } from "./ticket-device-agent-panel";
import type { SupportTicketInventoryContext } from "../../../features/queues/api";
const id = "00000000-0000-0000-0000-000000000001";
const context: SupportTicketInventoryContext = { status: "available", error_code: null, registry: { status: "unmapped", bindings: [] }, context: { device: { id, device_identifier: "pc", display_name: "PC", online: true, retired_at: null, last_seen_at: null }, profiles: [], snapshots: [] } };
describe("Ticket Endpoint device context", () => {
  it("links to Endpoint Console from confirmed device context", () => {
    render(<MemoryRouter><TicketDeviceAgentPanel inventoryContext={context} /></MemoryRouter>);
    expect(screen.getByText("В сети")).toBeInTheDocument();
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
  it("uses the ticket agent version without treating an unknown connection as offline", () => {
    render(<MemoryRouter><TicketDeviceAgentPanel deviceSnapshot={{ device_id: id, hostname: "PC", os: "Windows", agent_version: "3.2.172", last_seen_at: null, online: false, connection_state: "unknown" }} /></MemoryRouter>);
    expect(screen.getByText("3.2.172")).toBeInTheDocument();
    expect(screen.getByText("Неизвестно")).toBeInTheDocument();
    expect(screen.queryByText("Не в сети")).not.toBeInTheDocument();
  });
});
