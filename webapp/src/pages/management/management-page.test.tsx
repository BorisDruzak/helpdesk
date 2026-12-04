import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { ManagementServicesPage } from "./services-page";
import { ManagementTicketsPage } from "./tickets-page";

function renderPage(page: React.ReactNode, url = "/app/management") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}>{page}</MemoryRouter></QueryClientProvider>);
}

function ok(data: unknown) {
  return Response.json({ status: "success", data });
}

afterEach(() => vi.unstubAllGlobals());

it("opens a ticket and shows status history without operator actions", async () => {
  const date = "2026-12-03T08:00:00Z";
  const ticket = {
    id: "ticket", code: "T-000012", title: "Восстановить доступ", status: "in_progress", status_label: "В работе",
    priority: "P2", assignee: "operator", queue: "Техническая поддержка", created_at: date,
    updated_at: date, resolution_due_at: date, sla_breached: false,
  };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => url.endsWith("/tickets/ticket")
    ? ok({ ticket, timeline: [{ id: 1, type: "status_changed", at: date, from_status: "new", to_status: "in_progress",
      from_status_label: "Новая", to_status_label: "В работе" }] })
    : ok({ tickets: [ticket], statuses: [{ value: "in_progress", label: "В работе" }] })));
  renderPage(<ManagementTicketsPage />);

  fireEvent.click(await screen.findByRole("link", { name: "T-000012 Восстановить доступ" }));

  const detail = await screen.findByRole("region", { name: "Ход выполнения T-000012" });
  expect(within(detail).getByText("Новая → В работе")).toBeVisible();
  expect(within(detail).queryByRole("button", { name: /назначить|ответить|изменить статус/i })).toBeNull();
});

it("creates a service draft with the selected published section", async () => {
  const catalog = { sections: [{ code: "workplace", title: "Рабочее место" }], services: [] };
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => init?.method === "POST"
    ? ok({ code: "workplace.map", title: "Новая услуга", status: "draft" })
    : ok(catalog));
  vi.stubGlobal("fetch", fetchMock);
  renderPage(<ManagementServicesPage />, "/app/management/services");

  await screen.findByRole("option", { name: "Рабочее место" });
  fireEvent.change(screen.getByLabelText("Раздел каталога"), { target: { value: "workplace" } });
  fireEvent.change(screen.getByLabelText("Название услуги"), { target: { value: "Новая услуга" } });
  fireEvent.click(screen.getByRole("button", { name: "Создать черновик" }));

  expect(await screen.findByRole("status")).toHaveTextContent("Черновик услуги «Новая услуга» создан");
  const [, request] = fetchMock.mock.calls.find(([, init]) => init?.method === "POST")!;
  expect(JSON.parse(String(request?.body))).toMatchObject({ title: "Новая услуга", service_code: "workplace" });
});
