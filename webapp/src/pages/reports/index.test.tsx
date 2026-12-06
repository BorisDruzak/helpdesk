import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ReportsPage } from "./index";

const emptyReport = {
  period: { days: 14, start_at: "2026-11-19T00:00:00Z", end_at: "2026-12-03T00:00:00Z", queue_id: null },
  filters: { queue_options: [] },
  summary: {
    open_backlog_count: 0,
    closed_in_period_count: 0,
    avg_resolution_minutes: null,
    first_response_compliance_percent: null,
    resolution_compliance_percent: null,
    reopen_rate_percent: null,
  },
  daily_trend: [],
  backlog_by_priority: [],
  aging_buckets: [],
  status_age: [],
  top_queues: [],
  top_requesters: [],
  request_kinds: [],
  tickets_by_service: [],
  tickets_by_offering: [],
  recent_tickets: [],
};

afterEach(() => vi.unstubAllGlobals());

it("keeps a successful empty report distinct from a failed refresh", async () => {
  vi.stubGlobal("fetch", vi.fn()
    .mockResolvedValueOnce(Response.json({ status: "success", data: emptyReport }))
    .mockResolvedValueOnce(Response.json({
      status: "error",
      error: "Данные отчёта временно недоступны. Повторите попытку.",
      error_code: "REPORTS_UNAVAILABLE",
    }, { status: 503 })));
  const client = new QueryClient();
  render(<QueryClientProvider client={client}><ReportsPage /></QueryClientProvider>);

  expect(await screen.findAllByText("0")).toHaveLength(2);
  expect(screen.queryByRole("alert")).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Обновить" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Данные отчёта временно недоступны");
  expect(screen.queryByText("Открытый backlog")).toBeNull();
  expect(screen.queryByText("Закрыто за период")).toBeNull();
});
